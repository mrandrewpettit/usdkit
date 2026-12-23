import os

from pxr import Sdf, Usd, UsdGeom

from usdkit.core.asset import AssetLayout, file_encoding
from usdkit.usd.bootstrap import bootstrap_asset_layers, bootstrap_set_layer


def _layout(tmp_path, write_variant_geo, file_format="usdc"):
    layout = AssetLayout.from_folder(str(tmp_path / "Asset"), file_format=file_format)
    os.makedirs(os.path.dirname(layout.geo))
    write_variant_geo(layout.geo)
    return layout


def test_bootstrap_creates_the_layers(tmp_path, write_variant_geo):
    layout = _layout(tmp_path, write_variant_geo)

    assert bootstrap_asset_layers(layout, "character") == []

    mat = Sdf.Layer.FindOrOpen(layout.mat())
    assert file_encoding(layout.mat()) == "usdc"
    assert mat.defaultPrim == "Asset"
    assert mat.GetPrimAtPath("/Asset").typeName == ""
    assert mat.GetPrimAtPath("/Asset/mtl").typeName == "Scope"
    assert not mat.GetPrimAtPath("/Asset").variantSets

    assert not os.path.exists(layout.look())

    payload = Sdf.Layer.FindOrOpen(layout.payload)
    payload_root = payload.GetPrimAtPath("/Asset")
    assert payload.defaultPrim == "Asset"
    assert payload_root.typeName == ""
    assert not payload_root.referenceList.prependedItems
    look_main = payload_root.variantSets["Look"].variants["Main"].primSpec
    assert [r.assetPath for r in look_main.referenceList.prependedItems] == ["./mat/Main.mat.usd", "./geo/geo.usd"]
    assert dict(payload_root.variantSelections) == {"Look": "Main"}

    asset = Sdf.Layer.FindOrOpen(layout.asset)
    root = asset.GetPrimAtPath("/Asset")
    assert [prim.name for prim in asset.rootPrims] == ["_class_", "Asset"]
    assert asset.GetPrimAtPath("/_class_/character").specifier == Sdf.SpecifierClass
    assert [str(p) for p in root.inheritPathList.prependedItems] == ["/_class_/Asset", "/_class_/character"]
    assert root.typeName == ""
    assert root.kind == "component"
    assert root.assetInfo["name"] == "Asset"
    assert root.assetInfo["identifier"].path == "./Asset.usda"
    assert [p.assetPath for p in root.payloadList.prependedItems] == ["./payload.usda"]
    assert list(root.variantSetNameList.prependedItems) == ["Model", "Look"]
    assert sorted(root.variantSets["Model"].variants.keys()) == ["Main", "damaged"]
    for variant_set in ("Model", "Look"):
        for variant in root.variantSets[variant_set].variants.values():
            spec = variant.primSpec
            assert not spec.nameChildren and not spec.referenceList.prependedItems, (variant_set, variant.name)
    assert dict(root.variantSelections) == {"Model": "Main", "Look": "Main"}


def test_units_are_copied_from_geo(tmp_path, write_variant_geo):
    layout = _layout(tmp_path, write_variant_geo)
    bootstrap_asset_layers(layout, "prop", up_axis="z")

    for path in (layout.asset, layout.payload, layout.mat()):
        layer = Sdf.Layer.FindOrOpen(path)
        assert layer.pseudoRoot.GetInfo("metersPerUnit") == 0.01, path
        assert layer.pseudoRoot.GetInfo("upAxis") == "Y", path


def test_variant_sets_are_visible_and_selectable_unloaded(tmp_path, write_variant_geo):
    layout = _layout(tmp_path, write_variant_geo)
    bootstrap_asset_layers(layout, "prop")

    unloaded = Usd.Stage.Open(layout.asset, Usd.Stage.LoadNone)
    variant_sets = unloaded.GetPrimAtPath("/Asset").GetVariantSets()
    assert sorted(variant_sets.GetVariantSet("Model").GetVariantNames()) == ["Main", "damaged"]
    assert variant_sets.GetVariantSet("Look").GetVariantNames() == ["Main"]
    assert not unloaded.GetPrimAtPath("/Asset/geo")

    variant_sets.GetVariantSet("Model").SetVariantSelection("damaged")
    unloaded.Load("/Asset")
    assert unloaded.GetPrimAtPath("/Asset/geo/render/Asset_damaged")
    assert not unloaded.GetPrimAtPath("/Asset/geo/render/Asset_mesh")
    assert unloaded.GetPrimAtPath("/Asset/mtl")


