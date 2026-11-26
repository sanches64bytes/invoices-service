from __future__ import annotations


class PRNFCeError(Exception):
    """Base error for SEFAZ-PR NFC-e consultations."""

    code = "pr_nfce_error"


class PRQRCodeRequiredError(PRNFCeError):
    code = "qrcode_required"


class PRInvalidAccessKeyError(PRNFCeError):
    code = "invalid_access_key"


class PRCaptchaError(PRNFCeError):
    code = "captcha_error"


class PRPortalPageError(PRNFCeError):
    code = "unexpected_portal_page"


class RetryablePRError(PRNFCeError):
    code = "retryable_error"


class PRConsultationExhaustedError(PRNFCeError):
    code = "consultation_exhausted"
