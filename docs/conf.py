# SPDX-FileCopyrightText: 2026 Jonas Remmert
# SPDX-License-Identifier: Apache-2.0

project = "mgram"
copyright = "2026, Jonas Remmert"
extensions = ["mgram.sphinx"]
html_theme = "sphinx_rtd_theme"
exclude_patterns = ["_build", "showcase"]
html_static_path = ["_static"]
html_extra_path = ["llms.txt"]
html_css_files = ["custom.css"]
mgram_theme = "theme.toml"
