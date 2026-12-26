"""Bind declarative configuration classes to independent trees of fields."""
import copy
import inspect
import os
import sys
from enum import Enum
from typing import Any, ClassVar, Dict, NamedTuple, Optional, Tuple, Union, get_origin

from configmodel.errors import ConfigSchemaError
from configmodel.FieldBase import FieldBase
from configmodel.SerializerBase import SerializerBase
from configmodel.SerializersFactory import SerializersFactory
from configmodel.Utils import pascal_case_to_snake_case

if sys.version_info >= (3, 14):
    import annotationlib


_MISSING = object()


def _annotation(value):
    """Recognize supported postponed annotations without evaluating expressions."""
    if not isinstance(value, str):
        return value
    text = "".join(value.split()).replace("typing.", "").replace("'", "").replace('"', "")
    if text == "ClassVar" or text.startswith("ClassVar["):
        return ClassVar
    for scalar in (bool, int, float, str):
        name = scalar.__name__
        if text == name:
            return scalar
        if text in (
            f"Optional[{name}]", f"Union[{name},None]", f"Union[None,{name}]",
            f"{name}|None", f"None|{name}",
        ):
            return Optional[scalar]
    return value


class _Declaration(NamedTuple):
    owner: type
    value: object
    annotation: object

    def section_name(self, name):
        section = self.value
        if not isinstance(section, type):
            raise ConfigSchemaError(f"Invalid section {name!r}")
        alias = vars(section).get("_nested_field_name")
        if alias is not None:
            return alias
        # Don't traverse arbitrary imported Python types as implicit sections.
        if not issubclass(section, ConfigModel):
            if section.__qualname__ != f"{self.owner.__qualname__}.{name}":
                raise ConfigSchemaError(f"Unsupported section {self.owner.__name__}.{name}")
        return pascal_case_to_snake_case(section.__name__)


def _declarations(model):
    """Merge declarations in MRO order without invoking user descriptors."""
    members: Dict[str, _Declaration] = {}
    for base in reversed(model.__mro__):
        if base in (object, ConfigModel):
            continue
        namespace = vars(base)
        if sys.version_info >= (3, 14):
            annotations = annotationlib.get_annotations(base, format=annotationlib.Format.STRING)
        else:
            annotations = namespace.get("__annotations__", {})
        for name in dict.fromkeys((*annotations, *namespace)):
            if name.startswith("_"):
                continue
            previous = members.get(name, _Declaration(base, _MISSING, None))
            value = namespace.get(name, previous.value)
            annotation = _annotation(annotations.get(name, previous.annotation))
            owner = base if name in namespace else previous.owner
            members[name] = _Declaration(owner, value, annotation)

    for name, member in members.items():
        if isinstance(member.value, type) and issubclass(member.value, Enum):
            continue
        if member.annotation is ClassVar or get_origin(member.annotation) is ClassVar:
            continue
        if not isinstance(member.value, type) and (
            inspect.isroutine(member.value)
            or inspect.isdatadescriptor(member.value)
            or hasattr(type(member.value), "__get__")
        ):
            continue
        yield name, member


class FieldInstance:
    """One field at one location. A model declaration never owns a bound field."""

    def __init__(self, parent=None, name=None, serializer=None):
        self.parent_field = parent
        self.serializer = serializer
        self.name = name
        self.definition: Any = None
        self.annotation = None
        self.has_default = False
        self._implicit_empty = False

    def set_definition(self, member):
        value = member.value
        self.annotation = member.annotation
        self.has_default = value is not _MISSING
        if isinstance(value, FieldBase):
            self.definition = copy.copy(value)
            self.has_default = value.has_default
            self._implicit_empty = not value.has_default
            if value.name is not None:
                self.name = value.name
        elif value is _MISSING or value is None:
            self.definition = FieldBase(self.name, None)
            self._implicit_empty = True
        elif isinstance(value, (str, int, float, bool)):
            self.definition = FieldBase(self.name, value)
        else:
            raise ConfigSchemaError(
                f"Unsupported type {type(value).__name__} for {member.owner.__name__}.{self.name}"
            )

    def get_path(self):
        if self.parent_field is None:
            return []
        return self.parent_field.get_path() + [self.name]

    def get_value(self):
        if self.serializer is None:
            return self.definition.default_value
        return self.serializer.get_value(self.get_path())

    def set_value(self, value):
        if self.serializer is None:
            self.definition.default_value = value
            self.has_default = True
            self._implicit_empty = False
        else:
            self.serializer.set_value(self.get_path(), value)

    def as_default(self):
        # Preserve the old serializer contract without erasing the difference
        # between an annotation alone, an explicit None and a literal "".
        value = "" if self._implicit_empty else self.definition.default_value
        return SerializerBase.FieldDefaultValue(
            self.get_path(), value, self.annotation, self.definition, self.has_default
        )


