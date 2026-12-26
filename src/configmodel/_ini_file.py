"""Filesystem operations shared by all bindings of an INI file."""
import configparser
import os
import stat
import tempfile
import threading
import weakref

from .errors import ConfigReadError, ConfigValueError, ConfigWriteError

if os.name == "nt":
    from . import _permissions

_locks: "weakref.WeakValueDictionary[str, threading.RLock]" = weakref.WeakValueDictionary()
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
    except (UnicodeError, configparser.Error):
        # Parser errors can include the complete offending line, including secrets.
        raise ConfigReadError(f"Invalid INI or encoding in {filename!r}") from None
    except (OSError, LookupError) as error:
        raise ConfigReadError(f"Cannot read configuration {filename!r}") from error
    return parser, True


def replace(filename, parser, encoding, *, create_only=False):
    """Leave the original intact until a complete replacement is ready."""
    tmp = None
    try:
        try:
            original = os.stat(filename)
        except FileNotFoundError:
            original = None
        if create_only and original is not None:
            raise FileExistsError(filename)
        if original is not None and not os.access(filename, os.W_OK):
            raise PermissionError(filename)
        copy_acl = os.name == "nt" and original is not None
        if copy_acl:
            replacement = _permissions.exclusive_temp(filename, encoding)
        else:
            replacement = tempfile.NamedTemporaryFile(
                mode="w", encoding=encoding, dir=os.path.dirname(filename),
                prefix=".configmodel-", suffix=".tmp", delete=False,
            )
        with replacement as stream:
            tmp = stream.name
            if copy_acl:
                _permissions.copy_dacl(filename, tmp)
            parser.write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        # The INI dialect strips some whitespace and comment continuations.
        # Compare raw data before replacing a good file with a lossy one.
        try:
            candidate, exists = load(tmp, encoding, interpolation=False)
        except ConfigReadError:
            raise ConfigValueError("Output cannot be read back as INI") from None
        if (not exists or parser.defaults() != candidate.defaults()
                or parser.sections() != candidate.sections()):
            raise ConfigValueError("Output changes the INI structure")
        for section in parser.sections():
            before = dict(parser.items(section, raw=True))
            after = dict(candidate.items(section, raw=True))
            if before != after:
                key = next(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
                raise ConfigValueError(f"Cannot represent [{section}] {key} without data loss")
        if original is not None:
            if hasattr(os, "chown"):
                created = os.stat(tmp)
                owner = original.st_uid, original.st_gid
                if owner != (created.st_uid, created.st_gid):
                    os.chown(tmp, *owner)
            os.chmod(tmp, stat.S_IMODE(original.st_mode))
        if create_only:
            # Publish the completed template only if the destination is still free.
            os.link(tmp, filename)
        else:
            os.replace(tmp, filename)
            tmp = None
    except (UnicodeError, configparser.Error):
        raise ConfigWriteError(f"Cannot encode configuration {filename!r}") from None
    except (OSError, LookupError) as error:
        raise ConfigWriteError(f"Cannot save configuration {filename!r}") from error
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
