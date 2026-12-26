"""The in-memory and reopened model must agree on scalar types."""
from __future__ import annotations

import configparser
import threading
import traceback
from typing import Optional

import pytest

from configmodel import (
    ConfigConflictError, ConfigModel, ConfigReadError, ConfigSchemaError, ConfigValueError,
    ConfigWriteError, config_file, field,
)


class App(ConfigModel):
    enabled = False
    maxCount = 8
    threshold: float = 0.25
    username: str
    nickname: Optional[str] = None
    attempts: int | None = 3
    empty = ""
    optional = None


def test_round_trip(tmp_path):
    path = tmp_path / "app.ini"
    a = App(path)
    for app in a, App(path):
        assert app.enabled is False
        assert app.maxCount == 8
        assert type(app.threshold) is float
        assert app.empty == app.username == ""
        assert app.nickname is app.optional is None
        assert app.attempts == 3
    a.enabled = True
    a.maxCount = 0
    a.threshold = 2
    a.nickname = ""
    a.attempts = None
    a.optional = "@none"
    for app in a, App(path):
        assert app.enabled is True
        assert type(app.maxCount) is int and app.maxCount == 0
        assert app.threshold == 2.0 and type(app.threshold) is float
        assert app.nickname == ""
        assert app.attempts is None
        assert app.optional == "@none"


@pytest.mark.parametrize("raw, expected", list(configparser.ConfigParser.BOOLEAN_STATES.items()))
def test_boolean_spellings(tmp_path, raw, expected):
    path = tmp_path / "app.ini"
    path.write_text(f"[Global]\nenabled = {raw.upper()}\n", encoding="utf-8")
    assert App(path).enabled is expected


@pytest.mark.parametrize("key, value", [
    ("enabled", "False"), ("enabled", 1), ("maxCount", True),
    ("threshold", float("nan")), ("threshold", float("inf")), ("username", None),
])
def test_invalid_assignments_leave_state_untouched(tmp_path, key, value):
    path = tmp_path / "app.ini"
    app = App(path)
    before = path.read_bytes()
    previous = getattr(app, key)
    with pytest.raises(ConfigValueError, match=key.lower()):
        setattr(app, key, value)
    assert getattr(app, key) == previous
    assert path.read_bytes() == before


def test_invalid_input_does_not_generate_defaults(tmp_path):
    path = tmp_path / "app.ini"
    bad = b"[Global]\nenabled = unrecognized\n"
    path.write_bytes(bad)
    with pytest.raises(ConfigValueError, match="enabled"):
        App(path)
    assert path.read_bytes() == bad


def test_alias_validation_and_required_fields(tmp_path):
    class Service(ConfigModel):
        class Db:
            port: int = field(80, name="httpPort", validator=lambda x: 0 < x < 65536)
            host: str = field(required=True)

    path = tmp_path / "app.ini"
    with pytest.raises(ConfigValueError, match="host"):
        Service(path)
    assert not path.exists()
    path.write_bytes(b"[db]\nhost = db.local\nhttpPort = 123\n")
    app = Service(path)
    assert app.Db.port == 123
    with pytest.raises(ConfigValueError, match="httpport"):
        app.Db.port = -1
    app.Db.port = 443
    assert Service(path).Db.port == 443
    assert "httpport = 443" in path.read_text(encoding="utf-8")


def test_old_reading_rules_are_available(tmp_path):
    path = tmp_path / "app.ini"
    path.write_bytes(b"[Global]\nenabled = False\nmaxCount = 12\n")
    app = App(path, typed=False)
    assert app.enabled == "False"
    assert app.maxCount == "12"
    assert app.optional == ""
    assert App(path).enabled is False


def test_override_never_leaks_into_ini_or_an_error(tmp_path, monkeypatch):
    @config_file(tmp_path / "empty.ini", read_only=True)
    class Defaults(ConfigModel):
        key: str = field("sensitive-default", secret=True)
    assert Defaults.key == "sensitive-default"
    assert not (tmp_path / "empty.ini").exists()

    class Service(ConfigModel):
        token: str = field("sensitive-default", env="APP_TEST_TOKEN", secret=True)
        port: int = field(8080, env="APP_TEST_PORT")
        note = "base"

    path = tmp_path / "app.ini"
    path.write_bytes(b"[Global]\nport = 80\n")
    monkeypatch.setenv("APP_TEST_TOKEN", "from-env")
    monkeypatch.setenv("APP_TEST_PORT", "9090")
    s = Service(path)
    assert s.token == "from-env"
    assert s.port == 9090
    with pytest.raises(ConfigConflictError):
        s.port = 22
    with pytest.raises(ConfigWriteError):
        s.token = "rejected"
    s.note = "new"
    saved = path.read_text(encoding="utf-8")
    assert "port = 80" in saved
    assert all(t not in saved for t in ("sensitive-default", "9090", "from-env", "rejected"))
    monkeypatch.setenv("APP_TEST_PORT", "secret-string")
    with pytest.raises(ConfigValueError, match="port") as error:
        Service(path)
    assert "secret-string" not in str(error.value)
    monkeypatch.delenv("APP_TEST_PORT")
    assert Service(path).port == 80


def test_bad_schema_rejected_before_creation(tmp_path):
    class Broken(ConfigModel):
        option: list

    with pytest.raises(ConfigSchemaError, match="option"):
        Broken(tmp_path / "bad.ini")
    assert not list(tmp_path.iterdir())


def test_read_only_does_not_write_missing_keys(tmp_path):
    path = tmp_path / "settings.ini"
    path.write_bytes(b"# no automatic write\n[Global]\nmaxcount = 42\n")
    before = path.read_bytes()
    settings = App(path, read_only=True)
    assert settings.maxCount == 42 and settings.enabled is False
    with pytest.raises(ConfigWriteError):
        settings.maxCount = 10
    assert path.read_bytes() == before


@pytest.mark.parametrize("section", ["[Global]\n", ""])
def test_malformed_ini_does_not_expose_input_in_traceback(tmp_path, section):
    class Credentials(ConfigModel):
        token: str = field(secret=True)

    path = tmp_path / "app.ini"
    path.write_text(section + "token = hidden-marker%(missing)s\n", encoding="utf-8")
    with pytest.raises(ConfigReadError) as failure:
        Credentials(path, interpolation=True)
    assert "hidden-marker" not in "".join(traceback.format_exception(
        failure.type, failure.value, failure.tb
    ))


def test_metadata_without_default_does_not_make_int_nullable(tmp_path, monkeypatch):
    class Positive:
        def __init__(self):
            self.lock = threading.Lock()

        def __call__(self, value):
            with self.lock:
                return value > 0

    class Options(ConfigModel):
        count: int = field(env="TEST_COUNT", validator=Positive())

    monkeypatch.delenv("TEST_COUNT", raising=False)
    path = tmp_path / "app.ini"
    with pytest.raises(ConfigValueError):
        Options(path)
    path.write_bytes(b"[Global]\ncount = 4\n")
    app = Options(path)
    assert app.count == 4
    with pytest.raises(ConfigValueError):
        app.count = None


def test_float_overflow_is_a_validation_error(tmp_path):
    with pytest.raises(ConfigValueError, match="threshold"):
        App(tmp_path / "app.ini").threshold = 10 ** 10000
