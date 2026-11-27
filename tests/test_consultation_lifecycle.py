from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from fastapi import HTTPException, Response
from kombu.exceptions import OperationalError

from api.health import health
from api.v1.nfce.routes import create_consultation
from api.v1.nfce.schemas import ConsultationRequest
from persistence.metrics import ConsultationHealthMetrics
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


class WorkerTests(TestCase):
    @patch("services.tasks.dispatch_webhook")
    @patch("services.tasks.fail_consultation")
    @patch("services.tasks.safe_update")
    @patch("services.tasks.create_consultation")
    @patch("services.tasks.get_consultation", return_value=SimpleNamespace())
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
