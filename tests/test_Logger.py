"""Diagnostics must honor application logging and never expose settings."""
import logging

from mock_Serializer import MockSerializer

from configmodel import ConfigModel
from configmodel.Logger import Log


def test_logger_disabled(monkeypatch, caplog, capsys):
    monkeypatch.setattr(Log, "logging_enabled", False)
    with caplog.at_level(logging.DEBUG, logger="configmodel"):
        Log.debug("debug message")
        Log.error("error message")
    assert not caplog.records
    assert capsys.readouterr() == ("", "")


def test_logger_enabled(monkeypatch, caplog, capsys):
    monkeypatch.setattr(Log, "logging_enabled", True)
    with caplog.at_level(logging.DEBUG, logger="configmodel"):
        Log.debug("debug message")
        Log.error("error message")
    assert caplog.record_tuples == [
        ("configmodel", logging.DEBUG, "debug message"),
        ("configmodel", logging.ERROR, "error message"),
    ]
    assert capsys.readouterr() == ("", "")


def test_serializer_diagnostics_exclude_values(monkeypatch, caplog, capsys, tmp_path):
    class Credentials(ConfigModel):
        password = "private-default"

    monkeypatch.setattr(Log, "logging_enabled", True)
    with caplog.at_level(logging.DEBUG, logger="configmodel"), MockSerializer.registration():
        for extension in ("mock", "ini"):
            config = Credentials(str(tmp_path / f"settings.{extension}"))
            config.password = "private-update"
            assert config.password == "private-update"

    assert "MockSerializer updated a field" in caplog.messages
    stdout, stderr = capsys.readouterr()
    for value in ("private-default", "private-update"):
        assert value not in caplog.text
        assert value not in stdout + stderr
