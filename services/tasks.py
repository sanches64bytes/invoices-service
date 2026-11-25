from config.celery import app

from .nfce import NFCeQuery, consult_nfce, serialize_invoice


@app.task(name="services.tasks.consult_nfce")
def consult_nfce_task(
    access_key: str,
    qr_code: str | None = None,
) -> dict[str, object]:
    """Execute an NFC-e consultation in a Celery worker."""

    invoice = consult_nfce(
        NFCeQuery.from_values(access_key=access_key, qr_code=qr_code)
    )
    return serialize_invoice(invoice)
