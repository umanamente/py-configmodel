"""Optional metadata for a setting declared on a model."""
from typing import Any, Callable, Optional

_MISSING = object()


class FieldBase:
    """Declare an INI alias, fallback, validator or environment override."""

    def __init__(self, name: Optional[str], default_value: Any = _MISSING, *,
                 required: bool = False, env: Optional[str] = None,
                 secret: bool = False, validator: Optional[Callable[[Any], bool]] = None):
        self.name = name
        self.has_default = default_value is not _MISSING
        self.default_value = default_value if self.has_default else None
        self.required = required
        self.env = env
        self.secret = secret
        self.validator = validator


def field(default: Any = _MISSING, *, name: Optional[str] = None,
          required: bool = False, env: Optional[str] = None,
          secret: bool = False, validator: Optional[Callable[[Any], bool]] = None) -> Any:
    """Declare a field with optional INI alias, override or validation.

    Annotate the attribute to give editors its runtime type. Environment
    overrides take precedence over INI values and are never copied into them.
    A secret is read-only and its default is omitted from generated files.
    """
    return FieldBase(name, default, required=required, env=env, secret=secret,
                     validator=validator)
