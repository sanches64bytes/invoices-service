from __future__ import annotations


class TONFCeError(Exception):
    code = "to_nfce_error"


class TOQRCodeRequiredError(TONFCeError):
    code = "qrcode_required"


class TOInvalidAccessKeyError(TONFCeError):
    code = "invalid_access_key"


class TOPortalPageError(TONFCeError):
    code = "unexpected_portal_page"


class RetryableTOError(TONFCeError):
    code = "retryable_error"


class TOConsultationExhaustedError(TONFCeError):
    code = "consultation_exhausted"
