"""Filesystem operations shared by all bindings of an INI file."""
import configparser
import os
import stat
import tempfile
import threading
import weakref

from .errors import ConfigReadError, ConfigWriteError

_locks = weakref.WeakValueDictionary()
_registry_lock = threading.Lock()


def path_lock(filename):
    """Share a lock for read/merge/replace without retaining closed bindings."""
    key = os.path.normcase(os.path.realpath(filename))
    with _registry_lock:
        lock = _locks.get(key)
        if lock is None:
            lock = _locks[key] = threading.RLock()
        return lock


def load(filename, encoding, interpolation):
    parser = configparser.ConfigParser(
        interpolation=configparser.BasicInterpolation() if interpolation else None
    )
    try:
        try:
            stream = open(filename, encoding=encoding)
        except FileNotFoundError:
            return parser, False
        with stream:
            parser.read_file(stream)
    except (OSError, UnicodeError, LookupError, configparser.Error) as error:
        raise ConfigReadError(f"Cannot read configuration {filename!r}") from error
    return parser, True


def replace(filename, parser, encoding):
    """Leave the original intact until a complete replacement is ready."""
    tmp = None
    try:
        try:
            mode = stat.S_IMODE(os.stat(filename).st_mode)
        except FileNotFoundError:
            mode = None
        if mode is not None and not os.access(filename, os.W_OK):
            raise PermissionError(filename)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding=encoding, dir=os.path.dirname(filename),
            prefix=".configmodel-", suffix=".tmp", delete=False,
        ) as stream:
            tmp = stream.name
            parser.write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, filename)
        tmp = None
    except (OSError, UnicodeError, LookupError, configparser.Error) as error:
        raise ConfigWriteError(f"Cannot save configuration {filename!r}") from error
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
