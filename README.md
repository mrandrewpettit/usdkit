# usdkit

USD asset authoring toolkit, packaged as a Maya module.

## Setup

Point `MAYA_MODULE_PATH` at this folder (the one containing `usdkit.mod`). Maya then adds `src/` to
`PYTHONPATH`, runs `maya/scripts/userSetup.py` and builds the **USDKit** shelf on startup.

With the DCC Launcher, in a client's `client.json`:

```json
{
  "additional_environment": {
    "MAYA_MODULE_PATH": "${TOOLS_DIR}/usdkit"
  }
}
```

## Asset layout

```
<asset folder>/
  usd/
    {name}.usda              asset interface: classes, kind, assetInfo, extentsHint,
                             empty model + look variant sets, payload to payload.usda
    payload.usda             look switch: each look variant references that look's mat, then geo
    geo/geo.usd              geometry; model variants from Maya Model_<variant> sets
    mat/{look}.mat.usd       that look's materials under /{name}/mtl, plus bindings
    look/{look}.look.usda    only with mayaLookLayers: sublayers the mat file, references geo
  <other DCC folders>/
```

Tools take the asset folder; every USD layer goes in its `usd/` folder, leaving room for other
DCCs' folders beside it.

The asset file has one top-level payload. Look variants live in `payload.usda`. Each references
that look's mat file and geo, mat stronger, so only the selected look's materials load. The asset
also carries empty copies of the `Model` and `Look` sets so both can be listed and switched
without loading anything; a model selection reaches the real set in geo through the payload and
reference. Units (`upAxis`, `metersPerUnit`) are copied from geo into every layer.

A look file (`look/{look}.look.usda`) is written only when the project template sets
`mayaLookLayers`. That file sublayers the mat file and references geo, so Maya can edit materials
as plain prims under `/{name}/mtl` (Outliner, Attribute Editor, LookdevX, "Assign New Material").
Without the flag, the Look Loader opens `payload.usda` and edits the mat file directly.

Asset, payload and look files are always `.usda`. Geo and mat use `.usd` (binary by default); the
Geo Publisher's format option switches their encoding to ASCII for debugging without changing
paths. A mat file keeps the encoding it was created with.

Asset Bootstrap creates the asset, payload, and Main look and mat files before geo exists, never
overwriting them. Publishing requires that interface, then rewrites geo. On an existing asset, publish only adds new model variants
(it warns about ones geo no longer has, without removing them) and refreshes `extentsHint`.

Project Bootstrap creates `chars/`, `props/`, `libraries/`, `sets/`, `sequences/`, and `show.usda`.
`sequences/` is left empty. `create_shot` writes an entry `.usda` that sublayers empty department
layers (default `light` → `fx` → `cfx` → `anim` → `layout`, strongest first) and then any base
layers. `departments=()` is allowed when at least one base layer is given. `base_layers` is an
ordered list appended after the departments; `base_layer` is a one-item alias, and passing both is
an error. New sequence and shot entries set `defaultPrim = "World"` and have no prims of their own.
Existing entries and department layers are left untouched. A sequence's layers go in
`sequences/<seq>/<seq>/` and typically sublayer `show.usda`. A shot's layers go in
`sequences/<seq>/<shot>/` and typically sublayer `../<seq>/<seq>.usda`. A work scene may sit at the
shot root beside those USD files. Stage `upAxis` and `metersPerUnit` on Maya-bootstrapped entry
files come from the current Maya session. Maya Sequence / Shot Bootstrap still requires at least
one department, one base-layer field, and the frame range from `show.usda`. After bootstrap,
`insert_department` can add one `light`, `fx`, `cfx`, or `anim` layer to an existing sequence or
shot entry. The new file is named beside that entry. Sublayers stay strongest first, and base
layers stay after the departments. An existing department file is inserted without rewriting its
contents. See `docs/usd-structure.md`.

Picking a model in Maya's variant menu on the look proxy writes the selection into the mat file
being edited; revert it before saving the look.

In Maya the asset lives under `|{name}|geo|render|<meshes>`. The root has no
`USD_typeName` (an untyped `def`); `geo` and `render` are `"Scope"`. Maya sets named
`Model_<variant>` define geo variants. The default variant in `Model` and `Look` is `Main`.

## Shelf

| Button | Does |
| --- | --- |
| Project | Project Bootstrap: `chars/`, `props/`, `libraries/`, `sets/`, `sequences/`, and `show.usda` |
| Asset | Asset Bootstrap: prop or character interface before geo is published, or a set assembly |
| Shot | Sequence / Shot Bootstrap: nested entry file + department sublayers, show template or sequence as the base |
| | separator |
| Hier | Create `|{name}|geo|render` around the selection: untyped root, Scope geo and render |
| Scope | Tag selected groups as USD Scope |
| | separator |
| Model | Put the selection in a `Model_<name>` set |
| Look | Add a look to the loaded asset (or a picked asset folder): new look and mat files and a `Look` variant |
| Geo | Geo Publisher window (geo only; Asset Bootstrap must already have written the interface) |
| | separator |
| Load | Load an asset's main look for editing: its mat file is the edit target, the look file is locked |
| | separator |
| Edit | Switch which of the asset's looks is being edited (asks to save or discard unsaved edits) |

## Package layout

```
src/usdkit/
  core/          naming, AssetLayout, file helpers - no Maya, no pxr
  usd/           layer authoring with pxr - no Maya
  hosts/maya/
    api/         plugin loading, undo, selection, hierarchy checks, USD export
    plugins/
      create/    asset hierarchy, USD Scope, model variant sets, looks
      publish/   publish_usd_asset
      load/      Look Loader
    tools/       Project / Asset / Shot Bootstrap, Geo Publisher, Edit Look windows
    shelf.py     USDKit shelf definition
    startup.py   called from userSetup.py
```

From code:

```python
from usdkit.core.asset import AssetLayout
from usdkit.hosts.maya.plugins.publish.publish_usd_asset import GeoExportOptions, publish_asset
from usdkit.usd.bootstrap import bootstrap_asset_layers
from usdkit.usd.shot import create_project, create_shot, insert_department

publish_asset("show/props/Chair", options=GeoExportOptions())
bootstrap_asset_layers(AssetLayout.from_folder("show/props/Chair"), "prop")

create_project("show")
create_shot("show/sequences/s00/s00", name="s00", departments=(), base_layers=["../../../show.usda"])
create_shot(
    "show/sequences/s00/s00_01",
    departments=("layout",),
    base_layers=["stage.usda", "../s00/s00.usda"],
)
create_shot("show/sequences/s00/s00_02", base_layer="../s00/s00.usda")
insert_department("show/sequences/s00/s00_01/s00_01.usda", "anim")
```

## Tests

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install usd-core pytest
.venv\Scripts\python -m pytest

# end-to-end in Maya
& "C:\Program Files\Autodesk\Maya2026\bin\mayapy.exe" tests\maya\run_maya_e2e.py
```
