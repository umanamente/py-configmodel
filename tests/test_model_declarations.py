"""Declarations must survive inheritance and postponed annotations."""
from __future__ import annotations

from typing import ClassVar, Optional
from unittest.mock import Mock

from configmodel import ConfigModel, config_file
from configmodel.FieldBase import FieldBase
from configmodel.SerializersFactory import SerializersFactory


def test_mro_recovers_annotation_only_fields(tmp_path):
    class Base(ConfigModel):
        port: int
        host = "base"
        scheme = "http"

    class Left(Base):
        host = "left"

    class Right(Base):
        host = "right"

    class App(Left, Right):
        debug: bool = False
        scheme = "https"

    path = tmp_path / "app.ini"
    path.write_text("[Global]\nport = 22\n", encoding="utf-8")
    config = App(str(path))
    assert str(config.port) == "22"
    assert config.host == "left"
    assert config.scheme == "https"
    config.port = 2222
    assert str(App(str(path)).port) == "2222"


def test_descriptor_access_and_class_metadata_are_excluded(tmp_path):
    class Explosive:
        def __get__(self, instance, owner):
            raise AssertionError("field discovery called a descriptor")

    class Base(ConfigModel):
        constant = "base"
        masked = "base"

    class App(Base):
        _internal: str = "private"
        constant: ClassVar[str] = "metadata"
        annotated_only: ClassVar[int]
        masked = Explosive()
        key = "saved"

        @property
        def computed(self):
            return self.key.upper()

        @staticmethod
        def helper():
            return 10

        @classmethod
        def kind(cls):
            return cls.__name__

        def method(self):
            return self.computed

    path = tmp_path / "app.ini"
    app = App(str(path))
    assert app.method() == "SAVED"
    assert app.kind() == "App"
    assert app.helper() == 10
    assert app._internal == "private"
    assert app.constant == "metadata"
    assert set(app._fields) == {"key"}
    data = path.read_text(encoding="utf-8")
    assert "saved" in data
    assert "private" not in data
    assert "metadata" not in data


def test_serializer_receives_annotated_fields_and_options(monkeypatch, tmp_path):
    serializer = Mock()
    monkeypatch.setattr(SerializersFactory, "get_serializer_by_filename", lambda _: serializer)

    @config_file(str(tmp_path / "app.ini"), strict=True, typed=True)
    class App(ConfigModel):
        count: int
        optional: Optional[float] = None
        flag: "bool | None" = False
        renamed: str = FieldBase("actual_name", "default")
        ignored: ClassVar[str] = "not saved"

    serializer.configure.assert_called_once_with(typed=True)
    assert [call[0] for call in serializer.method_calls] == [
        "configure", "write_default_values_from_model"
    ]
    defaults = serializer.write_default_values_from_model.call_args[0][0]
    values = {item.path[0]: item for item in defaults}
    assert set(values) == {"count", "optional", "flag", "actual_name"}
    assert values["count"].annotation is int
    assert not values["count"].has_default
    assert values["count"].value == ""
    assert values["optional"].annotation == Optional[float]
    assert values["optional"].has_default
    assert values["optional"].value == ""
    assert values["optional"].field.default_value is None
    assert values["flag"].annotation == Optional[bool]
    assert values["flag"].value is False
    assert values["actual_name"].annotation is str
    assert values["actual_name"].field.name == "actual_name"
    assert values["actual_name"].value == "default"
