"""Declarative INI settings with per-file models and static bindings."""
from importlib.metadata import PackageNotFoundError, version

from .ConfigModel import ConfigModel
from .Decorators import config_file, nested_field
from .errors import (
    ConfigConflictError,
    ConfigError,
    ConfigReadError,
    ConfigSchemaError,
    ConfigValueError,
    ConfigWriteError,
)
from .FieldBase import field
from .operations import batch, close, flush, reload, write_template

try:
    __version__ = version("ConfigModel")
except PackageNotFoundError:
    __version__ = "unknown"

__all__ = [
    "ConfigModel", "config_file", "nested_field", "field",
    "batch", "close", "flush", "reload", "write_template",
    "ConfigError", "ConfigConflictError", "ConfigReadError",
    "ConfigSchemaError", "ConfigValueError", "ConfigWriteError",
]
