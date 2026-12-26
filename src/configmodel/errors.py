"""Public exceptions raised by ConfigModel."""


class ConfigError(Exception):
    """Base class for configuration errors."""


class ConfigSchemaError(ConfigError, ValueError):
    """A model declaration is invalid or ambiguous."""


class ConfigValueError(ConfigError, ValueError):
    """A field cannot be converted to the requested type."""


class ConfigReadError(ConfigError, OSError):
    """The configuration file could not be loaded."""


class ConfigWriteError(ConfigError, OSError):
    """An update could not be saved."""


class ConfigConflictError(ConfigError):
    """Pending changes would be lost by the requested operation."""
