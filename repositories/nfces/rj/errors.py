class RJNFCeError(Exception):
    """Base error for SEFAZ-RJ NFC-e consultations."""

    code = "rj_nfce_error"


class RetryableRJError(RJNFCeError):
    code = "retryable_error"


class RJPortalPageError(RetryableRJError):
    code = "unexpected_portal_page"


class RJInvoiceNotFoundError(RJNFCeError):
    code = "invoice_not_found"


class RJInvalidAccessKeyError(RJNFCeError):
    code = "invalid_access_key"


class RJConsultationExhaustedError(RJNFCeError):
    code = "consultation_exhausted"
