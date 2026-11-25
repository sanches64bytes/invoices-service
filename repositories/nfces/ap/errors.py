class APNFCeError(Exception):
    """Base error for SEFAZ-AP NFC-e consultations."""

    code = "ap_nfce_error"


class RetryableAPError(APNFCeError):
    code = "retryable_error"


class APCaptchaError(RetryableAPError):
    code = "captcha_error"


class APPortalPageError(RetryableAPError):
    code = "unexpected_portal_page"


class APInvalidAccessKeyError(APNFCeError):
    code = "invalid_access_key"


class APInvoiceNotFoundError(APNFCeError):
    code = "invoice_not_found"


class APConsultationExhaustedError(APNFCeError):
    code = "consultation_exhausted"
