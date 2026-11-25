class AMNFCeError(Exception):
    """Base error for SEFAZ-AM NFC-e consultations."""

    code = "am_nfce_error"


class RetryableAMError(AMNFCeError):
    code = "retryable_error"


class AMPortalPageError(RetryableAMError):
    code = "unexpected_portal_page"


class AMCaptchaError(RetryableAMError):
    code = "captcha_error"


class AMInvalidAccessKeyError(AMNFCeError):
    code = "invalid_access_key"


class AMInvoiceNotFoundError(AMNFCeError):
    code = "invoice_not_found"


class AMConsultationExhaustedError(AMNFCeError):
    code = "consultation_exhausted"