class MetaConfigModel(type):
    """Only an explicit @config_file binds a class to an instance."""

    def __getattribute__(cls, name):
        if not name.startswith("_"):
            instance = cls._get_instance()
            if instance is not None and name in instance._fields:
                return getattr(instance, name)
        return super().__getattribute__(name)

    def __setattr__(cls, name, value):
        if not name.startswith("_"):
            instance = cls._get_instance()
            if instance is not None and (name in instance._fields or instance._strict):
                setattr(instance, name, value)
                return
        super().__setattr__(name, value)


class ConfigModel(metaclass=MetaConfigModel):
    """A configuration rooted in a file, or a detached in-memory model."""

    def __init__(self, filename: Optional[Union[str, os.PathLike]] = None, *,
                 strict: bool = False, **options: Any) -> None:
        cls = type(self)
        if self._get_instance() is not None or "_nested_field_name" in vars(cls):
            raise ConfigSchemaError(f"Cannot instantiate decorated model {cls.__name__}")
        if filename is None and options:
            raise TypeError("Serializer options require a filename")

        serializer = None
        if filename is not None:
            serializer = SerializersFactory.get_serializer_by_filename(filename)
            if options:
                serializer.configure(**options)

        root = FieldInstance(serializer=serializer)
        self._bind(cls, root, strict, ())
        if serializer is not None:
            defaults = [field.as_default() for field in self._get_all_fields_recursive()]
            serializer.write_default_values_from_model(defaults)

    def __getattribute__(self, name):
        if not name.startswith("_"):
            field = self._fields.get(name)
            if field is not None:
                if isinstance(field.definition, ConfigModel):
                    return field.definition
                return field.get_value()
        return super().__getattribute__(name)

    def __setattr__(self, name, value):
        if not name.startswith("_"):
            field = self._fields.get(name)
            if field is not None:
                if isinstance(field.definition, ConfigModel):
                    raise AttributeError(f"Nested section {name!r} is read-only")
                field.set_value(value)
                return
            if self._strict:
                raise AttributeError(f"Unknown configuration field {name!r}")
        super().__setattr__(name, value)

    @classmethod
    def _get_instance(cls):
        return vars(cls).get("_instance")

    @classmethod
    def _register_as_static_config(cls, filename, **options):
        # Publish only once both schema construction and loading have succeeded.
        cls._instance = cls(filename, **options)

    def _get_all_fields_recursive(self):
        fields = []
        for field in self._fields.values():
            if isinstance(field.definition, ConfigModel):
                fields.extend(field.definition._get_all_fields_recursive())
            else:
                fields.append(field)
        return fields

    def _bind(self, model, parent, strict, ancestors):
        if model in ancestors:
            path = ".".join(parent.get_path())
            raise ConfigSchemaError(f"Recursive section {path!r} refers to {model.__name__}")
        self._fields = {}
        self._serializer = parent.serializer
        self._field_instance = parent
        self._strict = strict

        members = dict(_declarations(model))
        # Explicit instances replace the implicit section for that exact class.
        templates = {
            type(item.value) for item in members.values() if isinstance(item.value, ConfigModel)
        }
        names: Dict[Tuple[str, bool], str] = {}
        for name, member in members.items():
            value = member.value
            field = FieldInstance(parent, name, parent.serializer)
            if isinstance(value, type):
                if value in templates:
                    if "_nested_field_name" in vars(value):
                        raise ConfigSchemaError(f"{name} has both @nested_field and instances")
                    continue
                section = value
                field.name = member.section_name(name)
            elif isinstance(value, ConfigModel):
                if value._serializer is not None:
                    raise ConfigSchemaError(f"Cannot embed an already bound section {name}")
                section = type(value)
            else:
                section = None
                field.set_definition(member)

            if not isinstance(field.name, str) or not field.name.strip():
                raise ConfigSchemaError(f"Invalid field name for {model.__name__}.{name}")
            key = (field.name, section is not None)
            if key in names:
                raise ConfigSchemaError(
                    f"Duplicate name {field.name!r} for {model.__name__}.{names[key]} and {name}"
                )
            names[key] = name
            if section is not None:
                target = section if issubclass(section, ConfigModel) else ConfigModel
                if target._get_instance() is not None:
                    raise ConfigSchemaError(f"Cannot embed @config_file model {section.__name__}")
                # Plain sections are schema only. Never invoke a user's constructor.
                nested = object.__new__(target)
                nested._bind(section, field, strict, ancestors + (model,))
                field.definition = nested
            self._fields[name] = field
