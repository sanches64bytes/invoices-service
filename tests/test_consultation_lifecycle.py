from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from bs4 import BeautifulSoup
from fastapi import HTTPException, Response
from kombu.exceptions import OperationalError
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError as DatabaseOperationalError
from sqlalchemy.orm import sessionmaker

from api.health import health
from api.v1.nfce.routes import _consultation_response, create_consultation
from api.v1.nfce.schemas import ConsultationRequest, ConsultationStatusResponse
from persistence.consultations import (
    PUBLIC_ERROR_MESSAGE,
    PUBLIC_NOT_FOUND_MESSAGE,
    fail_consultation,
)
from persistence.metrics import ConsultationHealthMetrics
from persistence.models import ConsultationRecord
from repositories.nfces.sp.client import _portal_error
from repositories.nfces.sp.errors import InvoiceNotFoundError
from services.tasks import consult_nfce_task


class ConsultationPublicationTests(TestCase):
    @patch("api.v1.nfce.routes.fail_consultation")
    @patch("api.v1.nfce.routes.consult_nfce_task.apply_async")
    @patch("api.v1.nfce.routes.persist_consultation")
    @patch("api.v1.nfce.routes.state_from_access_key", return_value="SP")
    def test_failed_publication_marks_record_failed(
        self, _state, persist, publish, fail
    ) -> None:
        publish.side_effect = OperationalError("broker unavailable")
        payload = ConsultationRequest.model_construct(access_key="35" + "0" * 42)

        with self.assertRaises(HTTPException) as raised:
            create_consultation(payload, SimpleNamespace(client_id=1))

        self.assertEqual(raised.exception.status_code, 503)
        persist.assert_called_once()
        fail.assert_called_once()
        self.assertEqual(fail.call_args.args[0], persist.call_args.kwargs["task_id"])
        self.assertEqual(type(fail.call_args.args[2]).__name__, "QueuePublicationError")

    @patch("api.v1.nfce.routes.fail_consultation")
    @patch("api.v1.nfce.routes.consult_nfce_task.apply_async")
    @patch("api.v1.nfce.routes.persist_consultation")
    @patch("api.v1.nfce.routes.state_from_access_key", return_value="SP")
    def test_failed_persistence_does_not_publish(
        self, _state, persist, publish, fail
    ) -> None:
        persist.side_effect = OSError("database unavailable")
        payload = ConsultationRequest.model_construct(access_key="35" + "0" * 42)

        with self.assertRaises(HTTPException) as raised:
            create_consultation(payload, SimpleNamespace(client_id=1))

        self.assertEqual(raised.exception.status_code, 503)
        publish.assert_not_called()
        fail.assert_not_called()

    @patch("api.v1.nfce.routes.fail_consultation")
    @patch("api.v1.nfce.routes.consult_nfce_task.apply_async")
    @patch("api.v1.nfce.routes.persist_consultation")
    @patch("api.v1.nfce.routes.state_from_access_key", return_value="SP")
    def test_queue_and_failure_persistence_errors_still_return_503(
        self, _state, _persist, publish, fail
    ) -> None:
        publish.side_effect = OperationalError("broker unavailable")
        fail.side_effect = DatabaseOperationalError("update", None, Exception())
        payload = ConsultationRequest.model_construct(access_key="35" + "0" * 42)

        with self.assertRaises(HTTPException) as raised:
            create_consultation(payload, SimpleNamespace(client_id=1))

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(
            raised.exception.detail, "A fila de consultas está indisponível."
        )
        fail.assert_called_once()


