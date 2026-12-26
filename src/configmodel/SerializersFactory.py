import os

from .errors import ConfigSchemaError
from .SerializerIni import SerializerIni


class SerializersFactory:
    SUPPORTED_SERIALIZERS = [[SerializerIni, [".ini"]]]

    @classmethod
    def get_all_supported_extensions(cls):
        return [ext for _, extensions in cls.SUPPORTED_SERIALIZERS for ext in extensions]

    @classmethod
    def get_serializer_by_filename(cls, filename):
        filename = os.path.abspath(os.fsdecode(filename))
        for serializer, extensions in cls.SUPPORTED_SERIALIZERS:
            if filename.lower().endswith(tuple(extensions)):
                return serializer(filename)
        supported = ", ".join(cls.get_all_supported_extensions())
        raise ConfigSchemaError(
            f"Unknown file extension for {filename!r}. Supported extensions: {supported}"
        )
