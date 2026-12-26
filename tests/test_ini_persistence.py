import configparser
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

import pytest

from configmodel import ConfigModel, config_file, nested_field
from configmodel.errors import (
    ConfigReadError, ConfigSchemaError, ConfigValueError, ConfigWriteError,
)
from configmodel.SerializerBase import SerializerBase
from configmodel.SerializerIni import SerializerIni


class Settings(ConfigModel):
    name = "untitled"
    other = "unchanged"


def read(path):
    ini = configparser.ConfigParser(interpolation=None)
    with path.open(encoding="utf-8") as stream:
        ini.read_file(stream)
    return ini


def test_read_error_does_not_reset_existing_file(tmp_path):
    path = tmp_path / "app.ini"
    original = b"[Global]\nname = existing\n[other]\nx = y\n"
    path.write_bytes(original)
    with patch("configmodel._ini_file.open", side_effect=PermissionError, create=True):
        with pytest.raises(ConfigReadError) as exc:
            Settings(path)
    assert isinstance(exc.value.__cause__, PermissionError)
    assert path.read_bytes() == original


def test_syntax_error_preserves_file(tmp_path):
    path = tmp_path / "app.ini"
    path.write_bytes(b"broken")
    with pytest.raises(ConfigReadError):
        Settings(path)
    assert path.read_bytes() == b"broken"


def fail_write(self, stream):
    stream.write("[Global]\n")
    raise OSError("simulated partial write")


@pytest.mark.parametrize("failure", ["write", "replace", "fsync"])
def test_failed_commit_rolls_back_memory_and_disk(tmp_path, monkeypatch, failure):
    path = tmp_path / "app.ini"
    app = Settings(path)
    app.name = "before"
    original = path.read_bytes()
    with monkeypatch.context() as faults:
        if failure == "write":
            faults.setattr(configparser.ConfigParser, "write", fail_write)
        else:
            def fail(*args):
                raise PermissionError("simulated I/O error")
            faults.setattr(os, failure, fail)
        with pytest.raises(ConfigWriteError):
            app.name = "rejected"
    assert app.name == "before"
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]
    app.other = "ok"
    assert read(path)["Global"]["name"] == "before"


def test_failed_creation_leaves_no_empty_file(tmp_path, monkeypatch):
    monkeypatch.setattr(configparser.ConfigParser, "write", fail_write)
    with pytest.raises(ConfigWriteError):
        Settings(tmp_path / "new.ini")
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("bad", [" leading ", "a\rb", "a\n  b", "a\n# comment", "a\n"])
def test_lossy_ini_values_never_replace_a_good_file(tmp_path, bad):
    path = tmp_path / "settings.ini"
    app = Settings(path)
    before = path.read_bytes()
    with pytest.raises(ConfigValueError):
        app.name = bad
    assert path.read_bytes() == before
    assert app.name == "untitled"
    assert list(tmp_path.iterdir()) == [path]
    app.name = "safe\ncontinuation"
    assert Settings(path).name == app.name


def test_encoding_failure_and_legacy_input(tmp_path):
    path = tmp_path / "app.ini"
    original = "[Global]\nname = café\n".encode("cp1252")
    path.write_bytes(original)
    with pytest.raises(ConfigReadError):
        Settings(path)
    binding = SerializerIni(path)
    binding.configure(encoding="cp1252")
    binding.write_default_values_from_model([SerializerBase.FieldDefaultValue(["name"], "")])
    assert binding.get_value(["name"]) == "café"
    with pytest.raises(ConfigWriteError):
        binding.set_value(["name"], "Привет")
    assert path.read_bytes() == original
    assert binding.get_value(["name"]) == "café"


def test_no_change_does_not_reformat(tmp_path):
    path = tmp_path / "app.ini"
    original = b"; Notes\n[Global]\nName: unchanged\n# Comment\nOTHER = custom\n"
    path.write_bytes(original)
    with patch("configmodel._ini_file.replace", side_effect=AssertionError):
        app = Settings(path)
        assert app.name == "unchanged"
    assert path.read_bytes() == original


def test_path_is_fixed_at_binding(tmp_path, monkeypatch):
    a, b = tmp_path / "first", tmp_path / "second"
    a.mkdir()
    b.mkdir()
    monkeypatch.chdir(a)
    app = Settings(Path("app.INI"))
    monkeypatch.chdir(b)
    target = b / "app.INI"
    target.write_bytes(b"[Global]\nname = different\n")
    app.name = "Привет 100%"
    assert Settings(a / "app.INI").name == "Привет 100%"
    assert target.read_bytes() == b"[Global]\nname = different\n"

    @config_file(a / "second.ini")
    class Static(ConfigModel):
        name = "new"

    assert read(a / "second.ini")["Global"]["name"] == Static.name


