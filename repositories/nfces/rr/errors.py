from __future__ import annotations


class RRNFCeError(Exception):
    code = "rr_nfce_error"


class RRInvalidAccessKeyError(RRNFCeError):
    code = "invalid_access_key"


class RRCaptchaError(RRNFCeError):
    code = "captcha_error"


class RRPortalPageError(RRNFCeError):
    code = "unexpected_portal_page"


class RetryableRRError(RRNFCeError):
    code = "retryable_error"


class RRConsultationExhaustedError(RRNFCeError):
    code = "consultation_exhausted"
