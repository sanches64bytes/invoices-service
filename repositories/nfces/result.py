from __future__ import annotations

from repositories.nfces.sp.parser import ParsedNFe


class SummaryFallbackError(Exception):
    """Carries a QR summary when detailed extraction could not finish."""

    def __init__(self, invoice: ParsedNFe, detail_error: Exception) -> None:
        self.invoice = invoice
        self.detail_error = detail_error
        super().__init__(str(detail_error))
