from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from .ac import collect as collect_ac
from .al import collect as collect_al
from .am import collect as collect_am
from .ap import collect as collect_ap
from .ba import collect as collect_ba
from .ce import collect as collect_ce
from .go import collect as collect_go
from .ms import collect as collect_ms
from .pa import collect as collect_pa
from .pe import collect as collect_pe
from .pr import collect as collect_pr
from .proxy import ProxyConfig
from .rj import collect as collect_rj
from .ro import collect as collect_ro
from .rr import collect as collect_rr
from .rs import collect as collect_rs
from .sp import ParsedNFe, collect
from .support import state_for_access_key
from .to import collect as collect_to


class NFCeRepository(Protocol):
    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        """Return the normalized NFC-e identified by its access key."""


class NFCeRepositoryFactory:
    """Select the state repository from the first two digits of the access key."""

    @staticmethod
    def for_access_key(
        access_key: str,
        proxies: tuple[ProxyConfig, ...] = (),
    ) -> NFCeRepository:
        state_for_access_key(access_key)
        state_code = access_key[:2]
        if state_code == "29":
            return _BARepository(proxies)
        if state_code == "23":
            return _CERepository(proxies)
        if state_code == "52":
            return _GORepository(proxies)
        if state_code == "50":
            return _MSRepository(proxies)
        if state_code == "15":
            return _PARepository(proxies)
        if state_code == "26":
            return _PERepository(proxies)
        if state_code == "41":
            return _PRRepository(proxies)
        if state_code == "11":
            return _RORepository(proxies)
        if state_code == "14":
            return _RRRepository(proxies)
        if state_code == "43":
            return _RSRepository(proxies)
        if state_code == "17":
            return _TORepository(proxies)
        if state_code == "16":
            return _APRepository(proxies)
        if state_code == "12":
            return _ACRepository(proxies)
        if state_code == "27":
            return _ALRepository(proxies)
        if state_code == "13":
            return _AMRepository(proxies)
        if state_code == "33":
            return _RJRepository(proxies)
        if state_code != "35":
            raise ValueError(f"UF não suportada: {state_code}")
        return _SPRepository(proxies)


class _SPRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _BARepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_ba(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _CERepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_ce(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _GORepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_go(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _MSRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_ms(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _PARepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_pa(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _PERepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_pe(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _PRRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_pr(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _RORepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_ro(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _RRRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_rr(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _RSRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_rs(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _TORepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_to(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _ALRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_al(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _ACRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_ac(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _APRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_ap(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _RJRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_rj(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )


class _AMRepository:
    def __init__(self, proxies: tuple[ProxyConfig, ...] = ()) -> None:
        self._proxies = proxies

    def collect(
        self,
        access_key: str,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
        on_attempt: Callable[[int], None] | None = None,
    ) -> ParsedNFe:
        return collect_am(
            access_key,
            qr_code,
            fallback=fallback,
            proxies=proxies or self._proxies,
            on_attempt=on_attempt,
        )
