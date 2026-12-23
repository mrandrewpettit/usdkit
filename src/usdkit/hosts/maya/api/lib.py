"""General Maya helpers: plugins, warnings, undo, selection, option vars."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import maya.cmds as cmds

USD_PLUGIN = "mayaUsdPlugin"
WARNING_PREFIX = "[usdkit]"


def warn(message: str) -> None:
    """User-facing warning in the Script Editor / command line."""
    cmds.warning(f"{WARNING_PREFIX} {message}")


def ensure_usd_plugin() -> None:
    """Load Maya USD, which also makes pxr importable."""
    if not cmds.pluginInfo(USD_PLUGIN, query=True, loaded=True):
        cmds.loadPlugin(USD_PLUGIN)


def up_axis() -> str:
    """Scene up axis, "y" or "z"."""
    return "z" if cmds.upAxis(query=True, axis=True) == "z" else "y"


# Maya linear unit name → metersPerUnit (USD stage metadata)
_LINEAR_TO_METERS = {
    "mm": 0.001,
    "millimeter": 0.001,
    "cm": 0.01,
    "centimeter": 0.01,
    "m": 1.0,
    "meter": 1.0,
    "km": 1000.0,
    "kilometer": 1000.0,
    "in": 0.0254,
    "inch": 0.0254,
    "ft": 0.3048,
    "foot": 0.3048,
    "yd": 0.9144,
    "yard": 0.9144,
    "mi": 1609.344,
    "mile": 1609.344,
}


# Maya time unit name → frames per second
_TIME_TO_FPS = {
    "game": 15.0,
    "film": 24.0,
    "pal": 25.0,
    "ntsc": 30.0,
    "show": 48.0,
    "palf": 50.0,
    "ntscf": 60.0,
    "23.976fps": 23.976,
    "29.97fps": 29.97,
    "29.97df": 29.97,
    "47.952fps": 47.952,
    "59.94fps": 59.94,
    "44100fps": 44100.0,
    "48000fps": 48000.0,
}


def frames_per_second() -> float:
    """Scene time unit as frames per second (Maya default film → 24)."""
    unit = cmds.currentUnit(query=True, time=True)
    if unit in _TIME_TO_FPS:
        return _TIME_TO_FPS[unit]
    # Custom units are named "<number>fps", including rates Maya adds in later versions.
    if unit.endswith("fps"):
        try:
            return float(unit[:-3])
        except ValueError:
            pass
    raise ValueError(f"Unsupported Maya time unit '{unit}'")


def meters_per_unit() -> float:
    """Scene linear unit as USD metersPerUnit (Maya default cm → 0.01)."""
    unit = cmds.currentUnit(query=True, linear=True)
    try:
        return _LINEAR_TO_METERS[unit]
    except KeyError as e:
        raise ValueError(f"Unsupported Maya linear unit '{unit}'") from e


def is_batch() -> bool:
    return bool(cmds.about(batch=True))


def selection(flatten: bool = False) -> list[str]:
    """Current selection as long names."""
    return cmds.ls(selection=True, long=True, flatten=flatten) or []


def select(items: list[str]) -> None:
    """Replace the selection, clearing it for an empty list (cmds.select([]) raises)."""
    if items:
        cmds.select(items, replace=True)
    else:
        cmds.select(clear=True)


@contextmanager
def maintained_selection() -> Iterator[None]:
    """Restore the selection afterwards."""
    previous = selection()
    try:
        yield
    finally:
        select(previous)


@contextmanager
def undo_chunk(chunk_name: str) -> Iterator[None]:
    """Group every change made inside the block into one undo step."""
    cmds.undoInfo(openChunk=True, chunkName=chunk_name)
    try:
        yield
    finally:
        cmds.undoInfo(closeChunk=True)


class OptionVars:
    """Typed access to Maya option vars under a common prefix, e.g. OptionVars("usdkit_geoPublisher")."""

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix

    def _key(self, key: str) -> str:
        return f"{self.prefix}_{key}"

    def get(self, key: str, default):
        """Stored value converted to the type of default, or default when unset."""
        name = self._key(key)
        if not cmds.optionVar(exists=name):
            return default
        value = cmds.optionVar(query=name)
        if isinstance(default, bool):
            return bool(value)
        if isinstance(default, int):
            return int(value)
        if isinstance(default, float):
            return float(value)
        return str(value)

    def set(self, key: str, value) -> None:
        name = self._key(key)
        if isinstance(value, bool | int):
            cmds.optionVar(intValue=(name, int(value)))
        elif isinstance(value, float):
            cmds.optionVar(floatValue=(name, value))
        else:
            cmds.optionVar(stringValue=(name, str(value)))
