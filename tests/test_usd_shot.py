import os

import pytest
from pxr import Sdf, Usd, UsdGeom

from usdkit.core.shot import ShotLayout, default_base_layer, sequence_layers_dir
from usdkit.usd.shot import create_project, create_shot


def test_shot_layout_paths(tmp_path):
    layout = ShotLayout.from_folder(str(tmp_path / "s00_01"))
    assert layout.name == "s00_01"
    assert layout.shot.endswith(os.path.join("s00_01", "s00_01.usda"))
    assert layout.department("anim").endswith(os.path.join("s00_01", "s00_01_anim.usda"))
    assert set(layout.as_dict()) == {"shot", "light", "fx", "cfx", "anim", "layout"}


def test_create_shot_stacks_empty_departments(tmp_path):
    shot_dir = str(tmp_path / "s00_01")

    paths = create_shot(shot_dir)

    assert paths["shot"].endswith("s00_01.usda")
    shot = Sdf.Layer.FindOrOpen(paths["shot"])
    assert list(shot.subLayerPaths) == [
        "./s00_01_light.usda",
        "./s00_01_fx.usda",
        "./s00_01_cfx.usda",
        "./s00_01_anim.usda",
        "./s00_01_layout.usda",
    ]
    assert shot.pseudoRoot.GetInfo("upAxis") == "Y"
    assert shot.pseudoRoot.GetInfo("metersPerUnit") == 0.01
    assert shot.pseudoRoot.GetInfo("startTimeCode") == 1001
    assert shot.pseudoRoot.GetInfo("endTimeCode") == 1001
    assert shot.pseudoRoot.GetInfo("timeCodesPerSecond") == 24
    assert shot.pseudoRoot.GetInfo("framesPerSecond") == 24
    assert not shot.rootPrims

    for key in ("light", "fx", "cfx", "anim", "layout"):
        layer = Sdf.Layer.FindOrOpen(paths[key])
        assert not layer.rootPrims
        assert not layer.pseudoRoot.HasInfo("startTimeCode")

    stage = Usd.Stage.Open(paths["shot"])
    assert UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.y
    assert UsdGeom.GetStageMetersPerUnit(stage) == 0.01
    assert stage.GetLayerStack(includeSessionLayers=False)[0].identifier == shot.identifier


def test_create_shot_with_base_layer(tmp_path):
    sequence = create_shot(str(tmp_path / "s00"), name="s00")
    shot = create_shot(str(tmp_path / "s00_01"), base_layer="../s00/s00.usda")

    shot_layer = Sdf.Layer.FindOrOpen(shot["shot"])
    assert list(shot_layer.subLayerPaths)[-1] == "../s00/s00.usda"
    assert os.path.isfile(sequence["shot"])


def test_create_shot_never_edits_existing_layers(tmp_path):
    paths = create_shot(str(tmp_path / "s00_01"))
    shot = Sdf.Layer.FindOrOpen(paths["shot"])
    shot.documentation = "keep me"
    shot.Save()
    before = {path: open(path, "rb").read() for path in paths.values()}

    create_shot(str(tmp_path / "s00_01"), base_layer="../ignored.usda")

    assert {path: open(path, "rb").read() for path in paths.values()} == before
    assert "ignored" not in Sdf.Layer.FindOrOpen(paths["shot"]).subLayerPaths


def test_create_shot_leaves_an_existing_entry_without_default_prim(tmp_path):
    from usdkit.usd.layers import anonymous_layer, export_layer

    shot_dir = tmp_path / "s00_01"
    shot_dir.mkdir()
    entry = shot_dir / "s00_01.usda"
    export_layer(anonymous_layer(), str(entry))
    before = entry.read_bytes()

    create_shot(str(shot_dir), departments=("layout",), base_layer="../s00/s00.usda")

    assert entry.read_bytes() == before
    assert Sdf.Layer.FindOrOpen(str(entry)).defaultPrim == ""
    assert (shot_dir / "s00_01_layout.usda").is_file()


