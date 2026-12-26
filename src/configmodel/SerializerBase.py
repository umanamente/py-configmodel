from dataclasses import dataclass
from typing import Any, List, Optional

from .FieldBase import FieldBase


class SerializerBase:

    @dataclass
    class FieldDefaultValue:
        path: List[str]
        value: Any
        annotation: Any = None
        field: Optional[FieldBase] = None
        has_default: bool = True

    def __init__(self, filename):
        self.filename = filename

    def set_value(self, path, value):
        raise NotImplementedError

    def get_value(self, path):
        raise NotImplementedError

    def write_default_values_from_model(self, default_values: List[FieldDefaultValue]):
        """
        Initialize default values
        """
        raise NotImplementedError
