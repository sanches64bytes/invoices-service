"""Interactive terminal interface for local NFC-e operations."""

from __future__ import annotations

import curses
import json
import sys

import typer

from persistence import init_db
from persistence.clients import list_clients
from persistence.settings import list_state_settings, set_state_enabled
from repositories.nfces.support import STATE_BY_CODE
from services.nfce import NFCeQuery, consult_nfce, serialize_invoice


def _draw(screen: curses.window, title: str, lines: list[str], footer: str) -> None:
    screen.erase()
    height, width = screen.getmaxyx()
    if height < 3 or width < 12:
        screen.refresh()
        return
    for row, line in enumerate([title, "", *lines[: height - 4], "", footer]):
        if row >= height:
            break
        screen.addnstr(row, 0, line, width - 1)
    screen.refresh()


def _menu(screen: curses.window, title: str, options: list[str]) -> int | None:
    selected = 0
    while True:
        lines = [
            f"{'>' if index == selected else ' '} {label}"
            for index, label in enumerate(options)
        ]
        _draw(screen, title, lines, "↑/↓ ou j/k: navegar  Enter: escolher  q: voltar")
        key = screen.get_wch()
        if key in (curses.KEY_DOWN, "j"):
            selected = (selected + 1) % len(options)
        elif key in (curses.KEY_UP, "k"):
            selected = (selected - 1) % len(options)
        elif key in (curses.KEY_ENTER, "\n", "\r"):
            return selected
        elif key in ("q", "Q", "\x1b"):
            return None


def _prompt(screen: curses.window, label: str, max_length: int = 2048) -> str | None:
    value = ""
    try:
        curses.curs_set(1)
    except curses.error:
        pass
    try:
        while True:
            height, width = screen.getmaxyx()
            visible = value[-max(1, width - 2) :]
            _draw(
                screen,
                label,
                [visible, "", f"Limite: {max_length} caracteres"],
                "Enter: confirmar  Esc: cancelar  Backspace: apagar",
            )
            if height >= 3 and width >= 12:
                screen.move(2, min(len(visible), width - 2))
            key = screen.get_wch()
            if key in (curses.KEY_ENTER, "\n", "\r"):
                return value.strip()
            if key == "\x1b":
                return None
            if key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                value = value[:-1]
            elif isinstance(key, str) and key.isprintable() and len(value) < max_length:
                value += key
    finally:
        try:
            curses.curs_set(0)
        except curses.error:
            pass


def _message(screen: curses.window, title: str, message: str) -> None:
    _draw(screen, title, message.splitlines(), "Pressione qualquer tecla para voltar")
    screen.get_wch()


def _confirm(screen: curses.window, message: str) -> bool:
    _draw(
        screen,
        "Confirmar",
        [message],
        "s: confirmar  qualquer outra tecla: cancelar",
    )
    return screen.get_wch() in ("s", "S")


def _view(screen: curses.window, title: str, content: str) -> None:
    lines = content.splitlines()
    top = 0
    while True:
        height, _ = screen.getmaxyx()
        page_size = max(1, height - 4)
        _draw(
            screen,
            title,
            lines[top : top + page_size],
            f"Linhas {top + 1}-{min(top + page_size, len(lines))}/{len(lines)}  "
            "↑/↓: rolar  q: voltar",
        )
        key = screen.get_wch()
        if key in (curses.KEY_DOWN, "j"):
            top = min(max(0, len(lines) - page_size), top + 1)
        elif key in (curses.KEY_UP, "k"):
            top = max(0, top - 1)
        elif key in (curses.KEY_NPAGE, " "):
            top = min(max(0, len(lines) - page_size), top + page_size)
        elif key == curses.KEY_PPAGE:
            top = max(0, top - page_size)
        elif key in ("q", "Q", "\x1b"):
            return


def _consult(screen: curses.window) -> None:
    access_key = _prompt(screen, "Chave de acesso (vazia se usar QR Code)")
    if access_key is None:
        return
    qr_code = _prompt(screen, "Payload ou URL do QR Code (opcional)")
    if qr_code is None:
        return
    fallback = _confirm(screen, "Ativar o modo de fallback do repositório?")
    try:
        init_db()
        query = NFCeQuery.from_values(
            access_key=access_key or None,
            qr_code=qr_code or None,
            fallback=fallback,
        )
        state = STATE_BY_CODE[query.access_key[:2]]

        def on_attempt(attempt: int) -> None:
            _draw(
                screen,
                "Consulta em andamento",
                [f"SEFAZ-{state}: tentativa {attempt}"],
                "Aguardando o portal estadual...",
            )

        invoice = consult_nfce(query, on_attempt=on_attempt)
    except ValueError as exc:
        _message(screen, "Entrada inválida", str(exc))
        return
    except Exception:
        _message(screen, "Falha na consulta", "Não foi possível consultar a NFC-e.")
        return
    content = json.dumps(serialize_invoice(invoice), ensure_ascii=False, indent=2)
    _view(screen, f"Resultado da SEFAZ-{state}", content)


def _states(screen: curses.window) -> None:
    init_db()
    while True:
        settings = list_state_settings()
        states = sorted(settings)
        options = [
            f"{state}  {'ativo' if settings[state] else 'inativo'}" for state in states
        ]
        selected = _menu(screen, "Integrações estaduais", options)
        if selected is None:
            return
        state = states[selected]
        enabled = not settings[state]
        action = "ativar" if enabled else "desativar"
        if _confirm(screen, f"Deseja {action} {state}?"):
            set_state_enabled(state, enabled)


def _clients(screen: curses.window) -> None:
    init_db()
    clients = list_clients()
    lines = [
        f"{client.client_id}: {'ativo' if client.enabled else 'inativo'}, "
        f"webhook={'configurado' if client.webhook_url else 'ausente'}"
        for client in clients
    ]
    content = "\n".join(lines) if lines else "Nenhum cliente cadastrado."
    _view(screen, "Clientes", content)


def run(screen: curses.window) -> None:
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    while True:
        selected = _menu(
            screen,
            "Invoice Service",
            ["Consultar NFC-e", "Integrações estaduais", "Listar clientes", "Sair"],
        )
        if selected is None or selected == 3:
            return
        try:
            if selected == 0:
                _consult(screen)
            elif selected == 1:
                _states(screen)
            else:
                _clients(screen)
        except Exception:
            _message(screen, "Falha", "Não foi possível concluir a operação.")


def launch() -> None:
    """Abre a interface interativa em tela cheia no terminal."""

    if not sys.stdin.isatty() or not sys.stdout.isatty():
        typer.echo("O TUI precisa de um terminal interativo.", err=True)
        raise typer.Exit(code=2)
    try:
        curses.wrapper(run)
    except curses.error as exc:
        typer.echo("Não foi possível iniciar o TUI neste terminal.", err=True)
        raise typer.Exit(code=2) from exc
