import os

from usdkit.core.asset import AssetLayout, asset_folder, component_folders
from usdkit.core.checks import (
    asset_bootstrapped,
    asset_type,
    departments_selected,
    file_format,
    folder_set,
    identifier,
    model_variant_sets,
)
from usdkit.usd.bootstrap import bootstrap_asset_layers


def test_names_formats_and_folders():
    assert identifier("Chair", "asset name", capital=True) == ""
    assert "capital" in identifier("chair", "asset name", capital=True)
    assert "asset name" in identifier("1Chair", "asset name")
    assert folder_set("") == "No asset folder set."
    assert folder_set("/show") == ""
    assert file_format("usdc") == ""
    assert "usda" in file_format("abc")
    assert asset_type("set") == ""
    assert "character" in asset_type("camera")
    assert departments_selected([]) == "Select at least one department."
    assert departments_selected(["layout"]) == ""


def test_asset_folder_follows_the_type(tmp_path):
    project = str(tmp_path)
    assert asset_folder(project, "character", "Hero") == os.path.join(project, "chars", "Hero")
    assert asset_folder(project, "prop", "Chair") == os.path.join(project, "props", "Chair")
    assert asset_folder(project, "set", "Beach") == os.path.join(project, "sets", "Beach")
    layout = AssetLayout.from_folder(asset_folder(project, "prop", "Chair"), "Chair")
    bootstrap_asset_layers(layout, "prop")
    assert component_folders(project, "Chair") == [layout.asset_dir]


def test_publish_requires_bootstrap_and_a_set_per_model_variant(tmp_path):
    layout = AssetLayout.from_folder(str(tmp_path / "Asset"))
    assert "Asset Bootstrap" in asset_bootstrapped(layout.asset)

    bootstrap_asset_layers(layout, "prop")
    assert asset_bootstrapped(layout.asset) == ""
    assert "Model_Main" in model_variant_sets(layout.geo, "Asset", [])
    assert model_variant_sets(layout.geo, "Asset", ["Main"]) == ""
