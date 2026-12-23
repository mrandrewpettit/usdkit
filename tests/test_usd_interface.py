import os

from pxr import Sdf, Usd

from usdkit.core.asset import AssetLayout, file_encoding
from usdkit.usd.bootstrap import bootstrap_asset_layers
from usdkit.usd.interface import add_look, add_model_variants, look_names, set_extents_hint


def _bootstrapped(tmp_path, write_variant_geo, models=("Main", "damaged")):
    layout = AssetLayout.from_folder(str(tmp_path / "Asset"))
    os.makedirs(os.path.dirname(layout.geo))
    write_variant_geo(layout.geo, models)
    bootstrap_asset_layers(layout, "prop")
    return layout


def test_add_look_creates_its_layers_and_keeps_existing_opinions(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)
    asset = Sdf.Layer.FindOrOpen(layout.asset)
    asset.GetPrimAtPath("/Asset").documentation = "keep me"
    asset.Save()

    assert add_look(layout, "chrome")
    assert look_names(layout.asset) == ["Main", "chrome"]
    assert look_names(layout.payload) == ["Main", "chrome"]
    assert not add_look(layout, "chrome")

    asset = Sdf.Layer.FindOrOpen(layout.asset)
    root = asset.GetPrimAtPath("/Asset")
    assert root.documentation == "keep me"
    assert root.variantSelections["Look"] == "Main"
    assert not root.variantSets["Look"].variants["chrome"].primSpec.referenceList.prependedItems
    payload = Sdf.Layer.FindOrOpen(layout.payload)
    chrome = payload.GetPrimAtPath("/Asset").variantSets["Look"].variants["chrome"].primSpec
    assert [r.assetPath for r in chrome.referenceList.prependedItems] == ["./mat/chrome.mat.usd", "./geo/geo.usd"]
    mat = Sdf.Layer.FindOrOpen(layout.mat("chrome"))
    assert mat.GetPrimAtPath("/Asset/mtl")
    assert not os.path.exists(layout.look("chrome"))


def test_add_look_with_maya_look_layers_writes_the_look_file(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)

    assert add_look(layout, "chrome", maya_look_layers=True)

    payload = Sdf.Layer.FindOrOpen(layout.payload).ExportToString()
    assert "@./look/chrome.look.usda@" in payload
    look = Sdf.Layer.FindOrOpen(layout.look("chrome"))
    assert list(look.subLayerPaths) == ["../mat/chrome.mat.usd"]
    assert [r.assetPath for r in look.GetPrimAtPath("/Asset").referenceList.prependedItems] == ["../geo/geo.usd"]


def test_add_look_writes_mat_in_the_layout_encoding(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)
    ascii_layout = AssetLayout.from_folder(layout.asset_dir, file_format="usda")

    assert add_look(ascii_layout, "chrome")
    assert file_encoding(layout.mat("chrome")) == "usda"
    assert file_encoding(layout.mat("Main")) == "usdc"


def test_add_look_keeps_existing_look_layers(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)
    mat = Sdf.Layer.CreateAnonymous(".usda")
    mat.ImportFromString('#usda 1.0\ndef Scope "Asset"\n{\n    def Scope "kept"\n    {\n    }\n}\n')
    mat.Export(layout.mat("chrome"))

    assert add_look(layout, "chrome")
    on_disk = Sdf.Layer.OpenAsAnonymous(layout.mat("chrome"))
    assert on_disk.GetPrimAtPath("/Asset/kept")


def test_add_look_leaves_a_dirty_asset_layer_unsaved(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)
    asset = Sdf.Layer.FindOrOpen(layout.asset)
    asset.GetPrimAtPath("/Asset").documentation = "unsaved"

    assert add_look(layout, "chrome")
    assert asset.dirty
    on_disk = Sdf.Layer.OpenAsAnonymous(layout.asset)
    assert "chrome" not in on_disk.GetPrimAtPath("/Asset").variantSets["Look"].variants


def test_looks_switch_materials(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)
    add_look(layout, "chrome")
    for look in ("Main", "chrome"):
        mat = Sdf.Layer.FindOrOpen(layout.mat(look))
        Sdf.PrimSpec(mat.GetPrimAtPath("/Asset/mtl"), f"{look}_mtl", Sdf.SpecifierDef, "Material")
        mat.Save()

    stage = Usd.Stage.Open(layout.asset)
    assert stage.GetPrimAtPath("/Asset/mtl/Main_mtl")
    stage.GetPrimAtPath("/Asset").GetVariantSets().GetVariantSet("Look").SetVariantSelection("chrome")
    assert stage.GetPrimAtPath("/Asset/mtl/chrome_mtl")
    assert not stage.GetPrimAtPath("/Asset/mtl/Main_mtl")


def test_add_model_variants_only_adds_and_reports_stale(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)
    asset = Sdf.Layer.FindOrOpen(layout.asset)
    asset.GetPrimAtPath("/Asset").variantSelections["Model"] = "damaged"
    asset.Save()
    write_variant_geo(layout.geo, ("Main", "hero"))

    stale = add_model_variants(layout.asset, layout.geo, "Asset")

    asset = Sdf.Layer.FindOrOpen(layout.asset)
    root = asset.GetPrimAtPath("/Asset")
    assert sorted(root.variantSets["Model"].variants.keys()) == ["Main", "damaged", "hero"]
    assert root.variantSelections["Model"] == "damaged"
    assert stale == ["damaged"]


def test_set_extents_hint(tmp_path, write_variant_geo):
    layout = _bootstrapped(tmp_path, write_variant_geo)

    assert set_extents_hint(layout.asset, layout.geo, "Asset")
    assert not set_extents_hint(layout.asset, layout.geo, "Asset")

    asset = Sdf.Layer.FindOrOpen(layout.asset)
    attr = asset.GetPrimAtPath("/Asset").attributes["extentsHint"]
    assert [tuple(v) for v in attr.default] == [(-1, 0, -1), (1, 2, 1)]
