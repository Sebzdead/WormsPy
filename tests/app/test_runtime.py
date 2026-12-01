"""Tests for frozen/standalone runtime helpers and drop-in PySpin resolution."""

import sys
from pathlib import Path

from wormspy.app import runtime


def test_default_config_path_follows_frozen_executable(monkeypatch, tmp_path):
    assert runtime.default_config_path() == Path("config/rig.toml")
    exe = tmp_path / "WormsPy" / "wormspy.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    assert runtime.default_config_path() == exe.parent / "config" / "rig.toml"


def test_configure_pyspin_search_path_finds_drop_in_and_env_dirs(monkeypatch, tmp_path):
    monkeypatch.delenv("SPINNAKER_PYTHON_DIR", raising=False)
    monkeypatch.setattr(sys, "path", list(sys.path))

    assert runtime.configure_pyspin_search_path(tmp_path) is None

    drop_in = tmp_path / "pyspin" / "PySpin"
    drop_in.mkdir(parents=True)
    (drop_in / "__init__.py").write_text("SENTINEL = 'dropin'\n")

    found = runtime.configure_pyspin_search_path(tmp_path)
    assert found == drop_in
    assert sys.path[0] == str(tmp_path / "pyspin")

    env_root = tmp_path / "custom"
    env_pkg = env_root / "PySpin"
    env_pkg.mkdir(parents=True)
    (env_pkg / "__init__.py").write_text("SENTINEL = 'env'\n")
    monkeypatch.setenv("SPINNAKER_PYTHON_DIR", str(env_root))

    found_env = runtime.configure_pyspin_search_path(tmp_path)
    assert found_env == env_pkg
    assert sys.path[0] == str(env_root)


def test_app_icon_path_finds_generated_ico():
    icon = runtime.app_icon_path()
    assert icon is not None
    assert icon.is_file()
    assert icon.suffix == ".ico"
