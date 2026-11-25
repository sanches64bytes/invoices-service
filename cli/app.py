import typer

from .commands.nfce import app as nfce_app

app = typer.Typer(
    name="invoice-service",
    help="Ferramentas de consulta e extração de documentos fiscais.",
    no_args_is_help=True,
)
app.add_typer(nfce_app, name="nfce")
