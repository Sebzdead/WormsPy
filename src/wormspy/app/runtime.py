"""Runtime path, icon, and drop-in PySpin discovery for source and frozen (.exe) runs."""

import os
import sys
from pathlib import Path

_DLL_DIRS: list[object] = []


def is_frozen() -> bool:
    """True when running from a PyInstaller-frozen executable."""
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """Directory beside the executable when frozen, otherwise the working directory."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def default_config_path() -> Path:
    """Default `rig.toml` location: beside the executable when frozen, else `config/rig.toml`."""
    if is_frozen():
        return app_root() / "config" / "rig.toml"
    return Path("config/rig.toml")


def app_icon_path() -> Path | None:
    """Return the first available application icon path, or None if absent."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass is not None:
        candidates.append(Path(meipass) / "assets" / "wormspy.ico")
    candidates.append(app_root() / "packaging" / "wormspy.ico")
    repo_root = Path(__file__).resolve().parents[3]
    candidates.append(repo_root / "packaging" / "wormspy.ico")
    candidates.append(repo_root / "media" / "Wormspy.png")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def should_show_gui_errors() -> bool:
    """True when startup errors should be shown in a GUI dialog instead of stderr."""
    return is_frozen() or sys.stderr is None


def _register_dll_dir(path: Path) -> None:
    add_dll = getattr(os, "add_dll_directory", None)
    if add_dll is None or not path.is_dir():
        return
    try:
        _DLL_DIRS.append(add_dll(str(path)))
    except OSError:
        pass


def configure_pyspin_search_path(root: Path | None = None) -> Path | None:
    """Add a drop-in PySpin directory to ``sys.path`` and Windows' DLL search path.

    Checks ``SPINNAKER_PYTHON_DIR`` first, then ``<root>/pyspin`` (defaulting ``root`` to
    :func:`app_root`). Returns the resolved ``PySpin`` directory if found, else ``None``.
    """
    candidates: list[Path] = []
    env_dir = os.environ.get("SPINNAKER_PYTHON_DIR", "").strip()
    if env_dir:
        candidates.append(Path(env_dir).expanduser())
    candidates.append((app_root() if root is None else Path(root)) / "pyspin")

    for cand in candidates:
        if (cand / "PySpin" / "__init__.py").is_file():
            sys_entry = str(cand)
            pkg_dir = cand / "PySpin"
        elif (cand / "PySpin.py").is_file():
            sys_entry = str(cand)
            pkg_dir = cand
        elif cand.name == "PySpin" and (cand / "__init__.py").is_file():
            sys_entry = str(cand.parent)
            pkg_dir = cand
        else:
            continue

        if sys_entry not in sys.path:
            sys.path.insert(0, sys_entry)
        _register_dll_dir(Path(sys_entry))
        _register_dll_dir(pkg_dir)
        return pkg_dir
    return None
