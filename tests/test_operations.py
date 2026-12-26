from unittest.mock import patch

import pytest

from configmodel import (
    ConfigConflictError, ConfigModel, ConfigReadError, ConfigSchemaError,
    ConfigValueError, ConfigWriteError, batch, close, config_file, field,
    flush, reload, write_template,
)
from configmodel import _ini_file


class Settings(ConfigModel):
    mode = "dark"
    retries = 1

    class Account:
        name = "guest"


def test_commit_once_and_read_staged_values(tmp_path):
    path = tmp_path / "app.ini"
    config = Settings(path)
    with patch.object(_ini_file, "replace", wraps=_ini_file.replace) as save:
        with batch(config) as staged:
            staged.retries = 2
            staged.Account.name = "one"
            assert config.retries == 2
            assert config.Account.name == "one"
            with batch(config.Account):
                staged.Account.name = "two"
            assert config.Account.name == "two"
            save.assert_not_called()
            assert "guest" in path.read_text(encoding="utf-8")
        save.assert_called_once()
    reopened = Settings(path)
    assert (reopened.retries, reopened.Account.name) == (2, "two")


def test_rollback_and_conflicts(tmp_path):
    path = tmp_path / "app.ini"
    app = Settings(path)
    before = path.read_bytes()
    with pytest.raises(RuntimeError):
        with batch(app):
            app.mode = "light"
            for op in reload, flush, close:
                with pytest.raises(ConfigConflictError):
                    op(app)
            with pytest.raises(ConfigValueError):
                with batch(app):
                    app.mode = "invalidated"
                    app.retries = "invalid"
            assert app.mode == "light"
            raise RuntimeError("rollback")
    assert app.mode == "dark" and path.read_bytes() == before
    with patch.object(_ini_file.os, "replace", side_effect=OSError):
        with pytest.raises(ConfigWriteError):
            with batch(app):
                app.mode = "rejected"
                app.retries = 3
    assert (app.mode, app.retries) == ("dark", 1)
    assert path.read_bytes() == before


def test_reload_and_close_static(tmp_path, monkeypatch):
    path = tmp_path / "app.ini"

    @config_file(path)
    class App(ConfigModel):
        retries: int = field(2, env="RETRY_COUNT_TEST")
        other = "initial"

    with batch(App):
        App.other = "second"
    flush(App)
    path.write_bytes(b"[Global]\nretries = 4\n")
    before = path.read_bytes()
    monkeypatch.setenv("RETRY_COUNT_TEST", "6")
    reload(App)
    assert App.retries == 6 and App.other == "initial"
    monkeypatch.delenv("RETRY_COUNT_TEST")
    reload(App)
    assert App.retries == 4 and path.read_bytes() == before
    path.write_bytes(b"malformed")
    with pytest.raises(ConfigReadError):
        reload(App)
    assert App.retries == 4
    close(App)
    close(App)
    with pytest.raises(ValueError, match="closed"):
        App.retries = 10


def test_read_only_never_creates_a_missing_file(tmp_path):
    path = tmp_path / "missing.ini"
    config = Settings(path, read_only=True)
    reload(config)
    assert not path.exists()
    with pytest.raises(ConfigWriteError):
        with batch(config):
            pass
    with pytest.raises(ConfigSchemaError):
        reload(Settings())


def test_reload_keeps_pending_changes(tmp_path):
    path = tmp_path / "delayed.ini"
    config = Settings(path)
    config._serializer._set_delayed_write(True, 60)
    try:
        config.retries = 2
        with pytest.raises(ConfigConflictError):
            reload(config)
        flush(config)
        reload(config)
        assert config.retries == 2
    finally:
        close(config)


def test_undeclared_template_data_is_not_copied(tmp_path, monkeypatch):
    path = tmp_path / "example.ini"
    monkeypatch.setenv("TEMPLATE_SERVER", "sensitive-env")

    class App(ConfigModel):
        host: str = field("localhost", env="TEMPLATE_SERVER")
        password: str = field("sensitive-default", secret=True)
        email: str = field(required=True)

        class Db:
            port = 5432

    write_template(App, path)
    data = path.read_text(encoding="utf-8")
    assert "host = localhost" in data and "port = 5432" in data
    assert "email = " in data
    assert "password" not in data and "sensitive" not in data
    with pytest.raises(ConfigWriteError):
        write_template(App, path)
    assert path.read_text(encoding="utf-8") == data
    actual = tmp_path / "actual.ini"
    actual.write_bytes(b"[Global]\nemail = real@example.org\n")
    config_file(actual)(App)
    App.Db.port = 123
    another = tmp_path / "another.ini"
    write_template(App, another)
    assert another.read_text(encoding="utf-8") == data


def test_atomic_template_creation_loses_no_race(tmp_path):
    path = tmp_path / "example.ini"
    link = _ini_file.os.link

    def competing_writer(source, target):
        path.write_bytes(b"created by someone else")
        link(source, target)

    with patch.object(_ini_file.os, "link", competing_writer):
        with pytest.raises(ConfigWriteError):
            write_template(Settings, path)
    assert path.read_bytes() == b"created by someone else"
    assert list(tmp_path.iterdir()) == [path]
