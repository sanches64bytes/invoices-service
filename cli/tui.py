"""Textual interface for local NFC-e operations."""

from __future__ import annotations

import json
import sys

import typer
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Checkbox,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    Static,
    TabbedContent,
    TabPane,
    TextArea,
)

from persistence import init_db
from persistence.clients import (
    clear_webhook,
    configure_webhook,
    create_client,
    delete_client,
    list_clients,
    rotate_auth_token,
    update_client,
    validate_webhook_url,
)
from persistence.models import ClientRecord, ProxyRecord
from persistence.proxies import (
    add_proxy,
    delete_proxy,
    display_proxy_url,
    edit_proxy,
    list_proxies,
    set_proxy_enabled,
    validate_proxy_url,
)
from persistence.settings import list_state_settings, set_state_enabled
from repositories.nfces.support import STATE_BY_CODE
from services.nfce import NFCeQuery, consult_nfce, serialize_invoice


class ConfirmScreen(ModalScreen[bool]):
    """Ask for confirmation before changing a state integration."""

    CSS = """
    ConfirmScreen { align: center middle; }
    #dialog { width: 56; height: 9; padding: 1 2; border: thick $accent;
              background: $surface; }
    #dialog Label { height: 2; width: 100%; content-align: center middle; }
    #dialog Horizontal { height: 3; align: center middle; }
    #dialog Button { margin: 0 1; }
    """

    def __init__(self, question: str) -> None:
        super().__init__()
        self.question = question

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label(self.question)
            with Horizontal():
                yield Button("Confirmar", variant="warning", id="confirm")
                yield Button("Cancelar", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "confirm")


