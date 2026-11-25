class ACNFCeError(Exception):
    """Base error for SEFAZ-AC NFC-e consultations."""

    code = "ac_nfce_error"


class RetryableACError(ACNFCeError):
    code = "retryable_error"


class ACCaptchaError(RetryableACError):
    code = "captcha_error"


class ACPortalPageError(RetryableACError):
    code = "unexpected_portal_page"


class ACInvalidAccessKeyError(ACNFCeError):
    code = "invalid_access_key"


class ACInvoiceNotFoundError(ACNFCeError):
    code = "invoice_not_found"


class ACConsultationExhaustedError(ACNFCeError):
    code = "consultation_exhausted"
