import configparser
import os
import re
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from configmodel import ConfigModel
from configmodel.errors import ConfigWriteError

if os.name != "nt":
    pytest.skip("Windows file permissions", allow_module_level=True)

from configmodel import _permissions


class Settings(ConfigModel):
    name = "original"


def set_permissions(path, protected, rights="F"):
    # Modify only the test file. On protected files only the current user retains access.
    system = Path(os.environ["SystemRoot"]) / "System32"
    user = subprocess.check_output([str(system / "whoami.exe"), "/user", "/fo", "csv", "/nh"])
    sid = re.search(rb"S-1-[\d-]+", user).group().decode("ascii")
    args = [str(system / "icacls.exe"), str(path)]
    if protected:
        args.append("/inheritance:r")
    subprocess.run(args + ["/grant:r", f"*{sid}:({rights})"], check=True, capture_output=True)


@pytest.mark.parametrize("protected", [True, False])
def test_permissions_match_before_first_write_and_after_replace(tmp_path, protected):
    path = tmp_path / "settings.ini"
    app = Settings(path)
    before = _permissions._descriptor(str(path)).raw
    set_permissions(path, protected)
    expected = _permissions._descriptor(str(path)).raw
    assert expected != before
    write = configparser.ConfigParser.write

    def check_before_write(parser, stream):
        assert stream.tell() == 0
        assert _permissions._descriptor(stream.name).raw == expected
        with pytest.raises(PermissionError):
            open(stream.name, "rb").close()
        write(parser, stream)

    with patch.object(configparser.ConfigParser, "write", check_before_write):
        app.name = "updated"
    assert _permissions._descriptor(str(path)).raw == expected
    assert Settings(path).name == "updated"


def test_file_without_write_access_is_not_replaced(tmp_path):
    path = tmp_path / "settings.ini"
    app = Settings(path)
    before = path.read_bytes()
    set_permissions(path, True, "R,D")
    with pytest.raises(ConfigWriteError):
        app.name = "rejected"
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("status", [5, 0])
def test_denied_or_ineffective_acl_copy_preserves_original(tmp_path, status):
    path = tmp_path / "settings.ini"
    app = Settings(path)
    set_permissions(path, True)
    before = path.read_bytes()
    descriptor = _permissions._descriptor(str(path)).raw
    with patch.object(_permissions._api, "SetNamedSecurityInfoW", return_value=status):
        with patch.object(configparser.ConfigParser, "write", side_effect=AssertionError):
            with pytest.raises(ConfigWriteError):
                app.name = "rejected"
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == before
    assert _permissions._descriptor(str(path)).raw == descriptor
    assert app.name == "original"