def test_payload_look_keeps_materials_from_the_mat_file(tmp_path, write_variant_geo):
    layout = _layout(tmp_path, write_variant_geo, file_format="usda")
    bootstrap_asset_layers(layout, "prop")
    assert file_encoding(layout.mat()) == "usda"
    mat = Sdf.Layer.FindOrOpen(layout.mat())
    Sdf.PrimSpec(mat.GetPrimAtPath("/Asset/mtl"), "metal", Sdf.SpecifierDef, "Material")
    mat.Save()
    assert file_encoding(layout.mat()) == "usda", "saving must keep the encoding"

    stage = Usd.Stage.Open(layout.asset)
    assert [spec.layer for spec in stage.GetPrimAtPath("/Asset/mtl/metal").GetPrimStack()] == [mat]
    assert stage.GetPrimAtPath("/Asset/geo/render/Asset_mesh")


def test_maya_look_layers_reference_the_look_file(tmp_path, write_variant_geo):
    layout = _layout(tmp_path, write_variant_geo)
    assert bootstrap_asset_layers(layout, "prop", maya_look_layers=True) == []

    look = Sdf.Layer.FindOrOpen(layout.look())
    assert list(look.subLayerPaths) == ["../mat/Main.mat.usd"]
    assert [r.assetPath for r in look.GetPrimAtPath("/Asset").referenceList.prependedItems] == ["../geo/geo.usd"]
    payload = Sdf.Layer.FindOrOpen(layout.payload).ExportToString()
    assert "@./look/Main.look.usda@" in payload


def test_bootstrap_never_edits_existing_layers(tmp_path, write_variant_geo):
    layout = _layout(tmp_path, write_variant_geo)
    os.makedirs(os.path.dirname(layout.mat()))
    mat = Sdf.Layer.CreateAnonymous(".usda")
    mat.ImportFromString('#usda 1.0\ndef Scope "Asset"\n{\n}\n')
    mat.Export(layout.mat())
    bootstrap_asset_layers(layout, "prop")
    paths = (layout.mat(), layout.payload, layout.asset)
    before = {path: open(path, "rb").read() for path in paths}

    warnings = bootstrap_asset_layers(layout, "character")

    assert {path: open(path, "rb").read() for path in paths} == before
    assert any("Material layer root" in w for w in warnings)
    assert any("/_class_/character" in w for w in warnings)


def test_flat_geo_gets_no_model_variant_set(tmp_path, write_geo_layer):
    layout = AssetLayout.from_folder(str(tmp_path / "Asset"))
    os.makedirs(os.path.dirname(layout.geo))
    write_geo_layer(layout.geo)
    bootstrap_asset_layers(layout, "prop")

    asset = Sdf.Layer.FindOrOpen(layout.asset)
    root = asset.GetPrimAtPath("/Asset")
    assert list(root.variantSets.keys()) == ["Look"]


def test_bootstrap_without_geo_references_it(tmp_path):
    layout = AssetLayout.from_folder(str(tmp_path / "Asset"))

    assert bootstrap_asset_layers(layout, "prop", up_axis="z") == []

    geo = Sdf.Layer.FindOrOpen(layout.geo)
    geo_root = geo.GetPrimAtPath("/Asset")
    assert geo.defaultPrim == "Asset"
    assert geo_root.typeName == ""
    assert dict(geo_root.variantSelections) == {"Model": "Main"}
    variant = geo_root.variantSets["Model"].variants["Main"].primSpec
    assert variant.GetPrimAtPath("geo").typeName == "Scope"
    assert variant.GetPrimAtPath("geo/render").typeName == "Scope"
    assert not variant.GetPrimAtPath("geo/render").nameChildren
    before = open(layout.geo, "rb").read()
    bootstrap_asset_layers(layout, "prop")
    assert open(layout.geo, "rb").read() == before

    asset = Sdf.Layer.FindOrOpen(layout.asset)
    root = asset.GetPrimAtPath("/Asset")
    assert root.typeName == ""
    assert asset.pseudoRoot.GetInfo("upAxis") == "Z"
    assert UsdGeom.Tokens.metersPerUnit not in asset.pseudoRoot.ListInfoKeys()
    assert dict(root.variantSelections) == {"Model": "Main", "Look": "Main"}
    payload = Sdf.Layer.FindOrOpen(layout.payload)
    look_main = payload.GetPrimAtPath("/Asset").variantSets["Look"].variants["Main"].primSpec
    assert [r.assetPath for r in look_main.referenceList.prependedItems] == ["./mat/Main.mat.usd", "./geo/geo.usd"]


def test_bootstrap_set_writes_an_assembly(tmp_path):
    folder = str(tmp_path / "beach")

    path = bootstrap_set_layer(folder, "beach", up_axis="z")

    assert path == os.path.join(folder, "beach.usda")
    layer = Sdf.Layer.FindOrOpen(path)
    root = layer.GetPrimAtPath("/beach")
    assert layer.defaultPrim == "beach"
    assert root.kind == "assembly"
    assert root.typeName == ""
    assert not root.nameChildren
    assert not root.payloadList.prependedItems
    assert layer.pseudoRoot.GetInfo("upAxis") == "Z"
    before = open(path, "rb").read()
    assert bootstrap_set_layer(folder, "beach") == path
    assert open(path, "rb").read() == before
    assert UsdGeom.Tokens.extentsHint not in root.attributes