def test_create_project_writes_show_template_once(tmp_path):
    project = tmp_path / "show"
    paths = create_project(str(project))

    for name in ("chars", "props", "libraries", "sets", "sequences"):
        assert os.path.isdir(paths[name])
        assert os.listdir(paths[name]) == []
    show = Sdf.Layer.FindOrOpen(paths["show"])
    assert show.defaultPrim == "World"
    assert show.pseudoRoot.GetInfo("upAxis") == "Y"
    assert show.pseudoRoot.GetInfo("metersPerUnit") == 0.01
    assert show.pseudoRoot.GetInfo("startTimeCode") == 1001
    assert show.pseudoRoot.GetInfo("endTimeCode") == 1001
    assert show.pseudoRoot.GetInfo("timeCodesPerSecond") == 24
    assert show.pseudoRoot.GetInfo("framesPerSecond") == 24
    world = show.GetPrimAtPath("/World")
    assert world.typeName == "Scope"
    assert world.kind == "assembly"
    for name in ("sets", "props", "characters", "cameras"):
        group = show.GetPrimAtPath(f"/World/{name}")
        assert group.typeName == "Scope"
        assert group.kind == "group"
    assert show.GetPrimAtPath("/World/cameras/cam").typeName == "Camera"
    settings = show.GetPrimAtPath("/Render/Settings")
    assert settings.typeName == "RenderSettings"
    assert list(settings.attributes["resolution"].default) == [1920, 1080]
    assert settings.attributes["pixelAspectRatio"].default == 1
    assert list(settings.attributes["includedPurposes"].default) == ["render"]
    assert dict(show.customLayerData)["mayaLookLayers"] is False

    show.documentation = "keep me"
    show.Save()
    create_project(str(project))
    assert Sdf.Layer.FindOrOpen(paths["show"]).documentation == "keep me"


def test_project_time_metadata_reads_show_template(tmp_path):
    from usdkit.core.constants import SHOW_END_TIME, SHOW_FPS, SHOW_START_TIME
    from usdkit.usd.shot import project_time_metadata

    project = tmp_path / "show"
    create_project(str(project))
    metadata = project_time_metadata(str(project / "props"))
    assert metadata == {
        "startTimeCode": 1001,
        "endTimeCode": 1001,
        "timeCodesPerSecond": 24,
        "framesPerSecond": 24,
    }
    missing = project_time_metadata(str(tmp_path / "elsewhere"))
    assert missing == {
        "startTimeCode": SHOW_START_TIME,
        "endTimeCode": SHOW_END_TIME,
        "timeCodesPerSecond": SHOW_FPS,
        "framesPerSecond": SHOW_FPS,
    }


def test_create_project_records_maya_look_layers(tmp_path):
    from usdkit.usd.shot import project_maya_look_layers

    project = tmp_path / "show"
    create_project(str(project), maya_look_layers=True)
    assert project_maya_look_layers(str(project / "props")) is True
    assert project_maya_look_layers(str(tmp_path / "elsewhere")) is False


def test_sequence_and_shot_use_the_show_template(tmp_path):
    project = tmp_path / "show"
    create_project(str(project))
    sequence_root = project / "sequences" / "s00"
    assert default_base_layer(str(sequence_root), "sequence") == "../../../show.usda"

    sequence = create_shot(str(sequence_layers_dir(str(sequence_root))), name="s00", base_layer="../../../show.usda")
    assert sequence["shot"].endswith(os.path.join("s00", "s00", "s00.usda"))
    sequence_layer = Sdf.Layer.FindOrOpen(sequence["shot"])
    assert list(sequence_layer.subLayerPaths)[-1] == "../../../show.usda"

    shot_dir = project / "sequences" / "s00" / "s00_01"
    assert default_base_layer(str(shot_dir), "shot") == "../s00/s00.usda"
    shot = create_shot(str(shot_dir), base_layer="../s00/s00.usda")
    stage = Usd.Stage.Open(shot["shot"])
    assert stage.GetPrimAtPath("/World").GetTypeName() == "Scope"
    assert stage.GetPrimAtPath("/World/cameras/cam").GetTypeName() == "Camera"
    assert stage.GetPrimAtPath("/Render/Settings").GetTypeName() == "RenderSettings"


def test_default_base_layer_missing_targets(tmp_path):
    assert default_base_layer(str(tmp_path / "sequences" / "s00"), "sequence") is None
    assert default_base_layer(str(tmp_path / "sequences" / "s00" / "s00_01"), "shot") is None


