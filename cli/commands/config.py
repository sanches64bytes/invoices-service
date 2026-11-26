from __future__ import annotations

from typing import Annotated

import typer

from config.settings import STATE_FLAG_FIELDS, set_state_enabled, state_enabled

app = typer.Typer(help="Gerencia as configurações do serviço.")
state_app = typer.Typer(help="Ativa ou desativa integrações estaduais de NFC-e.")
app.add_typer(state_app, name="state")


@state_app.command("list")
def list_states() -> None:
    """Lista o estado atual de cada integração estadual."""

    for state in STATE_FLAG_FIELDS:
        status = "enabled" if state_enabled(state) else "disabled"
        typer.echo(f"{state}: {status}")


@state_app.command("enable")
def enable_state(
    state: Annotated[str, typer.Argument(help="UF da integração, por exemplo SP.")],
) -> None:
    """Ativa uma integração estadual e persiste a flag no .env."""

    try:
        set_state_enabled(state, True)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Integração {state.upper()} ativada.")


@state_app.command("disable")
def disable_state(
    state: Annotated[str, typer.Argument(help="UF da integração, por exemplo AP.")],
) -> None:
    """Desativa uma integração estadual e persiste a flag no .env."""

    try:
        set_state_enabled(state, False)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Integração {state.upper()} desativada.")
