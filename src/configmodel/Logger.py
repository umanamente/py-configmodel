"""Compatibility facade for applications that enable ConfigModel diagnostics."""
import logging

_logger = logging.getLogger("configmodel")


class Log:
    """Send opt-in diagnostics through the application's logging configuration."""

    logging_enabled = False

    @classmethod
    def debug(cls, message):
        if cls.logging_enabled:
            _logger.debug(message)

    @classmethod
    def error(cls, message):
        if cls.logging_enabled:
            _logger.error(message)
