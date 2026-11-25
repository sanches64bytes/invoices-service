from api import api
from cli import app as cli_app

app = api
__all__ = ("app", "main")


def main() -> None:
    cli_app()


if __name__ == "__main__":
    main()
