"""Execute the documented examples as a user script, including @config_file."""
import os
import re
import subprocess
import sys
from pathlib import Path
from textwrap import dedent

import configmodel


def test_readme_examples(tmp_path):
    readme = (Path(__file__).parents[1] / "README.rst").read_text(encoding="utf-8")
    blocks = re.findall(
        r"^\.\. code-block:: (python|ini)\n\n((?:(?:    .*)?\n)+)", readme, re.MULTILINE
    )
    code = [dedent(body) for language, body in blocks if language == "python"]
    assert len(code) >= 5
    expected = next(dedent(body).strip() for language, body in blocks if language == "ini")
    script = tmp_path / "example.py"
    script.write_text("\n".join(code), encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(Path(configmodel.__file__).resolve().parents[1]))
    env.pop("WEBAPP_PORT", None)
    env.pop("WEBAPP_TOKEN", None)
    subprocess.run([sys.executable, str(script)], env=env, cwd=tmp_path, check=True, timeout=30)
    assert (tmp_path / "app.example.ini").exists()
    assert "username = sam" in (tmp_path / "app.ini").read_text(encoding="utf-8")
    # The first example must also work on its own and match its displayed INI.
    first = tmp_path / "first"
    first.mkdir()
    script.write_text(code[0], encoding="utf-8")
    subprocess.run([sys.executable, str(script)], env=env, cwd=first, check=True, timeout=30)
    assert (first / "app.ini").read_text(encoding="utf-8").strip() == expected
