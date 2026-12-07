from __future__ import annotations

from typing import Annotated

import typer

from persistence import init_db
from persistence.clients import (
    clear_webhook,
    configure_webhook,
    create_client,
    delete_client,
    get_client_by_id,
    list_clients,
    rotate_auth_token,
    save_webhook,
    update_client,
)
from persistence.proxies import (
    add_proxy,
    delete_proxy,
    display_proxy_url,
    edit_proxy,
    list_proxies,
    set_proxy_enabled,
)
from persistence.settings import (
    STATE_SETTING_KEYS,
    get_state_enabled,
    set_state_enabled,
)

app = typer.Typer(help="Gerencia as configurações do serviço.")
state_app = typer.Typer(help="Ativa ou desativa integrações estaduais de NFC-e.")
client_app = typer.Typer(help="Gerencia clientes e seus webhooks.")
proxy_app = typer.Typer(help="Gerencia o pool rotativo de proxies do sistema.")
app.add_typer(state_app, name="state")
app.add_typer(client_app, name="client")
app.add_typer(proxy_app, name="proxy")


@proxy_app.command("list")
def list_proxies_command() -> None:
    """Lista proxies sem mostrar credenciais."""

    init_db()
    for proxy in list_proxies():
        status = "enabled" if proxy.enabled else "disabled"
        typer.echo(f"{proxy.proxy_id}: {status}, {display_proxy_url(proxy.url)}")


@proxy_app.command("add")
def add_proxy_command(
    url: Annotated[str, typer.Argument(help="URL HTTP/HTTPS do proxy.")],
) -> None:
    """Adiciona um proxy ativo ao pool global."""

    try:
        init_db()
        proxy = add_proxy(url)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Proxy {proxy.proxy_id} adicionado: {display_proxy_url(proxy.url)}")


@proxy_app.command("edit")
def edit_proxy_command(
    proxy_id: Annotated[int, typer.Argument(help="ID do proxy.")],
    url: Annotated[str, typer.Argument(help="Nova URL HTTP/HTTPS.")],
) -> None:
    """Substitui a URL de um proxy."""

    try:
        init_db()
        proxy = edit_proxy(proxy_id, url)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    if proxy is None:
        typer.echo(f"Proxy não encontrado: {proxy_id}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Proxy {proxy_id} atualizado: {display_proxy_url(proxy.url)}")


def _set_proxy_status(proxy_id: int, enabled: bool) -> None:
    init_db()
    proxy = set_proxy_enabled(proxy_id, enabled)
    if proxy is None:
        typer.echo(f"Proxy não encontrado: {proxy_id}", err=True)
        raise typer.Exit(code=1)
    status = "ativado" if enabled else "desativado"
    typer.echo(f"Proxy {proxy_id} {status}.")


@proxy_app.command("enable")
def enable_proxy_command(
    proxy_id: Annotated[int, typer.Argument(help="ID do proxy.")],
) -> None:
    """Inclui um proxy na rotação."""

    _set_proxy_status(proxy_id, True)


@proxy_app.command("disable")
def disable_proxy_command(
    proxy_id: Annotated[int, typer.Argument(help="ID do proxy.")],
) -> None:
    """Retira um proxy da rotação sem apagar o cadastro."""

    _set_proxy_status(proxy_id, False)


@proxy_app.command("delete")
def delete_proxy_command(
    proxy_id: Annotated[int, typer.Argument(help="ID do proxy.")],
    confirm: Annotated[
        bool, typer.Option("--yes", help="Confirma a exclusão sem perguntar.")
    ] = False,
) -> None:
    """Exclui um proxy do pool global."""

    if not confirm:
        typer.confirm(f"Excluir o proxy {proxy_id}?", abort=True)
    init_db()
    if not delete_proxy(proxy_id):
        typer.echo(f"Proxy não encontrado: {proxy_id}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Proxy {proxy_id} excluído.")


@state_app.command("list")
def list_states() -> None:
    """Lista o estado atual de cada integração estadual."""

    init_db()
    for state in STATE_SETTING_KEYS:
        status = "enabled" if get_state_enabled(state) else "disabled"
        typer.echo(f"{state}: {status}")


@state_app.command("enable")
def enable_state(
    state: Annotated[str, typer.Argument(help="UF da integração, por exemplo SP.")],
) -> None:
    """Ativa uma integração estadual e persiste a configuração no banco."""

    try:
        init_db()
        set_state_enabled(state, True)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Integração {state.upper()} ativada.")


@state_app.command("disable")
def disable_state(
    state: Annotated[str, typer.Argument(help="UF da integração, por exemplo AP.")],
) -> None:
    """Desativa uma integração estadual e persiste a configuração no banco."""

    try:
        init_db()
        set_state_enabled(state, False)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    typer.echo(f"Integração {state.upper()} desativada.")


@client_app.command("create")
def create() -> None:
    """Gera um token de autenticação para um novo cliente."""

    try:
        init_db()
        client, auth_token = create_client()
    except Exception as exc:
        typer.echo(f"Falha ao registrar cliente: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Cliente registrado: {client.client_id}")
    typer.echo(f"Token de autenticação (guarde agora): {auth_token}")


