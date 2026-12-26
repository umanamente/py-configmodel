Contributing to ConfigModel
===========================

Development environment
-----------------------

Use Python 3.11 or later for the development tools. The package itself
requires Python 3.8 or later. CI runs the test suite on Windows and Linux
with Python 3.11 through 3.15.

From the repository root, create an isolated environment::

    python -m venv .venv

Activate it with ``source .venv/bin/activate`` on Linux or macOS, or
``.venv\Scripts\Activate.ps1`` in PowerShell. Then install the project
and the tools::

    python -m pip install --upgrade pip
    python -m pip install -e ".[testing]" build twine mypy ruff -r docs/requirements.txt

Checks
------

Run the full suite with branch coverage::

    python -m coverage run -m pytest
    python -m coverage report
    python -O -m pytest tests/test_model_binding.py tests/test_ini_persistence.py
    python -m mypy --check-untyped-defs src/configmodel
    python -m ruff check --isolated --select F,E4,E7,E9 src tests

To run one test module without coverage, use
``python -m pytest tests/test_SerializerIni.py``. Add a regression test
for each fix. For changes affecting files, use a temporary directory, open
the saved file with a fresh model and check the stored values and types.

Build the documentation with warnings treated as errors::

    python -m sphinx -W --keep-going -b html docs docs/_build/html

Open ``docs/_build/html/index.html`` to review the rendered pages.
The home page includes ``README.rst``. The API reference uses the
installed package, so run the installation step before building it.

Build both package formats and check their metadata::

    python -m build
    python -m twine check --strict dist/*

CI tests the source tree and also installs the wheel into a clean
environment. To verify an installed wheel locally, use a second virtual
environment outside this checkout, install the exact wheel path, and run
``python -I -c "import configmodel as c; print(c.__file__)"`` there.
The path should point inside that environment's ``site-packages``.

Pull requests and releases
--------------------------

* Check the `issue tracker <https://github.com/umanamente/py-configmodel/issues>`_
  for existing reports. Include the Python version, OS, minimal model, expected
  behavior and actual result. Replace credentials and private values in sample files.
* Branch from ``develop`` and open a pull request back to ``develop``.
  Include the behavior change, compatibility considerations and checks run.
  Use Conventional Commit subjects such as ``fix: preserve existing INI values``
  or ``feat: add a read-only mode``. Preserve that subject when squashing.
* Leave the version in ``setup.cfg`` unchanged in feature branches. A push
  to ``develop`` or a pull request runs checks only.
* When maintainers decide to release, they review the changes from
  ``develop`` in a pull request to ``master``. After a push to ``master``
  passes the required checks, Python Semantic Release determines the next
  version from commits, updates ``setup.cfg`` and ``CHANGELOG.md`` and
  creates the tag and GitHub release. If a release was created, the workflow
  rebuilds and verifies the distributions, publishes to PyPI using the
  repository's ``PYPI_TOKEN`` and attaches the artifacts to GitHub.
  The release configuration permits patch and minor releases in the
  0.x series. Review breaking changes before merging to ``master``.
