import os

import pytest
from pxr import Sdf

from usdkit.usd.shot import create_shot, insert_department


def _sublayers(entry_path):
    layer = Sdf.Layer.FindOrOpen(entry_path)
    return list(layer.subLayerPaths)


def test_insert_anim_on_layout_shot_keeps_usdkit_order(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00_01"),
        departments=("layout",),
        base_layer="../s00/s00.usda",
    )

    layer_path = insert_department(paths["shot"], "anim")

    assert layer_path.endswith(os.path.join("s00_01", "s00_01_anim.usda"))
    assert os.path.isfile(layer_path)
    assert _sublayers(paths["shot"]) == [
        "./s00_01_anim.usda",
        "./s00_01_layout.usda",
        "../s00/s00.usda",
    ]
    anim = Sdf.Layer.FindOrOpen(layer_path)
    assert not anim.rootPrims


def test_insert_light_lands_stronger_than_existing_departments(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00_01"),
        departments=("anim", "layout"),
        base_layer="../s00/s00.usda",
    )

    insert_department(paths["shot"], "light")

    assert _sublayers(paths["shot"]) == [
        "./s00_01_light.usda",
        "./s00_01_anim.usda",
        "./s00_01_layout.usda",
        "../s00/s00.usda",
    ]


def test_insert_reuses_existing_department_file_without_rewriting(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00_01"),
        departments=("layout",),
        base_layer="../s00/s00.usda",
    )
    existing = os.path.join(str(tmp_path / "s00_01"), "s00_01_fx.usda")
    layer = Sdf.Layer.CreateNew(existing)
    layer.documentation = "keep me"
    layer.Save()
    before = open(existing, "rb").read()

    returned = insert_department(paths["shot"], "fx")

    assert os.path.normpath(returned) == os.path.normpath(existing)
    assert open(existing, "rb").read() == before
    kept = Sdf.Layer.FindOrOpen(existing)
    assert kept.documentation == "keep me"
    assert _sublayers(paths["shot"]) == [
        "./s00_01_fx.usda",
        "./s00_01_layout.usda",
        "../s00/s00.usda",
    ]


def _write_entry(path, sublayers):
    layer = Sdf.Layer.CreateNew(str(path))
    layer.subLayerPaths = list(sublayers)
    layer.Save()
    return str(path)


def test_insert_on_sequence_entry_keeps_base_layer_after_departments(tmp_path):
    sequence = create_shot(
        str(tmp_path / "s00"),
        name="s00",
        departments=(),
        base_layers=["../../../show.usda"],
    )

    insert_department(sequence["shot"], "cfx")
    insert_department(sequence["shot"], "light")

    assert os.path.isfile(tmp_path / "s00" / "s00_cfx.usda")
    assert os.path.isfile(tmp_path / "s00" / "s00_light.usda")
    assert _sublayers(sequence["shot"]) == [
        "./s00_light.usda",
        "./s00_cfx.usda",
        "../../../show.usda",
    ]


def test_insert_refuses_department_already_on_the_stack(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00_01"),
        departments=("anim", "layout"),
        base_layer="../s00/s00.usda",
    )
    before_entry = open(paths["shot"], "rb").read()
    before_anim = open(paths["anim"], "rb").read()

    with pytest.raises(ValueError):
        insert_department(paths["shot"], "anim")

    assert open(paths["shot"], "rb").read() == before_entry
    assert open(paths["anim"], "rb").read() == before_anim
    assert _sublayers(paths["shot"]) == [
        "./s00_01_anim.usda",
        "./s00_01_layout.usda",
        "../s00/s00.usda",
    ]


def test_insert_refuses_missing_entry(tmp_path):
    missing = str(tmp_path / "s00_01" / "s00_01.usda")

    with pytest.raises(ValueError):
        insert_department(missing, "anim")

    assert not os.path.exists(missing)
    assert not os.path.exists(str(tmp_path / "s00_01" / "s00_01_anim.usda"))


def test_insert_refuses_out_of_order_departments(tmp_path):
    shot_dir = tmp_path / "s00_01"
    shot_dir.mkdir()
    entry = _write_entry(
        shot_dir / "s00_01.usda",
        ["./s00_01_layout.usda", "./s00_01_anim.usda", "../s00/s00.usda"],
    )
    before = open(entry, "rb").read()

    with pytest.raises(ValueError):
        insert_department(entry, "fx")

    assert open(entry, "rb").read() == before
    assert not os.path.exists(shot_dir / "s00_01_fx.usda")
    assert _sublayers(entry) == [
        "./s00_01_layout.usda",
        "./s00_01_anim.usda",
        "../s00/s00.usda",
    ]


def test_insert_refuses_unknown_extra_sublayer(tmp_path):
    shot_dir = tmp_path / "s00_01"
    shot_dir.mkdir()
    entry = _write_entry(
        shot_dir / "s00_01.usda",
        ["./s00_01_anim.usda", "./extra.usda", "./s00_01_layout.usda", "../s00/s00.usda"],
    )
    before = open(entry, "rb").read()

    with pytest.raises(ValueError):
        insert_department(entry, "fx")

    assert open(entry, "rb").read() == before
    assert not os.path.exists(shot_dir / "s00_01_fx.usda")
    assert _sublayers(entry) == [
        "./s00_01_anim.usda",
        "./extra.usda",
        "./s00_01_layout.usda",
        "../s00/s00.usda",
    ]


def test_insert_allows_base_layer_named_like_entry_prefix(tmp_path):
    sequence = create_shot(
        str(tmp_path / "s00"),
        name="s00",
        departments=(),
        base_layers=["s00_base.usda"],
    )

    insert_department(sequence["shot"], "anim")

    assert os.path.isfile(tmp_path / "s00" / "s00_anim.usda")
    assert _sublayers(sequence["shot"]) == [
        "./s00_anim.usda",
        "s00_base.usda",
    ]


def test_insert_keeps_multiple_base_layers_after_departments(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00_01"),
        departments=("layout",),
        base_layers=["stage.usda", "../s00/s00.usda"],
    )

    insert_department(paths["shot"], "light")

    assert _sublayers(paths["shot"]) == [
        "./s00_01_light.usda",
        "./s00_01_layout.usda",
        "stage.usda",
        "../s00/s00.usda",
    ]


def test_insert_refuses_layout_and_unknown_department(tmp_path):
    sequence_dir = tmp_path / "s00"
    sequence_dir.mkdir()
    entry = _write_entry(sequence_dir / "s00.usda", ["../../../show.usda"])
    before = open(entry, "rb").read()

    with pytest.raises(ValueError):
        insert_department(entry, "layout")
    with pytest.raises(ValueError):
        insert_department(entry, "sets")

    assert open(entry, "rb").read() == before
    assert not os.path.exists(sequence_dir / "s00_layout.usda")
    assert not os.path.exists(sequence_dir / "s00_sets.usda")
    assert _sublayers(entry) == ["../../../show.usda"]


def test_insert_places_fx_and_cfx_in_usdkit_order(tmp_path):
    paths = create_shot(
        str(tmp_path / "s00_01"),
        departments=("layout",),
        base_layer="../s00/s00.usda",
    )

    insert_department(paths["shot"], "cfx")
    insert_department(paths["shot"], "fx")
    insert_department(paths["shot"], "anim")
    insert_department(paths["shot"], "light")

    assert _sublayers(paths["shot"]) == [
        "./s00_01_light.usda",
        "./s00_01_fx.usda",
        "./s00_01_cfx.usda",
        "./s00_01_anim.usda",
        "./s00_01_layout.usda",
        "../s00/s00.usda",
    ]
