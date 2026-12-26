"""Class decorators for binding a root model or naming a nested section."""
import inspect
import os
from typing import Any, Callable, Type, TypeVar, Union

from configmodel.errors import ConfigSchemaError
from configmodel.ConfigModel import ConfigModel

_Class = TypeVar("_Class", bound=type)
_Root = TypeVar("_Root", bound=ConfigModel)


def config_file(filename: Union[str, os.PathLike], **options: Any) -> Callable[[Type[_Root]], Type[_Root]]:
    """Bind a model to a file, resolving a relative name beside its module."""
    def decorator(cls):
        if not isinstance(cls, type) or not issubclass(cls, ConfigModel):
            raise ConfigSchemaError("@config_file requires a ConfigModel subclass")
        path = os.fsdecode(filename)
        if not os.path.isabs(path):
            path = os.path.join(os.path.dirname(inspect.getfile(cls)), path)
        cls._register_as_static_config(filename=os.path.realpath(path), **options)
        return cls

    return decorator


def nested_field(field_name: str) -> Callable[[_Class], _Class]:
    """Name a section without creating an instance or binding it to a root."""
    if not isinstance(field_name, str) or not field_name.strip():
        raise ConfigSchemaError("A section name must be a nonempty string")

    def decorator(cls):
        if not isinstance(cls, type):
            raise ConfigSchemaError("@nested_field requires a class")
        if "_nested_field_name" in vars(cls) or "_instance" in vars(cls):
            raise ConfigSchemaError(f"Conflicting decorators on {cls.__name__}")
        setattr(cls, "_nested_field_name", field_name)
        return cls

    return decorator
