from __future__ import annotations


class PENFCeError(Exception):
    """Base error for SEFAZ-PE NFC-e consultations."""

    code = "pe_nfce_error"


class PEQRCodeRequiredError(PENFCeError):
    code = "qrcode_required"


class PEInvalidAccessKeyError(PENFCeError):
    code = "invalid_access_key"


class PEPortalPageError(PENFCeError):
    code = "unexpected_portal_page"


class RetryablePEError(PENFCeError):
    code = "retryable_error"


class PEConsultationExhaustedError(PENFCeError):
    code = "consultation_exhausted"
