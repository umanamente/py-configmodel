"""Check the installed package's public types with mypy, without executing it."""
from pathlib import Path
from typing import Optional

from configmodel import (
    ConfigModel, batch, close, config_file, field, flush, nested_field, reload, write_template,
)


class App(ConfigModel):
    retries: int = field(3, validator=lambda n: n >= 0)
    tag: Optional[str] = None

    class Connection:
        port: int = 443


@config_file(Path("static.ini"), strict=True)
class Static(ConfigModel):
    enabled = False

    @nested_field("server")
    class Database(ConfigModel):
        name: str


def exercise(path: Path) -> None:
    app = App(path)
    with batch(app) as pending:
        pending.retries += 1
        pending.Connection.port = 8080
        pending.tag = "ok"
    port: int = app.Connection.port
    enabled: bool = Static.enabled
    name: str = Static.Database.name
    print(port, enabled, name)
    reload(app)
    flush(Static)
    close(app)
    write_template(App, path.with_suffix(".example.ini"))
