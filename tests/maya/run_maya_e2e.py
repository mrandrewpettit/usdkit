"""End-to-end publish test in a standalone Maya session.

    "C:/Program Files/Autodesk/Maya2026/bin/mayapy.exe" tests/maya/run_maya_e2e.py

Builds an asset with two geo variant sets, publishes it (with Arnold data when MtoA loads) into a
temp folder, and checks the composed stage and that the scene was restored.
"""

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))

import maya.standalone  # noqa: E402

maya.standalone.initialize()

import maya.cmds as cmds  # noqa: E402

from usdkit.core import log  # noqa: E402
from usdkit.hosts.maya.plugins.create.create_asset_hierarchy import create_asset_hierarchy  # noqa: E402
from usdkit.hosts.maya.plugins.create.create_geo_variant import create_geo_variant_set  # noqa: E402
from usdkit.hosts.maya.plugins.publish.publish_usd_asset import GeoExportOptions, publish_asset  # noqa: E402


def main() -> int:
    log.configure()
    try:
        cmds.loadPlugin("mtoa", quiet=True)
        arnold = True
    except RuntimeError:
        arnold = False

    sphere = cmds.polySphere(name="E2E_sphere")[0]
    cube = cmds.polyCube(name="E2E_cube")[0]
    root = create_asset_hierarchy("E2E", [sphere, cube])
    render = "|E2E|geo|render"
    create_geo_variant_set("Main", [f"{render}|E2E_sphere"])
    create_geo_variant_set("damaged", [f"{render}|E2E_cube"])
    if arnold:
        cmds.setAttr(f"{render}|E2E_sphere|E2E_sphereShape.aiSubdivIterations", 3)
    cmds.select(clear=True)
    faces_before = cmds.polyEvaluate(f"{render}|E2E_sphere", face=True)

    asset_dir = os.path.join(tempfile.mkdtemp(), "E2E")
    from pxr import Sdf, Usd, UsdGeom

    from usdkit.core.asset import AssetLayout, file_encoding
    from usdkit.usd.bootstrap import bootstrap_asset_layers

    layout = AssetLayout.from_folder(asset_dir)
    assert bootstrap_asset_layers(layout, "character") == []
    paths = publish_asset(asset_dir, options=GeoExportOptions(export_arnold_subdiv=arnold))
    assert paths, "publish failed"
    assert root == "|E2E"
    paths = layout.as_dict()
    assert file_encoding(paths["geo"]) == "usdc" and file_encoding(paths["mat"]) == "usdc", paths
    geo_layer = Sdf.Layer.OpenAsAnonymous(paths["geo"])
    for key in ("geo", "mat", "payload", "asset"):
        layer = Sdf.Layer.OpenAsAnonymous(paths[key])
        assert layer.GetPrimAtPath("/E2E").typeName == "", f"{key} root is typed"
        for info in ("upAxis", "metersPerUnit"):
            assert layer.pseudoRoot.GetInfo(info) == geo_layer.pseudoRoot.GetInfo(info), (key, info)
    payload_layer = Sdf.Layer.OpenAsAnonymous(paths["payload"])
    look_main = payload_layer.GetPrimAtPath("/E2E").variantSets["Look"].variants["Main"].primSpec
    assert [r.assetPath for r in look_main.referenceList.prependedItems] == ["./mat/Main.mat.usd", "./geo/geo.usd"]
    asset_layer = Sdf.Layer.OpenAsAnonymous(paths["asset"])
    asset_payloads = asset_layer.GetPrimAtPath("/E2E").payloadList.prependedItems
    assert [p.assetPath for p in asset_payloads] == ["./payload.usda"], asset_payloads

    unloaded = Usd.Stage.Open(paths["asset"], Usd.Stage.LoadNone)
    unloaded_prim = unloaded.GetPrimAtPath("/E2E")
    assert unloaded_prim.GetVariantSets().GetNames() == ["Model", "Look"]
    assert unloaded_prim.GetAssetInfo()["name"] == "E2E"
    extents = UsdGeom.ModelAPI(unloaded_prim).GetExtentsHint()
    assert extents and len(extents) == 2, extents

    stage = Usd.Stage.Open(paths["asset"])
    prim = stage.GetPrimAtPath("/E2E")
    assert prim.GetTypeName() == "", prim.GetTypeName()
    assert stage.GetPrimAtPath("/E2E/geo").GetTypeName() == "Scope"
    assert stage.GetPrimAtPath("/E2E/mtl").GetTypeName() == "Scope"
    assert Usd.ModelAPI(prim).GetKind() == "component"
    assert stage.GetPrimAtPath("/_class_/character") and stage.GetPrimAtPath("/_class_/E2E")
    variant_set = prim.GetVariantSets().GetVariantSet("Model")
    assert sorted(variant_set.GetVariantNames()) == ["Main", "damaged"]
    assert variant_set.GetVariantSelection() == "Main"
    sphere_prim = stage.GetPrimAtPath("/E2E/geo/render/E2E_sphere")
    assert sphere_prim, "main variant has no sphere"
    exported_faces = len(UsdGeom.Mesh(sphere_prim).GetFaceVertexCountsAttr().Get())
    assert exported_faces == faces_before, (exported_faces, faces_before)
    if arnold:
        primvar = UsdGeom.PrimvarsAPI(sphere_prim).GetPrimvar("arnold:subdiv_iterations")
        assert primvar and primvar.Get() == 3, primvar
    variant_set.SetVariantSelection("damaged")
    assert stage.GetPrimAtPath("/E2E/geo/render/E2E_cube")
    assert stage.GetPrimAtPath("/E2E/mtl"), "Main look's materials scope missing"

    assert cmds.polyEvaluate(f"{render}|E2E_sphere", face=True) == faces_before, "scene mesh changed"
    assert not cmds.ls(selection=True), "selection not restored"

    from usdkit.usd.interface import add_look, look_names

    assert add_look(layout, "chrome")
    assert look_names(layout.asset) == ["Main", "chrome"]

    mat_before = open(layout.mat(), "rb").read()
    ascii_paths = publish_asset(asset_dir, file_format="usda")
    assert ascii_paths == paths, "switching encoding must not change any path"
    assert file_encoding(paths["geo"]) == "usda"
    assert file_encoding(paths["mat"]) == "usdc", "an existing mat layer keeps its encoding"
    assert open(layout.mat(), "rb").read() == mat_before
    # Same .usd path rewritten as ASCII; Reload picks it up. Stage.Open reuses the earlier stage,
    # which still has model=damaged from the checks above.
    geo = Sdf.Layer.Find(paths["geo"].replace("\\", "/"))
    if geo:
        geo.Reload(force=True)
    stage = Usd.Stage.Open(paths["asset"])
    stage.GetPrimAtPath("/E2E").GetVariantSets().GetVariantSet("Model").SetVariantSelection("Main")
    assert stage.GetPrimAtPath("/E2E/geo/render/E2E_sphere"), "ascii geo not picked up"
    print(f"E2E OK (arnold={arnold}): {paths['asset']}")
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except AssertionError as e:
        print(f"E2E FAILED: {e}")
        code = 1
    sys.stdout.flush()
    # maya.standalone.uninitialize() can crash on exit; the result is already printed
    os._exit(code)
