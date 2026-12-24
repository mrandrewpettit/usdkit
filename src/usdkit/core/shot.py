"""Shot naming and on-disk layout."""

from __future__ import annotations

import os
from dataclasses import dataclass

from .asset import relative_asset_path
from .constants import INTERFACE_FORMAT, SHOT_DEPARTMENTS, SHOW_FILE


@dataclass(frozen=True)
class ShotLayout:
    """Paths of a shot's layers.

    shot_dir/
        {name}.usda              entry: sublayers the department layers (and optional base layers)
        {name}_{department}.usda one empty layer per department, strongest first in the stack
    """

    shot_dir: str
    name: str

    @classmethod
    def from_folder(cls, shot_dir: str, name: str | None = None) -> ShotLayout:
        """Layout for shot_dir; the name defaults to the folder name."""
        shot_dir = os.path.normpath(shot_dir)
        return cls(shot_dir, name or os.path.basename(shot_dir))

    @property
    def shot(self) -> str:
        return os.path.join(self.shot_dir, f"{self.name}.{INTERFACE_FORMAT}")

    def department(self, name: str) -> str:
        return os.path.join(self.shot_dir, f"{self.name}_{name}.{INTERFACE_FORMAT}")

    def departments(self, names: tuple[str, ...] = SHOT_DEPARTMENTS) -> list[str]:
        return [self.department(name) for name in names]

    def as_dict(self, names: tuple[str, ...] = SHOT_DEPARTMENTS) -> dict[str, str]:
        return {"shot": self.shot, **{name: self.department(name) for name in names}}


def sequence_layers_dir(sequence_root: str) -> str:
    """Folder that holds a sequence's layers: <sequence_root>/<sequence name>."""
    sequence_root = os.path.normpath(sequence_root)
    return os.path.join(sequence_root, os.path.basename(sequence_root))


def find_show_template(start_dir: str) -> str | None:
    """Absolute path of show.usda at start_dir or a parent directory, or None."""
    current = os.path.abspath(start_dir)
    while True:
        candidate = os.path.join(current, SHOW_FILE)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def shot_sequence_entry(shot_dir: str) -> str:
    """Absolute path of the sequence entry a shot sublayers: ../<seq>/<seq>.usda."""
    shot_dir = os.path.normpath(shot_dir)
    sequence = os.path.basename(os.path.dirname(shot_dir))
    return os.path.join(os.path.dirname(shot_dir), sequence, f"{sequence}.{INTERFACE_FORMAT}")


def default_base_layer(kind_dir: str, kind: str) -> str | None:
    """Relative base layer for a sequence or shot folder, or None when the target is missing.

    kind is "sequence" or "shot". A sequence's base is the show template found from kind_dir.
    A shot's base is shot_sequence_entry(kind_dir). The path is relative to the directory create_shot
    will write into.
    """
    if kind == "sequence":
        layers_dir = sequence_layers_dir(kind_dir)
        show = find_show_template(kind_dir)
        if not show:
            return None
        return relative_asset_path(show, layers_dir)
    entry = shot_sequence_entry(kind_dir)
    if not os.path.isfile(entry):
        return None
    return relative_asset_path(entry, os.path.normpath(kind_dir))
