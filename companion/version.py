"""Numeric platform version and qualified distribution name from one metadata file."""

import re
import tomllib

from .paths import resource_root

with (resource_root() / "pyproject.toml").open("rb") as source:
    metadata = tomllib.load(source)
VERSION = metadata["project"]["version"]
CHANNEL = metadata["tool"]["minecompanion"]["channel"]
if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION) or (
    CHANNEL and not re.fullmatch(r"(preview|rc)\.[1-9]\d*", CHANNEL)
):
    raise ValueError("Invalid MineCompanion release identifier")
DISPLAY_VERSION = VERSION + ("-" + CHANNEL if CHANNEL else "")
TAG = "v" + DISPLAY_VERSION