@client_app.command("webhook")
def webhook(
    client_id: Annotated[
        int,
        typer.Option("--client-id", help="ID inteiro do cliente."),
    ],
    url: Annotated[
        str,
        typer.Option("--url", help="URL HTTP/HTTPS que receberá os eventos."),
    ],
    webhook_token: Annotated[
        str | None,
        typer.Option(
            "--webhook-token", help="Token manual legado; por padrão é gerado."
        ),
    ] = None,
    rotate_token: Annotated[
        bool,
        typer.Option("--rotate-token", help="Gera um novo token do webhook."),
    ] = False,
) -> None:
    """Define ou atualiza o webhook de um cliente."""

    if webhook_token is not None and rotate_token:
        typer.echo("Escolha --webhook-token ou --rotate-token.", err=True)
        raise typer.Exit(code=2)
    try:
        init_db()
        if webhook_token is not None:
            client = save_webhook(
                client_id=client_id,
                webhook_url=url,
                webhook_token=webhook_token,
            )
            generated_token = None
        else:
            client, generated_token = configure_webhook(
                client_id, url, rotate_token=rotate_token
            )
    except Exception as exc:
        typer.echo(f"Falha ao configurar webhook: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Webhook configurado para o cliente: {client.client_id}")
    if generated_token is not None:
        typer.echo(f"Token do webhook (guarde agora): {generated_token}")


@client_app.command("clear-webhook")
def clear_client_webhook(
    client_id: Annotated[int, typer.Argument(help="ID inteiro do cliente.")],
    confirm: Annotated[
        bool,
        typer.Option("--yes", help="Confirma a remoção sem perguntar."),
    ] = False,
) -> None:
    """Remove a URL e o token do webhook de um cliente."""

    if not confirm:
        typer.confirm(f"Remover o webhook do cliente {client_id}?", abort=True)
    init_db()
    if not clear_webhook(client_id):
        typer.echo(f"Cliente não encontrado: {client_id}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Webhook removido do cliente: {client_id}")


@client_app.command("rotate-token")
def rotate_token(
    client_id: Annotated[int, typer.Argument(help="ID inteiro do cliente.")],
) -> None:
    """Gera um novo token e invalida o token anterior."""

    try:
        init_db()
        result = rotate_auth_token(client_id)
    except Exception as exc:
        typer.echo(f"Falha ao atualizar token: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    if result is None:
        typer.echo(f"Cliente não encontrado: {client_id}", err=True)
        raise typer.Exit(code=1)
    client, auth_token = result
    typer.echo(f"Token atualizado para o cliente: {client.client_id}")
    typer.echo(f"Novo token de autenticação (guarde agora): {auth_token}")


@client_app.command("list")
def list_clients_command() -> None:
    """Lista clientes sem exibir tokens ou hashes."""

    init_db()
    for client in list_clients():
        webhook_status = "configured" if client.webhook_url else "not_configured"
        status = "enabled" if client.enabled else "disabled"
        typer.echo(f"{client.client_id}: {status}, webhook={webhook_status}")


@client_app.command("show")
def show_client(
    client_id: Annotated[int, typer.Argument(help="ID inteiro do cliente.")],
) -> None:
    """Exibe os dados públicos de um cliente."""

    init_db()
    client = get_client_by_id(client_id)
    if client is None:
        typer.echo(f"Cliente não encontrado: {client_id}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"id: {client.client_id}")
    typer.echo(f"enabled: {client.enabled}")
    typer.echo(f"webhook_url: {client.webhook_url or '-'}")
    typer.echo(f"webhook_configured: {bool(client.webhook_token)}")


@client_app.command("update")
def update_client_command(
    client_id: Annotated[int, typer.Argument(help="ID inteiro do cliente.")],
    enabled: Annotated[
        bool | None,
        typer.Option("--enabled/--disabled", help="Ativa ou desativa o cliente."),
    ] = None,
    webhook_url: Annotated[
        str | None,
        typer.Option("--webhook-url", help="Nova URL do webhook."),
    ] = None,
    webhook_token: Annotated[
        str | None,
        typer.Option("--webhook-token", help="Novo token do webhook."),
    ] = None,
) -> None:
    """Atualiza status ou webhook de um cliente."""

    if enabled is None and webhook_url is None and webhook_token is None:
        typer.echo("Informe ao menos uma opção de atualização.", err=True)
        raise typer.Exit(code=2)
    try:
        init_db()
        client = update_client(
            client_id,
            enabled=enabled,
            webhook_url=webhook_url,
            webhook_token=webhook_token,
        )
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc
    if client is None:
        typer.echo(f"Cliente não encontrado: {client_id}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Cliente atualizado: {client.client_id}")


@client_app.command("delete")
def delete_client_command(
    client_id: Annotated[int, typer.Argument(help="ID inteiro do cliente.")],
    confirm: Annotated[
        bool,
        typer.Option("--yes", help="Confirma a exclusão sem perguntar."),
    ] = False,
) -> None:
    """Remove um cliente e impede novos acessos com seu token."""

    if not confirm:
        typer.confirm(f"Excluir o cliente {client_id}?", abort=True)
    init_db()
    if not delete_client(client_id):
        typer.echo(f"Cliente não encontrado: {client_id}", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Cliente removido: {client_id}")
