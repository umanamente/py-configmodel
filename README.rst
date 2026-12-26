.. image:: https://img.shields.io/pypi/v/ConfigModel
   :target: https://pypi.org/project/ConfigModel/
   :alt: PyPI

.. image:: https://readthedocs.org/projects/py-configmodel/badge/?version=latest
   :target: https://py-configmodel.readthedocs.io/en/latest/
   :alt: Documentation

.. image:: https://codecov.io/github/umanamente/py-configmodel/graph/badge.svg
   :target: https://codecov.io/github/umanamente/py-configmodel
   :alt: Codecov

===========
ConfigModel
===========

Define settings as Python attributes, keep them in an editable INI file and
use the same types after restarting your application. ConfigModel supports
Python 3.8 and newer and uses only the standard library at runtime.

Quick start
-----------

Install a published release with ``python -m pip install ConfigModel``.
For the examples on the development branch, check out ``develop`` and run
``python -m pip install .`` in the repository. The features described here
include changes made after 0.2.1. Run this example in an empty directory.

.. code-block:: python

    from pathlib import Path
    from configmodel import ConfigModel

    class AppConfig(ConfigModel):
        dark_mode = False

        class AccountInfo:
            username: str = "guest"
            refresh_seconds: int = 60

    path = Path("app.ini")
    cfg = AppConfig(path)
    cfg.AccountInfo.refresh_seconds = 30

    assert AppConfig(path).AccountInfo.refresh_seconds == 30
    assert AppConfig(path).dark_mode is False

Opening a writable configuration creates the file and fills in missing
defaults. Each assignment saves immediately. Here is the resulting ``app.ini``.

.. code-block:: ini

    [Global]
    dark_mode = False

    [account_info]
    username = guest
    refresh_seconds = 30

Choosing a binding
------------------

Use ``AppConfig(path)`` for independent files. Relative paths are fixed
against the working directory at construction. Use a string or a ``Path``
ending in ``.ini`` (any case) in an existing directory. ``AppConfig()``
without a path creates a detached instance that does no file I/O.

For a module-wide configuration, decorate the root class.

.. code-block:: python

    from configmodel import ConfigModel, config_file, nested_field

    @config_file("client.ini", strict=True)
    class Client(ConfigModel):
        @nested_field("server")
        class Connection:
            host = "localhost"
            port = 8080

    Client.Connection.port = 8443
    assert Client.Connection.port == 8443

The decorator opens the file beside the defining module at class definition
time, often during import. Access the class directly. Both APIs accept
absolute paths and the same options. With ``read_only=True``, missing keys
use in-memory defaults, no file is created or rewritten and writes fail.

Mapping Python names to INI
---------------------------

* Root fields go in ``[Global]``. An inner class such as ``AccountInfo``
  becomes ``[account_info]``. It can inherit from ``ConfigModel`` or be a
  plain class. Plain sections supply declarations without running constructors.
* Use ``@nested_field("server")`` to choose a section name. Further levels
  become dotted keys. For example, ``Client.Connection.Proxy.host`` would
  map to ``proxy.host`` in ``[server]``.
* Section names are case-sensitive. Option names are case-insensitive and
  written in lowercase. ``Global`` and ``DEFAULT`` are reserved section names.
  Duplicate addresses and recursive sections are rejected.
* Inherited fields are included. Private names beginning with ``_``, methods,
  properties and ``ClassVar`` annotations are ignored. Set ``strict=True`` to
  reject assignments to undeclared public attributes, including in nested
  sections. Otherwise, these attributes live only in memory.

Reuse a ``ConfigModel`` subclass for independent sections. These two
instances create ``[photos]`` and ``[maps]``.

.. code-block:: python

    from configmodel import ConfigModel

    class Service(ConfigModel):
        endpoint = "https://example.com"

    class Services(ConfigModel):
        photos = Service()
        maps = Service()

    services = Services("services.ini")
    services.photos.endpoint = "https://example.com/photos"

Types and missing values
------------------------

Use ``str``, ``bool``, ``int`` or ``float``. An explicit annotation takes
precedence over the type inferred from a default. Assign Python values of
the declared type. For example, set ``cfg.dark_mode = False``.
A float accepts integers but must be finite. Boolean input from INI or the
environment accepts ``true/false``, ``yes/no``, ``on/off`` and ``1/0``,
ignoring case.

* A bare ``name: str`` defaults to the empty string. An ``int``, ``float`` or
  ``bool`` without a default needs a value in the file or environment.