def test_set_time_metadata_on_open_layer(tmp_path):
    from usdkit.usd.layers import anonymous_layer, export_layer, set_time_metadata

    path = str(tmp_path / "custom.usda")
    export_layer(anonymous_layer(), path)
    layer = Sdf.Layer.FindOrOpen(path)
    set_time_metadata(layer, 1001, 1100, 24)
    assert layer.Save()

    saved = Sdf.Layer.FindOrOpen(path)
    assert saved.pseudoRoot.GetInfo("startTimeCode") == 1001
    assert saved.pseudoRoot.GetInfo("endTimeCode") == 1100
    assert saved.pseudoRoot.GetInfo("timeCodesPerSecond") == 24
    assert saved.pseudoRoot.GetInfo("framesPerSecond") == 24

    stage = Usd.Stage.Open(path)
    assert stage.GetStartTimeCode() == 1001
    assert stage.GetEndTimeCode() == 1100


def test_create_shot_custom_departments(tmp_path):
    paths = create_shot(str(tmp_path / "s00"), departments=("fx", "layout"))
    shot = Sdf.Layer.FindOrOpen(paths["shot"])
    assert list(shot.subLayerPaths) == ["./s00_fx.usda", "./s00_layout.usda"]
    assert set(paths) == {"shot", "fx", "layout"}


def test_create_shot_with_no_departments_and_a_base_layer(tmp_path):
    paths = create_shot(str(tmp_path / "s00"), name="s00", departments=(), base_layer="../../../show.usda")

    assert set(paths) == {"shot"}
    assert os.listdir(tmp_path / "s00") == ["s00.usda"]
    shot = Sdf.Layer.FindOrOpen(paths["shot"])
    assert list(shot.subLayerPaths) == ["../../../show.usda"]
    assert not shot.rootPrims


def test_create_shot_empty_departments_without_base_layers_is_an_error(tmp_path):
    with pytest.raises(ValueError):
        create_shot(str(tmp_path / "s00"), departments=())
    with pytest.raises(ValueError):
        create_shot(str(tmp_path / "s00"), departments=(), base_layers=[])
    assert not (tmp_path / "s00").exists()


def test_create_shot_with_no_departments_and_base_layers(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00"),
        name="s00",
        departments=(),
        base_layers=["../../../show.usda"],
    )

    assert set(paths) == {"shot"}
    shot = Sdf.Layer.FindOrOpen(paths["shot"])
    assert list(shot.subLayerPaths) == ["../../../show.usda"]


def test_create_shot_appends_base_layers_in_order(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00_01"),
        departments=("layout",),
        base_layers=["stage.usda", "../s00/s00.usda"],
    )

    shot = Sdf.Layer.FindOrOpen(paths["shot"])
    assert list(shot.subLayerPaths) == [
        "./s00_01_layout.usda",
        "stage.usda",
        "../s00/s00.usda",
    ]


def test_create_shot_base_layer_is_a_one_item_alias(tmp_path):
    aliased = create_shot(str(tmp_path / "aliased"), departments=("layout",), base_layer="../s00/s00.usda")
    listed = create_shot(str(tmp_path / "listed"), departments=("layout",), base_layers=["../s00/s00.usda"])

    assert list(Sdf.Layer.FindOrOpen(aliased["shot"]).subLayerPaths) == [
        "./aliased_layout.usda",
        "../s00/s00.usda",
    ]
    assert list(Sdf.Layer.FindOrOpen(listed["shot"]).subLayerPaths) == [
        "./listed_layout.usda",
        "../s00/s00.usda",
    ]


def test_create_shot_rejects_base_layer_and_base_layers_together(tmp_path):
    with pytest.raises(ValueError):
        create_shot(
            str(tmp_path / "s00_01"),
            departments=("layout",),
            base_layer="../s00/s00.usda",
            base_layers=["stage.usda"],
        )
    assert not (tmp_path / "s00_01").exists()


def test_create_shot_sets_default_prim_world_on_new_entries(tmp_path):
    sequence = create_shot(str(tmp_path / "s00"), name="s00", departments=(), base_layer="../../../show.usda")
    shot = create_shot(str(tmp_path / "s00_01"), departments=("layout",), base_layers=["../s00/s00.usda"])
    default = create_shot(str(tmp_path / "s00_02"))

    assert Sdf.Layer.FindOrOpen(sequence["shot"]).defaultPrim == "World"
    assert Sdf.Layer.FindOrOpen(shot["shot"]).defaultPrim == "World"
    assert Sdf.Layer.FindOrOpen(default["shot"]).defaultPrim == "World"
    assert not Sdf.Layer.FindOrOpen(sequence["shot"]).rootPrims
    assert Sdf.Layer.FindOrOpen(shot["layout"]).defaultPrim == ""
    for key in ("light", "fx", "cfx", "anim", "layout"):
        assert Sdf.Layer.FindOrOpen(default[key]).defaultPrim == ""
