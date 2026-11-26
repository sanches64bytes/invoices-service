class BANFCeError(Exception):
    """Base error for SEFAZ-BA NFC-e consultations."""

    code = "ba_nfce_error"


class RetryableBAError(BANFCeError):
    code = "retryable_error"


class BACaptchaError(RetryableBAError):
    code = "captcha_error"


class BAPortalPageError(RetryableBAError):
    code = "unexpected_portal_page"


class BAInvalidAccessKeyError(BANFCeError):
    code = "invalid_access_key"


class BAInvoiceNotFoundError(BANFCeError):
    code = "invoice_not_found"


class BAConsultationExhaustedError(BANFCeError):
    code = "consultation_exhausted"
