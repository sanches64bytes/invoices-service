from __future__ import annotations


class RONFCeError(Exception):
    """Base error for SEFIN-RO NFC-e consultations."""

    code = "ro_nfce_error"


class ROInvalidAccessKeyError(RONFCeError):
    code = "invalid_access_key"


class ROCaptchaError(RONFCeError):
    code = "captcha_error"


class ROPortalPageError(RONFCeError):
    code = "unexpected_portal_page"


class RetryableROError(RONFCeError):
    code = "retryable_error"


class ROConsultationExhaustedError(RONFCeError):
    code = "consultation_exhausted"
