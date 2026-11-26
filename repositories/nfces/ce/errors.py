class CENFCeError(Exception):
    """Base error for SEFAZ-CE NFC-e consultations."""

    code = "ce_nfce_error"


class RetryableCEError(CENFCeError):
    code = "retryable_error"


class CECaptchaError(RetryableCEError):
    code = "captcha_error"


class CEPortalPageError(RetryableCEError):
    code = "unexpected_portal_page"


class CEQRCodeError(CENFCeError):
    code = "qrcode_error"


class CEInvoiceNotFoundError(CENFCeError):
    code = "invoice_not_found"


class CEConsultationExhaustedError(CENFCeError):
    code = "consultation_exhausted"
