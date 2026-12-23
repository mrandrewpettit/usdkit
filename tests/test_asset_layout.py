import os

import pytest

from usdkit.core.asset import AssetLayout, file_encoding, is_valid_identifier, relative_asset_path


def test_layout_paths(tmp_path):
    layout = AssetLayout.from_folder(str(tmp_path / "Chair"))
    usd_dir = os.path.join(str(tmp_path), "Chair", "usd")
    assert layout.name == "Chair"
    assert layout.file_format == "usdc"
    assert layout.usd_dir == usd_dir
    assert layout.asset == os.path.join(usd_dir, "Chair.usda")
    assert layout.payload == os.path.join(usd_dir, "payload.usda")
    assert layout.geo == os.path.join(usd_dir, "geo", "geo.usd")
    assert layout.look() == os.path.join(usd_dir, "look", "Main.look.usda")
    assert layout.look("chrome") == os.path.join(usd_dir, "look", "chrome.look.usda")
    assert layout.mat("chrome") == os.path.join(usd_dir, "mat", "chrome.mat.usd")
    assert set(layout.as_dict()) == {"asset", "payload", "geo", "look", "mat"}


def test_encoding_doesnt_change_paths(tmp_path):
    binary = AssetLayout.from_folder(str(tmp_path / "Chair"))
    ascii_ = AssetLayout.from_folder(str(tmp_path / "Chair"), file_format="usda")
    assert binary.as_dict() == ascii_.as_dict()


def test_file_encoding(tmp_path):
    from pxr import Sdf

    layer = Sdf.Layer.CreateAnonymous()
    for fmt in ("usda", "usdc"):
        path = str(tmp_path / f"{fmt}.usd")
        layer.Export(path, args={"format": fmt})
        assert file_encoding(path) == fmt


def test_layout_explicit_name_and_bad_format(tmp_path):
    assert AssetLayout.from_folder(str(tmp_path), "Other").name == "Other"
    with pytest.raises(ValueError):
        AssetLayout(str(tmp_path), "Chair", "abc")


@pytest.mark.parametrize(
    "name, valid", [("Chair", True), ("_chair_01", True), ("01chair", False), ("my-chair", False), ("", False)]
)
def test_identifier(name, valid):
    assert is_valid_identifier(name) is valid


def test_relative_asset_path(tmp_path):
    anchor = str(tmp_path)
    assert relative_asset_path(os.path.join(anchor, "geo", "a.usda"), anchor) == "./geo/a.usda"
    assert relative_asset_path(os.path.join(anchor, "a.usda"), os.path.join(anchor, "mat")) == "../a.usda"
