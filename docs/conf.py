"""Sphinx documentation for the installed package."""

from importlib.metadata import version as package_version

project = "ConfigModel"
author = "Vasily Maslyukov"
copyright = "2024, Vasily Maslyukov"
version = release = package_version(project)

extensions = ["sphinx.ext.autodoc", "myst_parser"]
# Older builds generated an additional copy of the API reference in api/.
exclude_patterns = ["_build", "api/**"]
html_theme = "alabaster"
html_theme_options = {"sidebar_width": "260px", "page_width": "1100px"}
