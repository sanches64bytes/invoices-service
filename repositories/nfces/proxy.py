from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import unquote, urlparse

import httpx


@dataclass(frozen=True, slots=True)
class ProxyConfig:
    """Proxy configuration owned by a repository consultation."""

    url: str = field(repr=False)
    username: str | None = None
    password: str | None = field(default=None, repr=False)

    @classmethod
    def from_url(cls, value: str) -> ProxyConfig:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("O proxy deve usar http ou https.")
        if not parsed.hostname or not parsed.port:
            raise ValueError("O proxy deve informar host e porta.")
        return cls(
            url=value,
            username=unquote(parsed.username) if parsed.username else None,
            password=unquote(parsed.password) if parsed.password else None,
        )

    def httpx_proxy(self) -> httpx.Proxy:
        auth = (self.username, self.password) if self.username is not None else None
        return httpx.Proxy(self.url, auth=auth)
