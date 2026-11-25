class ALNFCeError(Exception):
    """Base error for SEFAZ-AL NFC-e consultations."""

    code = "al_nfce_error"


class RetryableALError(ALNFCeError):
    code = "retryable_error"


class ALPortalPageError(RetryableALError):
    code = "unexpected_portal_page"


class ALInvalidAccessKeyError(ALNFCeError):
    code = "invalid_access_key"


class ALInvoiceNotFoundError(ALNFCeError):
    code = "invoice_not_found"


class ALConsultationExhaustedError(ALNFCeError):
    code = "consultation_exhausted"