class WebhookScreen(ModalScreen[tuple[str, bool]]):
    """Edit a webhook URL and optionally rotate its generated secret."""

    CSS = """
    WebhookScreen { align: center middle; }
    #webhook-dialog { width: 76; height: 18; padding: 1 2;
                      border: thick $accent; background: $surface; }
    #webhook-dialog Label { margin-top: 1; }
    #webhook-dialog Horizontal { height: 3; margin-top: 1; }
    #webhook-dialog Button { margin-right: 1; }
    #webhook-error { height: 2; }
    """

    def __init__(self, url: str | None, has_token: bool) -> None:
        super().__init__()
        self.url = url or ""
        self.has_token = has_token

    def compose(self) -> ComposeResult:
        with Vertical(id="webhook-dialog"):
            yield Label("URL HTTP/HTTPS do webhook")
            yield Input(value=self.url, placeholder="http(s)://...", id="webhook-url")
            if self.has_token and self.url:
                yield Checkbox("Gerar novo token do webhook", id="rotate-webhook-token")
            else:
                yield Label("Um token será gerado automaticamente.")
            yield Static("", id="webhook-error")
            with Horizontal():
                yield Button("Salvar", variant="primary", id="save-webhook")
                yield Button("Cancelar", id="cancel-webhook")

    def on_mount(self) -> None:
        self.query_one("#webhook-url", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel-webhook":
            self.dismiss(None)
            return
        url = self.query_one("#webhook-url", Input).value.strip()
        try:
            url = validate_webhook_url(url)
        except ValueError as exc:
            self.query_one("#webhook-error", Static).update(Text(str(exc)))
            return
        rotate = (
            self.query_one("#rotate-webhook-token", Checkbox).value
            if self.has_token and self.url
            else False
        )
        self.dismiss((url, rotate))


class TokenScreen(ModalScreen[None]):
    """Show a newly generated token exactly once."""

    CSS = """
    TokenScreen { align: center middle; }
    #token-dialog { width: 76; height: 14; padding: 1 2;
                    border: thick $warning; background: $surface; }
    #token-dialog Label { height: 2; }
    #token-value { width: 100%; height: 3; }
    #token-dialog Button { margin-top: 1; }
    """

    def __init__(self, client_id: int, token: str, *, webhook: bool = False) -> None:
        super().__init__()
        self.client_id = client_id
        self.token = token
        self.webhook = webhook

    def compose(self) -> ComposeResult:
        with Vertical(id="token-dialog"):
            kind = "webhook" if self.webhook else "autenticação"
            yield Label(
                f"Token de {kind} do cliente {self.client_id}. Copie agora; "
                "exibido só uma vez."
            )
            yield TextArea(self.token, read_only=True, id="token-value")
            yield Button("Fechar", variant="primary", id="close-token")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "close-token":
            self.query_one("#token-value", TextArea).load_text("")
            self.token = ""
            self.dismiss(None)


class ProxyScreen(ModalScreen[str]):
    """Collect a proxy URL without displaying stored credentials."""

    CSS = """
    ProxyScreen { align: center middle; }
    #proxy-dialog { width: 76; height: 15; padding: 1 2;
                    border: thick $accent; background: $surface; }
    #proxy-dialog Horizontal { height: 3; margin-top: 1; }
    #proxy-error { height: 2; }
    """

    def __init__(self, editing: bool = False) -> None:
        super().__init__()
        self.editing = editing

    def compose(self) -> ComposeResult:
        with Vertical(id="proxy-dialog"):
            action = "Nova URL" if self.editing else "URL"
            yield Label(f"{action} HTTP/HTTPS do proxy (credenciais ocultas)")
            yield Input(placeholder="http://host:porta", password=True, id="proxy-url")
            yield Static("", id="proxy-error")
            with Horizontal():
                yield Button("Salvar", variant="primary", id="save-proxy")
                yield Button("Cancelar", id="cancel-proxy")

    def on_mount(self) -> None:
        self.query_one("#proxy-url", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel-proxy":
            self.query_one("#proxy-url", Input).value = ""
            self.dismiss(None)
            return
        try:
            url = validate_proxy_url(self.query_one("#proxy-url", Input).value)
        except ValueError as exc:
            self.query_one("#proxy-error", Static).update(Text(str(exc)))
            return
        self.query_one("#proxy-url", Input).value = ""
        self.dismiss(url)


class InvoiceApp(App[None]):
    """Consult invoices and manage local state settings."""

    TITLE = "Invoice Service"
    BINDINGS = [("ctrl+q", "quit", "Sair"), ("f5", "refresh", "Atualizar")]
    CSS = """
    Screen { background: $background; }
    TabPane { padding: 1 2; }
    .field-label { margin: 1 0 0 0; }
    #query-actions, .table-actions, .client-actions { height: 3; margin: 1 0; }
    Button { margin-right: 1; }
    #query-status, #states-status, #clients-status, #proxies-status { height: 2; }
    #result { height: 1fr; border: round $accent; }
    DataTable { height: 1fr; border: round $accent; }
    """

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with TabbedContent():
            with TabPane("Consultar NFC-e", id="consult-tab"):
                yield Label("Chave de acesso", classes="field-label")
                yield Input(
                    placeholder="44 dígitos; opcional com QR Code", id="access-key"
                )
                yield Label("QR Code", classes="field-label")
                yield Input(
                    placeholder="Payload ou URL pública; opcional com chave",
                    max_length=2048,
                    id="qr-code",
                )
                with Horizontal(id="query-actions"):
                    yield Checkbox("Usar fallback", id="fallback")
                    yield Button("Consultar", variant="primary", id="consult")
                yield Static("Informe a chave ou o QR Code.", id="query-status")
                yield TextArea(read_only=True, soft_wrap=True, id="result")
            with TabPane("Estados", id="states-tab"):
                with Horizontal(classes="table-actions"):
                    yield Button("Atualizar", id="refresh-states")
                    yield Button("Alternar estado selecionado", id="toggle-state")
                yield Static("Selecione uma UF na tabela.", id="states-status")
                yield DataTable(cursor_type="row", id="states")
            with TabPane("Clientes", id="clients-tab"):
                with Horizontal(classes="client-actions"):
                    yield Button("Atualizar", id="refresh-clients")
                    yield Button("Novo cliente", variant="primary", id="create-client")
                    yield Button("Ativar/desativar", id="toggle-client")
                with Horizontal(classes="client-actions"):
                    yield Button("Adicionar/editar webhook", id="edit-webhook")
                    yield Button("Remover webhook", id="clear-webhook")
                with Horizontal(classes="client-actions"):
                    yield Button("Renovar token", id="rotate-token")
                    yield Button("Excluir cliente", variant="error", id="delete-client")
                yield Static("Tokens não são exibidos.", id="clients-status")
                yield DataTable(cursor_type="row", id="clients")
            with TabPane("Proxies", id="proxies-tab"):
                with Horizontal(classes="table-actions"):
                    yield Button("Atualizar", id="refresh-proxies")
                    yield Button("Adicionar", variant="primary", id="add-proxy")
                    yield Button("Editar URL", id="edit-proxy")
                with Horizontal(classes="table-actions"):
                    yield Button("Ativar/desativar", id="toggle-proxy")
                    yield Button("Excluir", variant="error", id="delete-proxy")
                yield Static("Credenciais não são exibidas.", id="proxies-status")
                yield DataTable(cursor_type="row", id="proxies")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#states", DataTable).add_columns("UF", "Situação")
        self.query_one("#clients", DataTable).add_columns("ID", "Situação", "Webhook")
        self.query_one("#proxies", DataTable).add_columns("ID", "Situação", "Destino")
        self._refresh_states()
        self._refresh_clients()
        self._refresh_proxies()
        self.query_one("#access-key", Input).focus()

    def _set_status(self, selector: str, message: str) -> None:
        self.query_one(selector, Static).update(Text(message))

    def _refresh_states(self) -> None:
        try:
            init_db()
            settings = list_state_settings()
        except Exception:
            self._set_status("#states-status", "Não foi possível carregar os estados.")
            return
        table = self.query_one("#states", DataTable)
        table.clear()
        for state, enabled in sorted(settings.items()):
            table.add_row(state, "Ativo" if enabled else "Inativo", key=state)
        self._set_status("#states-status", f"{len(settings)} estados carregados.")

    def _refresh_clients(self) -> None:
        try:
            init_db()
            clients = list_clients()
        except Exception:
            self._set_status("#clients-status", "Não foi possível carregar clientes.")
            return
        table = self.query_one("#clients", DataTable)
        table.clear()
        self._clients_by_id = {client.client_id: client for client in clients}
        for client in clients:
            table.add_row(
                str(client.client_id),
                "Ativo" if client.enabled else "Inativo",
                "Configurado" if client.webhook_url else "Ausente",
                key=str(client.client_id),
            )
        self._set_status("#clients-status", f"{len(clients)} clientes carregados.")

    def _refresh_proxies(self) -> None:
        try:
            init_db()
            proxies = list_proxies()
        except Exception:
            self._set_status("#proxies-status", "Não foi possível carregar proxies.")
            return
        table = self.query_one("#proxies", DataTable)
        table.clear()
        self._proxies_by_id = {proxy.proxy_id: proxy for proxy in proxies}
        for proxy in proxies:
            table.add_row(
                str(proxy.proxy_id),
                "Ativo" if proxy.enabled else "Inativo",
                display_proxy_url(proxy.url),
                key=str(proxy.proxy_id),
            )
        self._set_status("#proxies-status", f"{len(proxies)} proxies carregados.")

    def action_refresh(self) -> None:
        active = self.query_one(TabbedContent).active
        if active == "states-tab":
            self._refresh_states()
        elif active == "clients-tab":
            self._refresh_clients()
        elif active == "proxies-tab":
            self._refresh_proxies()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        match event.button.id:
            case "consult":
                self._start_consultation()
            case "refresh-states":
                self._refresh_states()
            case "refresh-clients":
                self._refresh_clients()
            case "refresh-proxies":
                self._refresh_proxies()
            case "add-proxy":
                self._edit_proxy(None)
            case "edit-proxy":
                proxy = self._selected_proxy()
                if proxy is not None:
                    self._edit_proxy(proxy)
            case "toggle-proxy":
                self._request_proxy_toggle()
            case "delete-proxy":
                self._request_proxy_delete()
            case "toggle-state":
                self._request_state_toggle()
            case "create-client":
                self._create_client()
            case "toggle-client":
                self._request_client_toggle()
            case "edit-webhook":
                self._edit_webhook()
            case "clear-webhook":
                self._request_webhook_clear()
            case "rotate-token":
                self._request_token_rotation()
            case "delete-client":
                self._request_client_delete()

    def _selected_proxy(self) -> ProxyRecord | None:
        table = self.query_one("#proxies", DataTable)
        if table.row_count == 0:
            self._set_status("#proxies-status", "Nenhum proxy selecionado.")
            return None
        proxy_id = int(str(table.get_row_at(table.cursor_row)[0]))
        return self._proxies_by_id.get(proxy_id)

    def _edit_proxy(self, proxy: ProxyRecord | None) -> None:
        def after_edit(url: str | None) -> None:
            if url is None:
                return
            try:
                updated = (
                    add_proxy(url) if proxy is None else edit_proxy(proxy.proxy_id, url)
                )
            except Exception:
                self._set_status("#proxies-status", "Não foi possível salvar o proxy.")
                return
            self._refresh_proxies()
            if updated is not None:
                self._set_status("#proxies-status", f"Proxy {updated.proxy_id} salvo.")

        self.push_screen(ProxyScreen(editing=proxy is not None), after_edit)

    def _request_proxy_toggle(self) -> None:
        proxy = self._selected_proxy()
        if proxy is None:
            return
        enabled = not proxy.enabled
        action = "ativar" if enabled else "desativar"

        def after_confirmation(confirmed: bool | None) -> None:
            if confirmed:
                try:
                    set_proxy_enabled(proxy.proxy_id, enabled)
                except Exception:
                    self._set_status(
                        "#proxies-status", "Não foi possível atualizar o proxy."
                    )
                    return
                self._refresh_proxies()

        self.push_screen(
            ConfirmScreen(f"Deseja {action} o proxy {proxy.proxy_id}?"),
            after_confirmation,
        )

    def _request_proxy_delete(self) -> None:
        proxy = self._selected_proxy()
        if proxy is None:
            return

        def after_confirmation(confirmed: bool | None) -> None:
            if confirmed:
                try:
                    delete_proxy(proxy.proxy_id)
                except Exception:
                    self._set_status(
                        "#proxies-status", "Não foi possível excluir o proxy."
                    )
                    return
                self._refresh_proxies()

        self.push_screen(
            ConfirmScreen(f"Excluir o proxy {proxy.proxy_id}?"), after_confirmation
        )

    def _request_state_toggle(self) -> None:
        table = self.query_one("#states", DataTable)
        if not table.row_count:
            self._set_status("#states-status", "Nenhuma UF disponível.")
            return
        state = str(table.get_row_at(table.cursor_row)[0])
        enabled = str(table.get_row_at(table.cursor_row)[1]) == "Inativo"
        action = "ativar" if enabled else "desativar"

        def after_confirmation(confirmed: bool | None) -> None:
            if confirmed:
                try:
                    set_state_enabled(state, enabled)
                except Exception:
                    self._set_status(
                        "#states-status", "Não foi possível atualizar a UF."
                    )
                    return
                self._refresh_states()
                self._set_status("#states-status", f"UF {state} atualizada.")

        self.push_screen(ConfirmScreen(f"Deseja {action} {state}?"), after_confirmation)

    def _selected_client(self) -> ClientRecord | None:
        table = self.query_one("#clients", DataTable)
        if table.row_count == 0:
            self._set_status("#clients-status", "Nenhum cliente selecionado.")
            return None
        client_id = int(str(table.get_row_at(table.cursor_row)[0]))
        return self._clients_by_id.get(client_id)

    def _create_client(self) -> None:
        try:
            client, token = create_client()
        except Exception:
            self._set_status("#clients-status", "Não foi possível criar o cliente.")
            return
        self._refresh_clients()
        self.push_screen(TokenScreen(client.client_id, token))

    def _request_client_toggle(self) -> None:
        client = self._selected_client()
        if client is None:
            return
        enabled = not client.enabled
        action = "ativar" if enabled else "desativar"

        def after_confirmation(confirmed: bool | None) -> None:
            if not confirmed:
                return
            try:
                updated = update_client(client.client_id, enabled=enabled)
            except Exception:
                self._set_status(
                    "#clients-status", "Não foi possível atualizar o cliente."
                )
                return
            self._refresh_clients()
            if updated is not None:
                self._set_status(
                    "#clients-status", f"Cliente {client.client_id} atualizado."
                )

        self.push_screen(
            ConfirmScreen(f"Deseja {action} o cliente {client.client_id}?"),
            after_confirmation,
        )

    def _edit_webhook(self) -> None:
        client = self._selected_client()
        if client is None:
            return

        def after_edit(values: tuple[str, bool] | None) -> None:
            if values is None:
                return
            url, rotate = values
            try:
                updated, token = configure_webhook(
                    client.client_id, url, rotate_token=rotate
                )
            except Exception:
                self._set_status(
                    "#clients-status", "Não foi possível salvar o webhook."
                )
                return
            self._refresh_clients()
            self._set_status(
                "#clients-status", f"Webhook do cliente {client.client_id} salvo."
            )
            if token is not None:
                self.push_screen(TokenScreen(updated.client_id, token, webhook=True))

        self.push_screen(
            WebhookScreen(client.webhook_url, bool(client.webhook_token)), after_edit
        )

    def _request_webhook_clear(self) -> None:
        client = self._selected_client()
        if client is None:
            return
        if not client.webhook_url and not client.webhook_token:
            self._set_status("#clients-status", "Este cliente não tem webhook.")
            return

        def after_confirmation(confirmed: bool | None) -> None:
            if not confirmed:
                return
            try:
                removed = clear_webhook(client.client_id)
            except Exception:
                self._set_status(
                    "#clients-status", "Não foi possível remover o webhook."
                )
                return
            self._refresh_clients()
            if removed:
                self._set_status(
                    "#clients-status",
                    f"Webhook do cliente {client.client_id} removido.",
                )

        self.push_screen(
            ConfirmScreen(f"Remover o webhook do cliente {client.client_id}?"),
            after_confirmation,
        )

    def _request_token_rotation(self) -> None:
        client = self._selected_client()
        if client is None:
            return

        def after_confirmation(confirmed: bool | None) -> None:
            if not confirmed:
                return
            try:
                result = rotate_auth_token(client.client_id)
            except Exception:
                self._set_status("#clients-status", "Não foi possível renovar o token.")
                return
            if result is None:
                self._set_status("#clients-status", "Cliente não encontrado.")
                return
            updated, token = result
            self._refresh_clients()
            self.push_screen(TokenScreen(updated.client_id, token))

        self.push_screen(
            ConfirmScreen(f"Renovar o token do cliente {client.client_id}?"),
            after_confirmation,
        )

    def _request_client_delete(self) -> None:
        client = self._selected_client()
        if client is None:
            return

        def after_confirmation(confirmed: bool | None) -> None:
            if not confirmed:
                return
            try:
                removed = delete_client(client.client_id)
            except Exception:
                self._set_status(
                    "#clients-status", "Não foi possível excluir o cliente."
                )
                return
            self._refresh_clients()
            if removed:
                self._set_status(
                    "#clients-status", f"Cliente {client.client_id} excluído."
                )

        self.push_screen(
            ConfirmScreen(
                f"Excluir o cliente {client.client_id} e invalidar seu token?"
            ),
            after_confirmation,
        )

    def _start_consultation(self) -> None:
        access_key = self.query_one("#access-key", Input).value.strip() or None
        qr_code = self.query_one("#qr-code", Input).value.strip() or None
        fallback = self.query_one("#fallback", Checkbox).value
        try:
            init_db()
            query = NFCeQuery.from_values(
                access_key=access_key, qr_code=qr_code, fallback=fallback
            )
        except ValueError as exc:
            self._set_status("#query-status", str(exc))
            return
        except Exception:
            self._set_status("#query-status", "Não foi possível validar a consulta.")
            return
        state = STATE_BY_CODE[query.access_key[:2]]
        self.query_one("#consult", Button).disabled = True
        self.query_one("#result", TextArea).load_text("")
        self._set_status("#query-status", f"Consultando a SEFAZ-{state}...")
        self._consult_in_background(query, state)

    @work(thread=True, exclusive=True)
    def _consult_in_background(self, query: NFCeQuery, state: str) -> None:
        partial = False

        def on_attempt(attempt: int) -> None:
            self.call_from_thread(
                self._set_status,
                "#query-status",
                f"SEFAZ-{state}: tentativa {attempt}...",
            )

        def on_partial(_error: Exception) -> None:
            nonlocal partial
            partial = True

        try:
            invoice = consult_nfce(query, on_attempt=on_attempt, on_partial=on_partial)
            content = json.dumps(
                serialize_invoice(invoice), ensure_ascii=False, indent=2
            )
        except Exception:
            self.call_from_thread(self._finish_consultation, None, state, False)
            return
        self.call_from_thread(self._finish_consultation, content, state, partial)

    def _finish_consultation(
        self, content: str | None, state: str, partial: bool
    ) -> None:
        self.query_one("#consult", Button).disabled = False
        if content is None:
            self._set_status("#query-status", "Não foi possível consultar a NFC-e.")
            return
        self.query_one("#result", TextArea).load_text(content)
        level = "resumo" if partial else "resultado"
        self._set_status("#query-status", f"SEFAZ-{state}: {level} disponível.")


def launch() -> None:
    """Abre a interface interativa em tela cheia no terminal."""

    if not sys.stdin.isatty() or not sys.stdout.isatty():
        typer.echo("O TUI precisa de um terminal interativo.", err=True)
        raise typer.Exit(code=2)
    InvoiceApp().run()
