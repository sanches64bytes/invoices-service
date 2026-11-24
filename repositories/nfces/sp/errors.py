class NFCeError(Exception):
    """Base error for NFC-e consultation failures."""

    code = "nfce_error"


class RetryableNFCeError(NFCeError):
    """The session or portal response should be retried."""

    code = "retryable_error"


class PortalPageError(RetryableNFCeError):
    code = "unexpected_portal_page"


class CaptchaError(RetryableNFCeError):
    code = "captcha_error"


class InvalidAccessKeyError(NFCeError):
    code = "invalid_access_key"


class InvoiceNotFoundError(NFCeError):
    code = "invoice_not_found"


class UnsupportedStateError(NFCeError):
    code = "unsupported_state"


class ConsultationExhaustedError(NFCeError):
    code = "consultation_exhausted"
