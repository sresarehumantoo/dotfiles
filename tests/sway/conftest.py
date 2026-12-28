"""Loads the extensionless Python helpers in config/sway as modules."""

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

sys.dont_write_bytecode = True

SWAY_DIR = Path(__file__).resolve().parents[2] / "config" / "sway"
SESSION_VARS = ("SWAYSOCK", "I3SOCK", "WAYLAND_DISPLAY", "DISPLAY",
                "DBUS_SESSION_BUS_ADDRESS")


@pytest.fixture
def load_script(monkeypatch, tmp_path):
    """load_script("sway-monocle") returns a fresh module, cut off from any live session."""
    for var in SESSION_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))

    def load(name):
        loader = SourceFileLoader(name.replace("-", "_"), str(SWAY_DIR / name))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module

    return load
