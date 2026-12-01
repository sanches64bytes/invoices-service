import typer

from utils.project import get_version

from .commands.config import app as config_app
from .commands.nfce import app as nfce_app
from .tui import launch

app = typer.Typer(
    name="invoice-service",
    help="Ferramentas de consulta e extração de documentos fiscais.",
    no_args_is_help=True,
)
app.add_typer(nfce_app, name="nfce")
app.add_typer(config_app, name="config")
app.command("tui")(launch)


@app.command()
def version() -> None:
    """Exibe a versão do serviço."""

    typer.echo(get_version())
