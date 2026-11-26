class GONFCeError(Exception):
    """Base error for SEFAZ-GO NFC-e consultations."""

    code = "go_nfce_error"


class GOQRCodeRequiredError(GONFCeError):
    code = "qrcode_required"


class GOInvalidAccessKeyError(GONFCeError):
    code = "invalid_access_key"


class GOPortalPageError(GONFCeError):
    code = "unexpected_portal_page"


class RetryableGOError(GONFCeError):
    code = "retryable_error"


class GOConsultationExhaustedError(GONFCeError):
    code = "consultation_exhausted"
