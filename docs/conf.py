"""Sphinx configuration for the installed project package."""

from importlib.metadata import version as package_version

project = "Festivalbeats Python client"
author = "Zhenyuan Liu"
copyright = "2026, Zhenyuan Liu"
release = package_version("festivalbeats-zl3785")
version = release
extensions = ["sphinx.ext.autodoc", "sphinx.ext.napoleon"]
html_theme = "sphinx_rtd_theme"
exclude_patterns = ["_build", ".DS_Store"]
html_static_path = []
autodoc_member_order = "bysource"
