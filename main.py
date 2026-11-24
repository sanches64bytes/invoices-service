from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal

from repositories.nfces.proxy import ProxyConfig
from services.nfce import NFCeQuery, consult_nfce


def _json_default(value: object) -> str | float:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Tipo não serializável: {type(value).__name__}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Consulta e normaliza uma NFC-e no portal da SEFAZ."
    )
    parser.add_argument(
        "access_key",
        nargs="?",
        help="Chave de acesso com 44 dígitos.",
    )
    parser.add_argument(
        "--qr-code",
        help="Payload do QR Code ou URL pública de consulta.",
    )
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="Ignora o QR Code e consulta usando captcha e chave de acesso.",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Emite o JSON em uma única linha.",
    )
    parser.add_argument(
        "--proxy",
        action="append",
        default=[],
        metavar="URL",
        help="Proxy da consulta; pode ser repetido para criar um pool de proxies.",
    )
    return parser


def run(args: argparse.Namespace) -> int:
    try:
        proxies = tuple(ProxyConfig.from_url(value) for value in args.proxy)
        query = NFCeQuery.from_values(
            args.access_key,
            args.qr_code,
            fallback=args.fallback,
            proxies=proxies,
        )
        invoice = consult_nfce(query)
    except Exception as exc:
        print(
            json.dumps(
                {"error": type(exc).__name__, "message": str(exc)},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1

    print(
        json.dumps(
            asdict(invoice),
            default=_json_default,
            ensure_ascii=False,
            indent=None if args.compact else 2,
        )
    )
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.fallback and not args.access_key:
        parser.error("--fallback exige uma chave de acesso.")
    if not args.access_key and not args.qr_code:
        parser.error("informe a chave de acesso ou --qr-code.")
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
