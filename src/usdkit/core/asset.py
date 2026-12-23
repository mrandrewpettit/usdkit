"""Asset naming and on-disk layout."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from .constants import ASSET_TYPE_DIRS, DATA_EXT, DATA_FORMAT, FORMATS, INTERFACE_FORMAT, SHADING_VARIANT, USD_DIR

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def asset_folder(project_dir: str, asset_type: str, name: str) -> str:
    """<project>/<chars|props|sets>/<name> for an asset type."""
    if asset_type not in ASSET_TYPE_DIRS:
        raise ValueError(f"Unknown asset type {asset_type!r}, expected one of {tuple(ASSET_TYPE_DIRS)}")
    return os.path.join(os.path.normpath(project_dir), ASSET_TYPE_DIRS[asset_type], name)


def component_folders(project_dir: str, name: str) -> list[str]:
    """chars/ and props/ folders whose asset interface for name exists."""
    matches = []
    for asset_type in ("character", "prop"):
        folder = asset_folder(project_dir, asset_type, name)
        interface = os.path.join(folder, USD_DIR, f"{name}.{INTERFACE_FORMAT}")
        if os.path.isfile(interface):
            matches.append(folder)
    return matches


def is_valid_identifier(name: str) -> bool:
    """Whether name is usable as a USD prim / variant name (same rule as Tf.IsValidIdentifier)."""
    return bool(name and _IDENTIFIER.match(name))


def file_encoding(file_path: str) -> str:
    """"usdc" for a binary (crate) USD file, otherwise "usda"."""
    with open(file_path, "rb") as f:
        return "usdc" if f.read(8) == b"PXR-USDC" else "usda"


@dataclass(frozen=True)
class AssetLayout:
    """Paths of an asset's layers inside the usd folder of its asset folder.

    asset_dir/usd/
        {name}.usda          asset entry: classes, model + look variant sets, payload
        payload.usda         look switch: each look variant references that look's layer
        geo/geo.usd
        look/{look}.look.usda  one per look: references geo, sublayers that look's mat
        mat/{look}.mat.usd     one per look: materials under /{name}/mtl and bindings

    file_format is the encoding geo and new mat layers are written in; the asset, payload and
    look layers are always usda.
    """

    asset_dir: str
    name: str
    file_format: str = DATA_FORMAT

    def __post_init__(self) -> None:
        if self.file_format not in FORMATS:
            raise ValueError(f"Unknown format {self.file_format!r}, expected one of {FORMATS}")

    @classmethod
    def from_folder(cls, asset_dir: str, name: str | None = None, file_format: str = DATA_FORMAT) -> AssetLayout:
        """Layout for asset_dir; the name defaults to the folder name."""
        asset_dir = os.path.normpath(asset_dir)
        return cls(asset_dir, name or os.path.basename(asset_dir), file_format)

    @property
    def usd_dir(self) -> str:
        return os.path.join(self.asset_dir, USD_DIR)

    @property
    def asset(self) -> str:
        return os.path.join(self.usd_dir, f"{self.name}.{INTERFACE_FORMAT}")

    @property
    def payload(self) -> str:
        return os.path.join(self.usd_dir, f"payload.{INTERFACE_FORMAT}")

    @property
    def geo(self) -> str:
        return os.path.join(self.usd_dir, "geo", f"geo.{DATA_EXT}")

    def look(self, look: str = SHADING_VARIANT) -> str:
        return os.path.join(self.usd_dir, "look", f"{look}.look.{INTERFACE_FORMAT}")

    def mat(self, look: str = SHADING_VARIANT) -> str:
        return os.path.join(self.usd_dir, "mat", f"{look}.mat.{DATA_EXT}")

    def as_dict(self) -> dict[str, str]:
        return {
            "asset": self.asset,
            "payload": self.payload,
            "geo": self.geo,
            "look": self.look(),
            "mat": self.mat(),
        }


def relative_asset_path(path: str, anchor_dir: str) -> str:
    """Forward-slash path of path relative to anchor_dir, './'-prefixed unless it starts with '..'."""
    relative = os.path.relpath(path, anchor_dir).replace("\\", "/")
    return relative if relative.startswith("..") else "./" + relative
