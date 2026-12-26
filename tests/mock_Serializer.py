"""A scoped in-memory serializer for model tests."""
from unittest.mock import patch

from configmodel.Logger import Log
from configmodel.SerializerBase import SerializerBase
from configmodel.SerializersFactory import SerializersFactory


def path_to_string(path):
    return ".".join(path)


def mock_return_path_as_value(path):
    return path_to_string(path)


class MockSerializer(SerializerBase):

    def __init__(self, filename):
        super().__init__(filename)
        self.cached_values = {}

    @classmethod
    def registration(cls):
        """Return a patch that restores the original registry on exit."""
        serializers = [*SerializersFactory.SUPPORTED_SERIALIZERS, [cls, [".mock"]]]
        return patch.object(SerializersFactory, "SUPPORTED_SERIALIZERS", serializers)

    def set_value(self, path, value):
        self.cached_values[path_to_string(path)] = value
        Log.debug("MockSerializer updated a field")

    def get_value(self, path):
        return self.cached_values.get(path_to_string(path))

    def write_default_values_from_model(self, default_values):
        for default_value in default_values:
            self.cached_values[path_to_string(default_value.path)] = default_value.value
