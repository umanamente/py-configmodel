import configparser
import os
from contextlib import contextmanager
from typing import Dict, Tuple

from . import _ini_file
from ._values import FieldCodec
from .errors import (
    ConfigConflictError, ConfigReadError, ConfigSchemaError, ConfigValueError, ConfigWriteError,
)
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
        self._batch = None
        self.configure()

    def configure(self, *, encoding="utf-8", interpolation=False, read_only=False, typed=True):
        self.encoding = encoding
        self.interpolation = interpolation
        self.read_only = read_only
        self.typed = typed

    @classmethod
    def _cache_key(cls, path):
        if not path:
            raise ValueError("Parameter path is empty")
        if len(path) == 1:
            return cls.DEFAULT_SECTION, path[0].lower()
        return path[0], ".".join(path[1:]).lower()

    @classmethod
    def _schema(cls, fields):
        by_key: Dict[Tuple[str, str], SerializerBase.FieldDefaultValue] = {}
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
            self._fields = {
                key: FieldCodec(key, field, self.typed)
                for key, field in self._schema(default_values).items()
            }
            self._sync({})

    def _value(self, ini, key, field, supplied):
        section, option = key
        if field.env is not None and field.env in os.environ:
            return field.decode(os.environ[field.env], environment=True)
        if not ini.has_option(section, option):
            return field.validate(field.default)
        try:
            raw = ini.get(section, option)
        except configparser.Error:
            raise ConfigReadError(
                f"Cannot resolve {field.label} in {self.filename!r}"
            ) from None
        if not self.typed:
            if key in supplied and str(supplied[key]) == raw:
                return field.validate(supplied[key])
            if self._cached_values and key in self._cached_values:
                old = self._cached_values[key].value
                if str(old) == raw:
                    return field.validate(old)
        return field.decode(raw)

    def _sync(self, updates, *, save=True):
        """Apply only local edits to the latest file, then publish a clean snapshot."""
        ini, exists = _ini_file.load(self.filename, self.encoding, self.interpolation)
        changed = not exists
        supplied = {}
        for key, field in self._fields.items():
            section, option = key
            overridden = field.env is not None and field.env in os.environ
            if overridden and key in updates:
                raise ConfigConflictError(f"Environment overrides {field.label}")
            if overridden:
                continue
            if not ini.has_section(section):
                ini.add_section(section)
            if field.secret or (key not in updates and ini.has_option(section, option)):
                continue
            value = updates[key] if key in updates else field.validate(field.default)
            if key not in updates and value is None:
                continue
            encoded = field.encode(value)
            if ini.get(section, option, raw=True, fallback=None) != encoded:
                try:
                    ini.set(section, option, encoded)
                except (ValueError, configparser.Error):
                    raise ConfigValueError(f"Invalid value for {field.label}") from None
                changed = True
            supplied[key] = value

        # Build the cache from the model, never from every key in the input file.
        # Resolve DEFAULT and interpolations only after all sections are present.
        snapshot = {}
        for key, field in self._fields.items():
            value = self._value(ini, key, field, supplied)
            snapshot[key] = self.CachedValue(field.path, value)

        if changed and save and not self.read_only:
            _ini_file.replace(self.filename, ini, self.encoding)
        self.assign_cached_values(snapshot)

    @contextmanager
    def batch(self):
        """Stage edits, publishing one snapshot when the outer block succeeds."""
        with self._lock:
            self._check_write_open()
            if self.read_only:
                raise ConfigWriteError(f"Read-only configuration {self.filename!r}")
            outer = self._batch
            if outer is None:
                self.flush()
            self._batch = {}
            if outer is not None:
                self._batch.update(outer)
            try:
                yield
                if outer is not None:
                    outer.update(self._batch)
                elif self._batch:
                    self._sync(self._batch)
            finally:
                self._batch = outer

    def reload(self):
        with self._lock:
            self._check_write_open()
            if self._batch is not None or self._pending_write:
                raise ConfigConflictError("Cannot reload with pending edits")
            self._sync({}, save=False)

    def flush(self):
        with self._lock:
            if self._batch is not None:
                raise ConfigConflictError("Finish the batch before flushing or closing")
            super().flush()

    def _commit_delayed_write(self):
        with self._lock:
            cache = self._cached_values or {}
            updates = {k: v.value for k, v in cache.items() if v.is_dirty}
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
            field = self._fields[key]
            if field.secret:
                raise ConfigWriteError(f"Cannot persist sensitive field {field.label}")
            if field.env is not None and field.env in os.environ:
                raise ConfigConflictError(f"Environment overrides {field.label}")
            value = field.validate(value)
            if self._batch is not None:
                self._batch[key] = value
            elif self._delayed_write_enabled and self._delay_seconds > 0:
                self._restart_delayed_timer()
                self.set_cached_value(path, value)
            else:
                self._sync({key: value})

    def get_value(self, path):
        key = self._cache_key(path)
        with self._lock:
            if self._batch is not None and key in self._batch:
                return self._batch[key]
            return self.get_cached_value(path)

    def write_template(self, declarations):
        """Generate a new file using only non-sensitive schema defaults."""
        ini = configparser.ConfigParser(interpolation=None)
        for key, declaration in self._schema(declarations).items():
            field = FieldCodec(key, declaration, self.typed)
            if field.secret:
                continue
            section, option = key
            if not ini.has_section(section):
                ini.add_section(section)
            text = "" if field.default is None and (
                field.field.required or not field.nullable
            ) else field.encode(field.default)
            ini.set(section, option, text)
        with self._lock:
            _ini_file.replace(self.filename, ini, self.encoding, create_only=True)
