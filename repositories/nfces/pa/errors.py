from __future__ import annotations


class PANFCeError(Exception):
    """Base error for SEFAZ-PA NFC-e consultations."""

    code = "pa_nfce_error"


class PAQRCodeRequiredError(PANFCeError):
    code = "qrcode_required"


class PAInvalidAccessKeyError(PANFCeError):
    code = "invalid_access_key"


class PAPortalPageError(PANFCeError):
    code = "unexpected_portal_page"


class RetryablePAError(PANFCeError):
    code = "retryable_error"


class PAConsultationExhaustedError(PANFCeError):
    code = "consultation_exhausted"