@pytest.mark.skipif(os.name == "nt", reason="POSIX mode and symlink behavior")
def test_preserve_permissions_and_symlink(tmp_path):
    path = tmp_path / "app.ini"
    Settings(path)
    path.chmod(0o640)
    link = tmp_path / "link.ini"
    link.symlink_to(path)
    Settings(link).name = "updated"
    assert link.is_symlink()
    assert Settings(path).name == "updated"
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink resolution")
def test_parent_traversal_after_directory_symlink(tmp_path):
    directory = tmp_path / "parent" / "child"
    directory.mkdir(parents=True)
    link = tmp_path / "link"
    link.symlink_to(directory, target_is_directory=True)
    Settings(link / ".." / "app.ini").name = "updated"
    assert Settings(directory.parent / "app.ini").name == "updated"
    assert not (tmp_path / "app.ini").exists()


def test_only_owned_fields_are_restored(tmp_path):
    path = tmp_path / "app.ini"
    path.write_text("[Global]\nname = old\n[legacy]\nremoved = yes\n", encoding="utf-8")
    app = Settings(path)
    path.write_text("[Global]\nname = changed\n[new]\nkeep = yes\n", encoding="utf-8")
    app.other = "local"
    ini = read(path)
    assert app.name == ini["Global"]["name"] == "changed"
    assert not ini.has_section("legacy")
    assert ini["new"]["keep"] == "yes"
    assert ini["Global"]["other"] == "local"


def test_default_and_percent(tmp_path):
    path = tmp_path / "app.ini"
    path.write_bytes(b"[DEFAULT]\nname = 100%\n")
    assert Settings(path).name == Settings(path).name == "100%"
    app = Settings(path)
    app.name = "%Y-%m-%d"
    app.other = "ok"
    assert Settings(path).name == "%Y-%m-%d"


def test_interpolation_is_explicit(tmp_path):
    path = tmp_path / "app.ini"
    path.write_bytes(b"[Global]\nname = %(other)s\nother = one\n")
    binding = SerializerIni(path)
    binding.configure(interpolation=True)
    binding.write_default_values_from_model(
        [SerializerBase.FieldDefaultValue([k], "") for k in ("name", "other")]
    )
    assert binding.get_value(["name"]) == "one"
    with pytest.raises(ConfigValueError):
        binding.set_value(["name"], "100%")
    binding.set_value(["other"], "two")
    assert binding.get_value(["name"]) == "two"


def test_canonical_addresses(tmp_path):
    class App(ConfigModel):
        API_KEY = "placeholder"
        class Db(ConfigModel):
            host = "default"

    path = tmp_path / "app.ini"
    path.write_bytes(b"[db]\nhost = real\n[Global]\ndb.host = unrelated\napi_key = old\n")
    app = App(path)
    assert app.API_KEY == "old"
    assert app.Db.host == "real"
    app.API_KEY = "changed"
    app.Db.host = "updated"
    assert read(path)["Global"]["db.host"] == "unrelated"
    assert read(path)["db"]["host"] == "updated"

    class Flat(ConfigModel):
        API_KEY = "placeholder"

    assert Flat(path).API_KEY == "changed"


def test_duplicate_option_is_rejected_before_io(tmp_path):
    class Bad(ConfigModel):
        Key = 1
        key = 2
    with pytest.raises(ConfigSchemaError):
        Bad(tmp_path / "bad.ini")
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("section", ["Global", "DEFAULT", "bad\nname", "[bad]"])
def test_reserved_and_invalid_sections(tmp_path, section):
    class Bad(ConfigModel):
        @nested_field(section)
        class Db(ConfigModel):
            host = "localhost"
    with pytest.raises(ConfigSchemaError):
        Bad(tmp_path / "bad.ini")
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("shared_instance", [True, False])
def test_two_writers_keep_independent_edits(tmp_path, shared_instance):
    path = tmp_path / "app.ini"
    one = Settings(path)
    two = one if shared_instance else Settings(path)
    assert one._serializer._lock is two._serializer._lock
    barrier = Barrier(2, timeout=10)

    def change(app, field):
        for n in range(6):
            barrier.wait()
            setattr(app, field, f"{field}-{n}")

    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(change, one, "name"), pool.submit(change, two, "other")]
        for job in jobs:
            job.result(timeout=20)
    saved = Settings(path)
    assert (saved.name, saved.other) == ("name-5", "other-5")