* ``Optional[T]`` or an explicit ``None`` default permits ``None``. A missing
  nullable field without a concrete default reads as ``None``. An empty INI
  string remains distinct from ``None`` for nullable text.
* Assigning ``None`` stores ``@none``. In nullable text fields, double the
  first ``@`` when editing a literal starting with that character. For example,
  ``@@none`` means the string ``"@none"``. Python assignments escape it
  automatically. Environment values do not use this escape convention.

Field options and secrets
-------------------------

.. code-block:: python

    from typing import Optional
    from configmodel import ConfigModel, field

    class WebApp(ConfigModel):
        port: int = field(
            8080, name="http_port", env="WEBAPP_PORT",
            validator=lambda n: 1 <= n <= 65535,
        )
        token: Optional[str] = field(env="WEBAPP_TOKEN", secret=True)
        title: str = field("Dashboard", required=True)

    app = WebApp("web.ini")

``field()`` can rename an option, set a fallback or validate values.
``required=True`` rejects ``None`` and empty strings. A validator receives a
non-null converted value and must return a truthy result to accept it.

The named environment variable takes precedence over the INI value, which
takes precedence over the model default. An override is never copied to
disk. An override blocks assignments to an otherwise writable field
with ``ConfigConflictError``.

``secret=True`` makes a field read-only and omits it from generated files.
Existing INI secrets remain readable and stored as plain text. Supply
sensitive values through the environment and keep them out of source code.

Grouped updates, reloads and templates
--------------------------------------

Continue the quick start with its ``cfg`` instance and ``AppConfig`` class.

.. code-block:: python

    from configmodel import batch, close, flush, reload, write_template

    with batch(cfg):
        cfg.dark_mode = True
        cfg.AccountInfo.username = "sam"

    reload(cfg)
    assert cfg.AccountInfo.username == "sam"
    write_template(AppConfig, "app.example.ini")
    flush(cfg)
    close(cfg)

* ``batch`` saves once on successful exit and rolls back if the block raises.
  It holds the file lock during the block, so keep it short and avoid
  waiting for other threads that might use the same configuration.
* ``reload`` refreshes file and environment values without writing. It
  refuses to discard pending edits.
* ``flush`` completes pending writes. ``close`` also prevents further writes.
  These four functions accept a bound instance or decorated root class.
  Finish any batch before calling ``reload``, ``flush`` or ``close``.
* ``write_template`` creates a new file from defaults without secrets or
  overrides. Required fields without defaults appear blank. This operation
  needs hard link support and never overwrites an existing file.

Persistence and errors
----------------------

Opening a complete file leaves its bytes intact. Each save merges changes
with the latest file, retaining unrelated options. A rewrite normalizes
formatting and drops comments. Values that cannot survive an INI round
trip, such as text with significant leading spaces, are rejected.

ConfigModel checks a temporary file in the same directory before replacing
the original. Failed synchronous writes leave the previous file and cached
values intact. Bindings to the same path coordinate writes across threads
within one process. Coordinate separate processes and external writers
yourself. Other bindings retain their cached values until refreshed.

Replacement preserves POSIX mode and ownership. On Windows the writer
checks the owner and discretionary access rules before saving an existing
file. Use a directory with appropriate permissions. Do not rely on
replacement preserving hard links, extended attributes or alternate streams.

Catch ``ConfigError`` or one of its subclasses. Invalid declarations raise
``ConfigSchemaError`` and invalid data raises ``ConfigValueError``. Loading
and saving can raise ``ConfigReadError`` and ``ConfigWriteError``.
Conflicting updates raise ``ConfigConflictError``. Unknown assignments in
strict mode raise ``AttributeError``.

Migrating from 0.2.1
--------------------

Back up your INI and open it with ``read_only=True`` before enabling writes.

#. Files must be UTF-8 unless you specify another encoding. Use the actual
   encoding of a legacy file, for example ``encoding="cp1252"``, or convert
   a copy to UTF-8.
#. Replace comparisons against strings like ``"False"`` with typed checks.
   ``typed=False`` retains legacy string reads from INI. Python defaults
   and assignments may still have their original types in that mode.
#. Fill missing numeric and boolean fields or declare defaults. Review
   explicit ``None`` defaults and escape literal ``@none`` in nullable fields.
#. Percent signs are literal by default. Set ``interpolation=True`` for
   existing ``%(name)s`` references. In that mode use ``%%`` for a literal
   percent sign.
#. Check aliases for collisions after lowercasing option names. An INI key
   such as ``api_key`` now supplies the value of a field named ``API_KEY``.
