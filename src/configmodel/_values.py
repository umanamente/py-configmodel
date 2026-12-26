"""Scalar conversions and validation at the INI boundary."""
import configparser
import math
from typing import Union, get_args, get_origin

from .errors import ConfigSchemaError, ConfigValueError
from .FieldBase import FieldBase

_SCALARS = (str, int, float, bool)
_NULL = "@none"


class FieldCodec:
    """A conversion policy for a single declared value, never a cached value."""

    def __init__(self, key, declaration, typed):
        self.label = f"[{key[0]}] {key[1]}"
        self.field = getattr(declaration, "field", None) or FieldBase(
            key[1], declaration.value
        )
        self.path = declaration.path
        self.typed = typed
        self.default = self.field.default_value if typed else declaration.value
        self.env = self.field.env
        self.secret = self.field.secret
        if self.env is not None and (
            not isinstance(self.env, str) or not self.env or "=" in self.env or "\x00" in self.env
        ):
            raise ConfigSchemaError(f"Invalid environment variable name for {self.label}")
        if self.field.validator is not None and not callable(self.field.validator):
            raise ConfigSchemaError(f"Invalid validator for {self.label}")

        annotation = getattr(declaration, "annotation", None) if typed else None
        args = get_args(annotation)
        optional = (get_origin(annotation) is Union or
                    type(annotation).__name__ == "UnionType") and type(None) in args
        if optional and len(args) == 2:
            annotation = next(t for t in args if t is not type(None))
        if annotation is None:
            annotation = str if self.default is None else type(self.default)
        if annotation not in _SCALARS:
            raise ConfigSchemaError(f"Unsupported type for {self.label}")
        self.kind = annotation
        has_default = getattr(declaration, "has_default", True)
        self.nullable = typed and (optional or (has_default and self.default is None))
        if typed and not has_default and not optional and self.kind is str:
            self.default = ""

    def _error(self, detail):
        return ConfigValueError(f"{self.label}: {detail}")

    def validate(self, value):
        if self.field.required and (value is None or value == ""):
            raise self._error("a value is required")
        if self.typed and not (self.nullable and value is None):
            if self.kind is float and type(value) is int:
                try:
                    value = float(value)
                except OverflowError:
                    raise self._error("expected a finite float") from None
            if type(value) is not self.kind:
                raise self._error(f"expected {self.kind.__name__}")
            if self.kind is float and not math.isfinite(value):
                raise self._error("expected a finite float")
        if value is not None and self.field.validator is not None:
            try:
                valid = bool(self.field.validator(value))
            except Exception:
                raise self._error("validation failed") from None
            if not valid:
                raise self._error("validation failed")
        return value

    def decode(self, text, *, environment=False):
        if not self.typed:
            return self.validate(text)
        if self.nullable and not environment:
            if text == _NULL:
                return self.validate(None)
            if text.startswith("@@"):
                text = text[1:]
        try:
            if self.kind is bool:
                value = configparser.ConfigParser.BOOLEAN_STATES[text.lower()]
            else:
                value = self.kind(text)
        except (KeyError, ValueError, OverflowError):
            raise self._error(f"expected {self.kind.__name__}") from None
        return self.validate(value)

    def encode(self, value):
        if self.nullable:
            if value is None:
                return _NULL
            if isinstance(value, str) and value.startswith("@"):
                return "@" + value
        return str(value)
