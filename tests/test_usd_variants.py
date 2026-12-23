from pxr import Sdf, Usd

from usdkit.usd.layers import untype_roots
from usdkit.usd.variants import assemble_variants


def test_assemble_variants(tmp_path, write_geo_layer):
    main = write_geo_layer(tmp_path / "main.usda", mesh="sphere")
    damaged = write_geo_layer(tmp_path / "damaged.usda", mesh="cube")
    out = str(tmp_path / "geo.usda")

    assemble_variants([("damaged", damaged), ("main", main)], "model", "main", out)

    layer = Sdf.Layer.FindOrOpen(out)
    root = layer.GetPrimAtPath("/Asset")
    assert layer.defaultPrim == "Asset"
    assert root.typeName == ""
    assert root.kind == "component"
    assert not root.nameChildren, "hierarchy must only live inside the variants"

    stage = Usd.Stage.Open(out)
    variant_set = stage.GetPrimAtPath("/Asset").GetVariantSets().GetVariantSet("model")
    assert sorted(variant_set.GetVariantNames()) == ["damaged", "main"]
    assert variant_set.GetVariantSelection() == "main"
    assert [p.GetName() for p in stage.GetPrimAtPath("/Asset/geo/render").GetChildren()] == ["sphere"]
    variant_set.SetVariantSelection("damaged")
    assert [p.GetName() for p in stage.GetPrimAtPath("/Asset/geo/render").GetChildren()] == ["cube"]


def test_untype_roots_drops_type_and_xform_ops(tmp_path):
    path = str(tmp_path / "geo.usda")
    layer = Sdf.Layer.CreateAnonymous(".usda")
    layer.ImportFromString(
        """#usda 1.0
        def Xform "Asset" {
            double3 xformOp:translate = (1, 2, 3)
            uniform token[] xformOpOrder = ["xformOp:translate"]
        }
        """
    )
    layer.Export(path)

    untype_roots(path)

    layer = Sdf.Layer.FindOrOpen(path)
    root = layer.GetPrimAtPath("/Asset")
    assert root.typeName == ""
    assert [prop.name for prop in root.properties] == []