class WorkerTests(TestCase):
    def test_portal_success_response_can_mean_invoice_not_found(self) -> None:
        page = BeautifulSoup(
            "<html><body>Documento Fiscal (NFC-e) Inexistente</body></html>",
            "html.parser",
        )
        with self.assertRaises(InvoiceNotFoundError):
            _portal_error(page)

    def test_missing_invoice_is_failed_with_public_code(self) -> None:
        with (
            patch("services.tasks.init_db"),
            patch(
                "services.tasks.get_consultation",
                return_value=SimpleNamespace(status="PENDING"),
            ),
            patch("services.tasks.safe_update"),
            patch("services.tasks.NFCeQuery.from_values"),
            patch(
                "services.tasks.consult_nfce",
                side_effect=InvoiceNotFoundError("detalhe interno"),
            ),
            patch("services.tasks.fail_consultation") as fail,
            patch("services.tasks.complete_consultation") as complete,
            patch("services.tasks.dispatch_webhook") as webhook,
            patch.object(consult_nfce_task, "update_state"),
        ):
            result = consult_nfce_task.apply(
                args=("35" + "0" * 42,), task_id="test-task"
            )

        self.assertTrue(result.failed())
        fail.assert_called_once()
        complete.assert_not_called()
        error = webhook.call_args.args[1]["error"]
        self.assertEqual(error["code"], "invoice_not_found")
        self.assertEqual(error["message"], PUBLIC_NOT_FOUND_MESSAGE)

    def test_not_found_persistence_and_polling_are_consistent(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        ConsultationRecord.__table__.create(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as session:
            session.add(
                ConsultationRecord(
                    task_id="test-task",
                    access_key="35" + "0" * 42,
                    state="SP",
                )
            )
        with patch("persistence.consultations.SessionLocal", sessions):
            fail_consultation("test-task", {}, InvoiceNotFoundError("detalhe interno"))
        with sessions() as session:
            record = session.get(ConsultationRecord, "test-task")
            self.assertEqual(record.status, "FAILURE")
            self.assertEqual(record.error_message, PUBLIC_NOT_FOUND_MESSAGE)
            response = ConsultationStatusResponse.model_validate(
                _consultation_response(record)
            )
            self.assertEqual(response.response_status, "failed")
            self.assertEqual(response.error.code, "invoice_not_found")
            self.assertEqual(response.error.message, PUBLIC_NOT_FOUND_MESSAGE)
            self.assertIsNone(response.result)
        engine.dispose()

    def test_consultation_is_redelivered_after_worker_loss(self) -> None:
        self.assertTrue(consult_nfce_task.acks_late)
        self.assertTrue(consult_nfce_task.reject_on_worker_lost)

    def test_existing_success_is_not_extracted_or_sent_again(self) -> None:
        with (
            patch("services.tasks.init_db"),
            patch(
                "services.tasks.get_consultation",
                return_value=SimpleNamespace(
                    status="SUCCESS", result_json='{"ok": true}'
                ),
            ),
            patch("services.tasks.consult_nfce") as consult,
            patch("services.tasks.dispatch_webhook") as webhook,
        ):
            result = consult_nfce_task.apply(
                args=("35" + "0" * 42,), task_id="test-task"
            )
        self.assertTrue(result.successful())
        self.assertEqual(result.result["data"], {"ok": True})
        consult.assert_not_called()
        webhook.assert_not_called()

    def test_database_failure_before_processing_is_retried(self) -> None:
        with (
            patch(
                "services.tasks.init_db",
                side_effect=[DatabaseOperationalError("init", None, Exception()), None],
            ) as init,
            patch(
                "services.tasks.get_consultation",
                return_value=SimpleNamespace(status="PENDING"),
            ),
            patch("services.tasks.safe_update"),
            patch("services.tasks.NFCeQuery.from_values"),
            patch("services.tasks.consult_nfce") as consult,
            patch("services.tasks.serialize_invoice", return_value={}),
            patch("services.tasks.complete_consultation"),
            patch("services.tasks.dispatch_webhook") as webhook,
            patch.object(consult_nfce_task, "update_state"),
        ):
            result = consult_nfce_task.apply(
                args=("35" + "0" * 42,), task_id="test-task"
            )
        self.assertTrue(result.successful())
        self.assertEqual(init.call_count, 2)
        consult.assert_called_once()
        webhook.assert_called_once()

    def test_database_failure_on_completion_is_retried(self) -> None:
        with (
            patch(
                "services.tasks.init_db",
                side_effect=[
                    None,
                    DatabaseOperationalError("init", None, Exception()),
                    None,
                    None,
                ],
            ) as init,
            patch(
                "services.tasks.get_consultation",
                return_value=SimpleNamespace(status="PENDING"),
            ),
            patch("services.tasks.safe_update"),
            patch("services.tasks.NFCeQuery.from_values"),
            patch("services.tasks.consult_nfce") as consult,
            patch("services.tasks.serialize_invoice", return_value={}),
            patch(
                "services.tasks.complete_consultation",
                side_effect=[
                    DatabaseOperationalError("update", None, Exception()),
                    DatabaseOperationalError("update", None, Exception()),
                    None,
                ],
            ) as complete,
            patch("services.tasks.fail_consultation") as fail,
            patch("services.tasks.dispatch_webhook") as webhook,
            patch.object(consult_nfce_task, "update_state"),
        ):
            result = consult_nfce_task.apply(
                args=("35" + "0" * 42,), task_id="test-task"
            )
        self.assertTrue(result.successful())
        self.assertEqual(init.call_count, 4)
        self.assertEqual(complete.call_count, 3)
        consult.assert_called_once()
        self.assertEqual(
            complete.call_args_list[0].args[2],
            complete.call_args_list[2].args[2],
        )
        self.assertEqual(
            complete.call_args_list[0].args[1],
            complete.call_args_list[2].args[1],
        )
        fail.assert_not_called()
        webhook.assert_called_once()

    def test_database_failure_while_saving_error_is_retried(self) -> None:
        with (
            patch("services.tasks.init_db"),
            patch(
                "services.tasks.get_consultation",
                return_value=SimpleNamespace(status="PENDING"),
            ),
            patch("services.tasks.safe_update"),
            patch("services.tasks.NFCeQuery.from_values"),
            patch("services.tasks.consult_nfce", side_effect=ValueError("invalid")),
            patch(
                "services.tasks.fail_consultation",
                side_effect=[
                    DatabaseOperationalError("update", None, Exception()),
                    None,
                ],
            ) as fail,
            patch("services.tasks.dispatch_webhook") as webhook,
            patch.object(consult_nfce_task, "update_state"),
        ):
            result = consult_nfce_task.apply(
                args=("35" + "0" * 42,), task_id="test-task"
            )
        self.assertTrue(result.failed())
        self.assertEqual(fail.call_count, 2)
        webhook.assert_called_once()

    @patch("services.tasks.dispatch_webhook")
    @patch("services.tasks.fail_consultation")
    @patch("services.tasks.safe_update")
    @patch("services.tasks.create_consultation")
    @patch(
        "services.tasks.get_consultation",
        return_value=SimpleNamespace(status="PENDING"),
    )
    @patch("services.tasks.init_db")
    @patch("services.tasks.NFCeQuery.from_values")
    @patch.object(consult_nfce_task, "update_state")
    def test_worker_validation_failure_is_persisted(
        self, _update_state, validate, _init_db, _get, create, _safe, fail, webhook
    ) -> None:
        validate.side_effect = ValueError("UF desativada")

        result = consult_nfce_task.apply(args=("35" + "0" * 42,), task_id="test-task")

        self.assertTrue(result.failed())
        fail.assert_called_once()
        self.assertEqual(fail.call_args.args[0], "test-task")
        self.assertEqual(fail.call_args.args[1]["state"], "SP")
        create.assert_not_called()
        webhook.assert_called_once()
        self.assertEqual(
            webhook.call_args.args[1]["error"]["message"], PUBLIC_ERROR_MESSAGE
        )

    def test_persisted_failure_does_not_expose_exception_text(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        ConsultationRecord.__table__.create(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as session:
            session.add(
                ConsultationRecord(
                    task_id="test-task",
                    access_key="35" + "0" * 42,
                    state="SP",
                )
            )
        with patch("persistence.consultations.SessionLocal", sessions):
            fail_consultation("test-task", {}, RuntimeError("private detail"))
        with sessions() as session:
            record = session.get(ConsultationRecord, "test-task")
            self.assertEqual(record.error_message, PUBLIC_ERROR_MESSAGE)
            self.assertEqual(record.error_type, "RuntimeError")
        engine.dispose()

    @patch("services.tasks.dispatch_webhook")
    @patch("services.tasks.complete_consultation")
    @patch("services.tasks.serialize_invoice", return_value={})
    @patch("services.tasks.consult_nfce")
    @patch("services.tasks.safe_update")
    @patch(
        "services.tasks.get_consultation",
        return_value=SimpleNamespace(status="PENDING"),
    )
    @patch("services.tasks.init_db")
    @patch("services.tasks.NFCeQuery.from_values")
    @patch.object(consult_nfce_task, "update_state")
    def test_partial_failure_uses_public_message(
        self,
        _update_state,
        _validate,
        _init_db,
        _get,
        _safe_update,
        consult,
        _serialize,
        complete,
        webhook,
    ) -> None:
        consult.side_effect = lambda _query, **kwargs: kwargs["on_partial"](
            RuntimeError("private detail")
        )

        result = consult_nfce_task.apply(args=("35" + "0" * 42,), task_id="test-task")

        self.assertTrue(result.successful())
        self.assertEqual(
            complete.call_args.args[1]["error_message"], PUBLIC_ERROR_MESSAGE
        )
        self.assertEqual(
            webhook.call_args.args[1]["detail_error"]["message"],
            PUBLIC_ERROR_MESSAGE,
        )


class HealthTests(TestCase):
    @patch("api.health.celery_app.connection_for_read")
    @patch("api.health.consultation_health_metrics")
    def test_unavailable_broker_returns_degraded(
        self, metrics, connection_for_read
    ) -> None:
        metrics.return_value = ConsultationHealthMetrics(0, 0, 0, {}, {})
        connection_for_read.return_value.__enter__.return_value.connect.side_effect = (
            OperationalError("broker unavailable")
        )
        response = Response()

        body = health(response)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(body.status, "degraded")

    @patch("api.health.celery_app.connection_for_read")
    @patch("api.health.consultation_health_metrics")
    def test_available_broker_returns_ok(self, metrics, connection_for_read) -> None:
        metrics.return_value = ConsultationHealthMetrics(0, 0, 0, {}, {})
        response = Response()

        body = health(response)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(body.status, "ok")
        connection_for_read.return_value.__enter__.return_value.connect.assert_called_once_with()
