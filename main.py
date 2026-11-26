#!.venv/bin/python
from api import api
from cli import app as cli_app
from config.celery import app as celery_app

app = api
__all__ = ("app", "main", "celery_app")


def main() -> None:
    cli_app()


if __name__ == "__main__":
    main()
