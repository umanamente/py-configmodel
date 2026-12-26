"""Model instances and @config_file share declarations, never mutable sections."""
import configparser
from enum import Enum

import pytest

from configmodel import ConfigModel, config_file, nested_field
from configmodel.errors import ConfigReadError, ConfigSchemaError
from configmodel.FieldBase import FieldBase


def read(path):
    ini = configparser.ConfigParser(interpolation=None)
    with path.open(encoding="utf-8") as stream:
        ini.read_file(stream)
    return ini


@pytest.mark.parametrize("rename", [False, True])
def test_nested_models_are_per_root(tmp_path, rename):
    class App(ConfigModel):
        class Database(ConfigModel):
            host = "default"

    if rename:
        nested_field("db")(App.Database)
    section = "db" if rename else "database"
    a, b = tmp_path / "a.ini", tmp_path / "b.ini"
    first = App(str(a))
    first.Database.host = "first"
    second = App(str(b))
    assert first.Database is not second.Database
    assert App.Database._get_instance() is None
    assert (first.Database.host, second.Database.host) == ("first", "default")
    second.Database.host = "second"
    first.Database.host = "changed"
    assert read(a)[section]["host"] == "changed"
    assert read(b)[section]["host"] == "second"


def test_two_branches_reuse_nested_class(tmp_path):
    class App(ConfigModel):
        class Api(ConfigModel):
            class Auth(ConfigModel):
                token = "default"

        photos = Api()
        maps = Api()

    path = tmp_path / "app.ini"
    config_file(str(path))(App)
    App.photos.Auth.token = "first"
    App.maps.Auth.token = "second"
    assert App.photos.Auth is not App.maps.Auth
    assert App.photos.Auth.token == "first"
    assert App.maps.Auth.token == "second"
    assert App.Api.Auth.token == "default"
    ini = read(path)
    assert set(ini.sections()) == {"photos", "maps"}
    assert ini["photos"]["auth.token"] == "first"
    assert ini["maps"]["auth.token"] == "second"


def test_detached_sections_are_isolated():
    class App(ConfigModel):
        class Db(ConfigModel):
            host = "base"

        db = Db()

        class Account:
            user = "guest"

    a, b = App(), App()
    a.db.host = "local"
    a.Account.user = "changed"
    assert b.db.host == App.db.host == "base"
    assert b.Account.user == App.Account.user == "guest"


def test_nested_enum_is_not_an_ini_section(tmp_path):
    class App(ConfigModel):
        class Choices(Enum):
            dark = 1

        theme = "light"

    app = App(tmp_path / "settings.ini")
    assert app.Choices.dark.value == 1
    assert set(app._fields) == {"theme"}


def test_static_binding_does_not_capture_other_roots(tmp_path):
    class Account(ConfigModel):
        label = "default"

    @config_file(str(tmp_path / "one.ini"))
    class One(ConfigModel):
        profile = Account

    @config_file(str(tmp_path / "two.ini"))
    class Two(ConfigModel):
        profile = Account

    One.profile.label = "changed"
    assert Two.profile.label == Account.label == "default"
    assert read(tmp_path / "one.ini")["account"]["label"] == "changed"


def test_failed_load_leaves_declarations_reusable(tmp_path):
    path = tmp_path / "app.ini"
    path.write_text("no section header", encoding="utf-8")

    class App(ConfigModel):
        @nested_field("db")
        class Database(ConfigModel):
            host = "default"

    with pytest.raises((ConfigReadError, configparser.Error)):
        config_file(str(path))(App)
    assert App._get_instance() is None
    assert App.Database._get_instance() is None
    path.write_text("[db]\nhost = repaired\n", encoding="utf-8")
    config_file(str(path))(App)
    assert App.Database.host == "repaired"


def test_plain_sections_are_data_only_and_can_inherit(tmp_path):
    class Base:
        port: str

    class App(ConfigModel):
        class Test(Base):
            var: str

            def __new__(cls):
                raise AssertionError("a schema is not a constructor")

            def __init__(self):
                raise AssertionError("a schema is not a constructor")

            @nested_field("settings")
            class Extra:
                name = "default"

    path = tmp_path / "app.ini"
    path.write_text("[test]\nport = 80\n", encoding="utf-8")
    config_file(str(path))(App)
    assert App.Test.port == "80"
    assert App.Test.var == ""
    App.Test.var = "example"
    App.Test.Extra.name = "custom"
    assert dict(read(path)["test"]) == {
        "port": "80",
        "var": "example",
        "settings.name": "custom",
    }


def test_strict_is_opt_in_and_propagates_to_sections(tmp_path):
    class App(ConfigModel):
        name = "value"

        class Profile:
            color = "blue"

    original = App(str(tmp_path / "original.ini"))
    original.temporary = "ok"
    original.Profile.extra = "ok"
    assert original.Profile.extra == original.temporary
    config_file(str(tmp_path / "strict.ini"), strict=True)(App)
    with pytest.raises(AttributeError, match="nmae"):
        App.nmae = "typo"
    with pytest.raises(AttributeError, match="colour"):
        App.Profile.colour = "typo"
    with pytest.raises(AttributeError, match="read-only"):
        App.Profile = None
    App.Profile.color = "red"
    assert App.Profile.color == "red"
    App._local = 42
    assert App._local == 42


def test_recursive_declarations_raise_before_file_access(tmp_path):
    class App(ConfigModel):
        class Db:
            host = "default"

    App.Db.loop = App
    path = tmp_path / "configuration.ini"
    with pytest.raises(ConfigSchemaError, match="Recursive"):
        App(str(path))
    assert not path.exists()


def test_duplicate_sections_and_field_names_raise_before_writing(tmp_path):
    class DuplicateSections(ConfigModel):
        class Db:
            user = "unknown"

        @nested_field("db")
        class Server(ConfigModel):
            host = "default"

    class DuplicateFields(ConfigModel):
        value = "initial"
        other = FieldBase("value", "secondary")

    path = tmp_path / "unchanged.ini"
    before = b"# keep\n[main]\nname = value\n"
    path.write_bytes(before)
    for model in (DuplicateSections, DuplicateFields):
        with pytest.raises(ConfigSchemaError, match="Duplicate"):
            model(str(path))
        assert path.read_bytes() == before


def test_bound_sections_cannot_be_reused_as_templates(tmp_path):
    @config_file(str(tmp_path / "existing.ini"))
    class Bound(ConfigModel):
        class Profile(ConfigModel):
            name = "default"

    for source in (Bound, Bound.Profile):
        class App(ConfigModel):
            section = source

        with pytest.raises(ConfigSchemaError, match="embed"):
            App(str(tmp_path / "new.ini"))
        assert not (tmp_path / "new.ini").exists()
