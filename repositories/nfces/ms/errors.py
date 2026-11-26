from __future__ import annotations


class MSNFCeError(Exception):
    """Base error for SEFAZ-MS NFC-e consultations."""

    code = "ms_nfce_error"


class MSQRCodeRequiredError(MSNFCeError):
    code = "qrcode_required"


class MSInvalidAccessKeyError(MSNFCeError):
    code = "invalid_access_key"


class MSPortalPageError(MSNFCeError):
    code = "unexpected_portal_page"


class RetryableMSError(MSNFCeError):
    code = "retryable_error"


class MSConsultationExhaustedError(MSNFCeError):
    code = "consultation_exhausted"
