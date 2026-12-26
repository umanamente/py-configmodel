"""Public operations live outside the model so field names stay available."""
import os
from contextlib import contextmanager
from typing import Iterator, Type, TypeVar, Union

from .ConfigModel import ConfigModel
from .errors import ConfigSchemaError, ConfigWriteError
from .SerializerIni import SerializerIni
from .SerializersFactory import SerializersFactory

_Model = Union[ConfigModel, Type[ConfigModel]]
_T = TypeVar("_T", bound=_Model)


def _binding(config: _Model) -> SerializerIni:
    instance = config._get_instance() if isinstance(config, type) else config
    if not isinstance(instance, ConfigModel) or not isinstance(instance._serializer, SerializerIni):
        raise ConfigSchemaError("Operation requires an INI-bound model")
    return instance._serializer


@contextmanager
def batch(config: _T) -> Iterator[_T]:
    """Commit a group of changes together, rolling back if the block raises."""
    with _binding(config).batch():
        yield config


def reload(config: _Model) -> None:
    """Refresh the entire model and its environment overrides without writing."""
    _binding(config).reload()


def flush(config: _Model) -> None:
    """Finish any pending writes and report errors."""
    _binding(config).flush()


def close(config: _Model) -> None:
    """Flush changes and reject further writes through this binding."""
    _binding(config).close()


def write_template(model: Type[ConfigModel], filename: Union[str, os.PathLike], *,
                   encoding: str = "utf-8") -> None:
    """Create a new example INI from the schema. Never overwrite an existing path."""
    if not isinstance(model, type) or not issubclass(model, ConfigModel):
        raise ConfigSchemaError("write_template requires a model class")
    if os.path.lexists(filename):
        raise ConfigWriteError(f"Template path already exists: {filename!r}")
    serializer = SerializersFactory.get_serializer_by_filename(filename)
    if not isinstance(serializer, SerializerIni):
        raise ConfigSchemaError("Templates require an INI destination")
    serializer.configure(encoding=encoding)
    instance = model._get_instance()
    if instance is None:
        instance = model()
    serializer.write_template(
        field.as_default() for field in instance._get_all_fields_recursive()
    )
