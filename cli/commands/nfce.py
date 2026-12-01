from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated

import typer

from repositories.nfces.proxy import ProxyConfig
from repositories.nfces.support import STATE_BY_CODE
from services.nfce import NFCeQuery, consult_nfce, serialize_invoice

app = typer.Typer(help="Consulta e normaliza NFC-e.")


def write_invoice(path: Path, content: str) -> None:
    """Create a private result file without replacing an existing file."""

    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        output.write(content)
        output.write("\n")


@app.command("consult")
def consult(
    access_key: Annotated[
        str | None,
        typer.Argument(help="Chave de acesso com 44 dígitos."),
    ] = None,
    qr_code: Annotated[
        str | None,
        typer.Option(
            "--qr-code",
            help="Payload do QR Code ou URL pública de consulta.",
        ),
    ] = None,
    fallback: Annotated[
        bool,
        typer.Option(
            "--fallback",
            is_flag=True,
            help="Consulta usando captcha e chave de acesso.",
        ),
    ] = False,
    compact: Annotated[
        bool,
        typer.Option(
            "--compact",
            is_flag=True,
            help="Emite o JSON em uma única linha.",
        ),
    ] = False,
    proxy: Annotated[
        list[str] | None,
        typer.Option(
            "--proxy",
            help="Proxy HTTP/HTTPS; pode ser repetido para criar um pool.",
        ),
    ] = None,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="Salva o JSON em arquivo privado novo."),
    ] = None,
) -> None:
    """Consulta uma NFC-e no portal da SEFAZ correspondente."""

    try:
        proxies = tuple(ProxyConfig.from_url(value) for value in (proxy or []))
        query = NFCeQuery.from_values(
            access_key=access_key,
            qr_code=qr_code,
            fallback=fallback,
            proxies=proxies,
        )
        state = query.access_key[:2]
        state_name = STATE_BY_CODE.get(state, state)
        if state == "29" and qr_code is None:
            typer.echo(
                "Aviso: a consulta da Bahia somente com a chave está sujeita "
                "a instabilidade do CAPTCHA do portal da SEFAZ-BA.",
                err=True,
            )
        typer.echo(
            f"Consulta iniciada para a NFC-e de {state_name}. "
            "O portal externo pode levar alguns segundos...",
            err=True,
        )

        def on_attempt(attempt: int) -> None:
            typer.echo(
                f"Tentativa {attempt}: consultando a SEFAZ-{state_name}...",
                err=True,
            )

        def on_partial(detail_error: Exception) -> None:
            typer.echo(
                "O detalhamento falhou; usando a resposta resumida obtida pelo "
                f"QR Code: {type(detail_error).__name__}: {detail_error}",
                err=True,
            )

        invoice = consult_nfce(
            query,
            on_attempt=on_attempt,
            on_partial=on_partial,
        )
        typer.echo("Consulta concluída; preparando a resposta.", err=True)
    except Exception as exc:
        typer.echo("Consulta interrompida.", err=True)
        typer.echo(f"{type(exc).__name__}: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    result = json.dumps(
        serialize_invoice(invoice),
        ensure_ascii=False,
        indent=None if compact else 2,
    )
    if output is not None:
        try:
            write_invoice(output, result)
        except FileExistsError as exc:
            typer.echo("O arquivo de saída já existe.", err=True)
            raise typer.Exit(code=1) from exc
        except OSError as exc:
            typer.echo("Não foi possível salvar o resultado.", err=True)
            raise typer.Exit(code=1) from exc
        typer.echo(f"Resultado salvo em {output}.", err=True)
    else:
        typer.echo(result)
