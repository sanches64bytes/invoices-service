from __future__ import annotations


class RSNFCeError(Exception):
    code = "rs_nfce_error"


class RSInvalidAccessKeyError(RSNFCeError):
    code = "invalid_access_key"


class RSPortalPageError(RSNFCeError):
    code = "unexpected_portal_page"


class RetryableRSError(RSNFCeError):
    code = "retryable_error"


class RSConsultationExhaustedError(RSNFCeError):
    code = "consultation_exhausted"
