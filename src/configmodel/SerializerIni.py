import configparser
import os

from . import _ini_file
from .errors import ConfigReadError, ConfigSchemaError, ConfigValueError, ConfigWriteError
from .MixinCachedValues import MixinCachedValues
from .MixinDelayedWrite import MixinDelayedWrite
from .SerializerBase import SerializerBase


class SerializerIni(SerializerBase, MixinCachedValues, MixinDelayedWrite):
    DEFAULT_SECTION = "Global"

    def __init__(self, filename):
        # Follow a symlink once, so replacement updates the file, not the link.
        SerializerBase.__init__(self, os.path.realpath(os.fsdecode(filename)))
        MixinCachedValues.__init__(self)
        self._lock = _ini_file.path_lock(self.filename)
        MixinDelayedWrite.__init__(self, delayed_write_enabled=False, write_lock=self._lock)
        self._fields = {}
        self.configure()

    def configure(self, *, encoding="utf-8", interpolation=False, read_only=False):
        self.encoding = encoding
        self.interpolation = interpolation
        self.read_only = read_only

    @classmethod
    def _cache_key(cls, path):
        if not path:
            raise ValueError("Parameter path is empty")
        if len(path) == 1:
            return cls.DEFAULT_SECTION, path[0].lower()
        return path[0], ".".join(path[1:]).lower()

    @classmethod
    def _schema(cls, fields):
        by_key = {}
        for field in fields:
            path = field.path
            for name in path:
                if (not isinstance(name, str) or not name.strip() or name != name.strip()
                        or any(c in name for c in "\r\n[]=:") or name.startswith(("#", ";"))):
                    raise ConfigSchemaError(f"Invalid INI name in {path!r}")
            if len(path) > 1 and path[0] in (cls.DEFAULT_SECTION, configparser.DEFAULTSECT):
                raise ConfigSchemaError(f"Reserved INI section {path[0]!r}")
            key = cls._cache_key(path)
            if key in by_key:
                raise ConfigSchemaError(
                    f"Duplicate INI address for {by_key[key].path!r} and {path!r}"
                )
            by_key[key] = field
        return by_key

    def write_default_values_from_model(self, default_values):
        with self._lock:
            self._fields = self._schema(default_values)
            self._sync({})

    def _sync(self, updates):
        """Apply only local edits to the latest file, then publish a clean snapshot."""
        ini, exists = _ini_file.load(self.filename, self.encoding, self.interpolation)
        changed = not exists
        supplied = {}
        for key, field in self._fields.items():
            section, option = key
            if not ini.has_section(section):
                ini.add_section(section)
                changed = True
            if key in updates or not ini.has_option(section, option):
                value = updates.get(key, field.value)
                try:
                    ini.set(section, option, str(value))
                except (ValueError, configparser.Error) as error:
                    raise ConfigValueError(f"Invalid value for [{section}] {option}") from error
                supplied[key] = value
                changed = True

        # Build the cache from the model, never from every key in the input file.
        # Resolve DEFAULT and interpolations only after all sections are present.
        snapshot = {}
        for key, field in self._fields.items():
            section, option = key
            try:
                value = ini.get(section, option)
            except configparser.Error as error:
                raise ConfigReadError(
                    f"Cannot resolve [{section}] {option} in {self.filename!r}"
                ) from error
            if key in supplied and str(supplied[key]) == value:
                value = supplied[key]
            elif self._cached_values and key in self._cached_values:
                old = self._cached_values[key].value
                if str(old) == value:
                    value = old
            snapshot[key] = self.CachedValue(field.path, value)

        if changed and not self.read_only:
            _ini_file.replace(self.filename, ini, self.encoding)
        self.assign_cached_values(snapshot)

    def _commit_delayed_write(self):
        with self._lock:
            updates = {k: v.value for k, v in self._cached_values.items() if v.is_dirty}
            if updates:
                self._sync(updates)

    def set_value(self, path, value):
        key = self._cache_key(path)
        with self._lock:
            self._check_write_open()
            if self.read_only:
                raise ConfigWriteError(f"Read-only configuration {self.filename!r}")
            if key not in self._fields:
                raise ConfigSchemaError(f"Unknown field {path!r}")
            if self._delayed_write_enabled and self._delay_seconds > 0:
                self._restart_delayed_timer()
                self.set_cached_value(path, value)
            else:
                self._sync({key: value})

    def get_value(self, path):
        self._cache_key(path)
        with self._lock:
            return self.get_cached_value(path)
