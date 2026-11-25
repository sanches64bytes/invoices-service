import tomllib
from pathlib import Path

__version__: str | None = None


def get_version() -> str | None:
    """Retrieve the project version directly from the pyproject.toml file."""
    global __version__
    if __version__ is None:
        for parent in Path(__file__).resolve().parents:
            pyproject = parent / "pyproject.toml"
            if pyproject.exists():
                with pyproject.open("rb") as f:
                    data = tomllib.load(f)
                __version__ = data["project"]["version"]
    return __version__
