# USD structure

Reference for the stage and the folders. Project, asset, sequence, and shot bootstrap follow this document. Point Asset Bootstrap at a folder inside `chars/`, `props/`, or `sets/`. For a prop or character it reads `mayaLookLayers` from the show template above that folder. Department layers are created empty. The show template defines `/World`; layout adds references under those groups.

Paths below are relative. Names are USD identifiers: letters, digits, `_`, not starting with a digit. Asset, model variant, and look names start with a capital letter. Asset Bootstrap and Geo Publisher take that name and the asset type; the folder is `chars/`, `props/`, or `sets/` under the show found from the Maya project. A sequence or shot name is the name of the folder you point at.

## Show folders

```
<project>/
  show.usda              show template. Weakest layer of every sequence.
  chars/<Name>/          character component.
  props/<Name>/          prop component.
  libraries/             empty. Not referenced.
  sets/<set>/            thin assembly, plus any component that exists only for that set.
  sequences/<seq>/       sequence root. Created empty by project bootstrap.
    <seq>/               sequence entry and its department layers.
    <shot>/              shot entry and its department layers.
```

`show.usda` is the show template. Sequence and shot entries append an ordered `base_layers` list after their departments. A sequence typically lists `show.usda`. A shot typically lists its sequence entry (`../<seq>/<seq>.usda`). A work scene at the shot root may be one of those base layers.

## Assets

A component is a published prop or character. `kind = component`. Other files reference the asset interface only, never geo, a look, or a mat file.

### Why this shape

- The interface is small and always loaded. Variant names, the variant selections, `extentsHint`, `assetInfo`, and the class inherits sit on it, above the payload, so a shot can switch model and look while the payload is unloaded.
- Heavy data sits behind one payload. Each `Look` variant on that payload references the mat file and then geo. The mat reference is stronger, so materials and bindings win over geo.
- A separate look file is a Maya-only outlier. It sublayers the mat file and references geo, so opening that one file makes the materials local prims in Maya. Project Bootstrap turns this on with `mayaLookLayers` in `show.usda` customLayerData. Missing file or missing key means no look files.
- `/_class_/<type>` and `/_class_/<Asset>` give a shot one inherit target per asset and one per type (`prop` or `character`). The asset inherit is prepended first, so it is stronger than the type inherit.

### Folder

```
chars/<Asset>/          or props/<Asset>/
  usd/
    <Asset>.usda                 interface. Always usda.
    payload.usda                 look switch. Always usda.
    geo/geo.usd                  geometry and model variants. Binary .usd.
    mat/<look>.mat.usd           that look's materials and bindings. Binary .usd.
    look/<look>.look.usda        only when mayaLookLayers is set. Always usda.
  <dcc>/                         Maya and other work files. Not referenced.
```

`Main` is the default model variant and the default look (`mat/Main.mat.usd`, and `look/Main.look.usda` when look files are on). Geo and mat use the `.usd` extension so the encoding can change without rewriting paths. Asset, payload, and look files stay `.usda`.

Bootstrap creates the missing interface layers and an empty `geo/geo.usd` (root plus an empty `Model` variant `Main`) before any meshes exist, and does not overwrite existing files. The payload and look reference that geo file. Publishing requires the asset interface, then overwrites geo, adds model variants that are new, and refreshes `extentsHint`. It does not delete variants that geo no longer has. Publish is refused when geo already has a `Model` variant and the Maya scene has no `Model_<name>` set for it, so a publish cannot drop a variant the file still has.

### Stage

```
def "Asset" (                          # chars/<Asset>/usd/<Asset>.usda or props/<Asset>/usd/<Asset>.usda
    kind = component
    assetInfo = { name, identifier = ./<Asset>.usda }
    inherits = [ /_class_/Asset, /_class_/prop ]    # or character
    payload = @./payload.usda@
    variants = { string Model = "Main"  string Look = "Main" }
) {
    variantSet "Model" { "Main" {} }   # empty copies; the real set is in geo
    variantSet "Look"  { "Main" {} }   # empty copy; the real set is in payload.usda
}

# payload.usda. A variant cannot own a sublayer, so the mat reference is listed first (stronger).
def "Asset" (
    variants = { string Look = "Main" }
) {
    variantSet "Look" {
        "Main" (
            references = [@./mat/Main.mat.usd@, @./geo/geo.usd@]
        ) {}
    }
}

# look/Main.look.usda, only when show.usda customLayerData mayaLookLayers = 1
# sublayers ./../mat/Main.mat.usd
def "Asset" (
    references = @./../geo/geo.usd@
) {}
# The payload variant then references this file instead of mat and geo.

# geo/geo.usd and mat/Main.mat.usd share this hierarchy
/<Asset>                 untyped def, defaultPrim. No xform ops. The reference site supplies the type.
    /geo                 Scope
        /render          Scope
            /<mesh>      meshes for one model variant
    /mtl                 Scope. Materials and bindings for that look. Mat layer only.
```

The asset root is an untyped `def` on the interface, the payload, geo, and every mat and look file. It does not carry a prim type or xform ops. The prim that references the asset decides the type: `Xform` where layout places it, `Scope` where it must not move. A type authored inside the asset would compose onto that prim, and an `Xform` there is a transform handle that can be saved into every reference.

Model variants come from Maya sets named `Model_<variant>`. The variant set on geo is `Model`. The variant set for looks is `Look`. Both selections are authored on the asset root.

In Maya the same hierarchy is `|<Asset>|geo|render|<meshes>`. The root has no `USD_typeName`. `geo` and `render` are `Scope`. Geo Publisher clears the type and xform ops Maya writes onto the exported root, because a Maya transform exports as `Xform`.

Asset types are `prop`, `character`, and `set`. A prop and a character are components. A character is the one that receives a unique shot cache and is not instanced. A repeated rigid prop is referenced `instanceable`. A set is an assembly and is bootstrapped on its own, below.

## Sets

A set is a thin assembly. Asset Bootstrap writes `sets/<set>/<set>.usda` and leaves an existing file untouched. It does not have a payload. The components it references already payload their own geometry, and a second payload on the assembly makes unloading unpredictable.

A piece of geometry that exists only for that set is a normal component folder inside the set folder. The assembly references that component's interface. If another set needs it, move it to `props/` or `chars/` and point both assemblies at that interface.

### Folder

```
sets/<set>/
  <set>.usda                           assembly interface. No payload.
  <OneOff>/<OneOff>/usd/<OneOff>.usda  optional component, same layout as any asset.
```

### Stage

Bootstrap writes only the assembly root. Group prims are added by hand.

```
def "beach" (                          # sets/beach/beach.usda
    kind = assembly
    defaultPrim = "beach"
) {
}
```

A group added later is a `Scope` with `kind = group`. Referenced components under it stay `kind = component`. Ancestors of a component are `group` or `assembly`.

```
def Scope "dressing" (kind = group) {
    def Xform "Chair" (
        references = @../../props/Chair/usd/Chair.usda@
        instanceable = true
    ) {}
    def Xform "Pier" (
        references = @./Pier/Pier/usd/Pier.usda@
    ) {}
}
```

## Sequences and shots

Department work is a sublayer, not a separate prim tree. The entry file holds stage metrics, `defaultPrim = "World"`, and the sublayer list. It has no prims. Department layers start empty.

Strongest to weakest:

```
light, fx, cfx, anim, layout
```

A later department overrides an earlier one by writing an `over` on the same prim path. Layout creates prims. Anim, cfx, fx, and light do not create a second copy of a character, prop, or set.

Bootstrap may write only some of those departments. `insert_department` later adds one `light`, `fx`, `cfx`, or `anim` layer to a sequence or shot entry. The file is `<name>_<department>.usda` beside that entry. Insert keeps the department prefix in the order above and leaves base layers after it. An existing department file is reused and not rewritten. Insert refuses a department already on the stack, a missing entry, departments out of that order, or a sublayer that is not a known department of this entry in the department prefix.

There is no `sets` department. A set used by the whole sequence is referenced from that sequence's layout layer. Shot layout references a set only when that shot is the only one that uses it.

Layout will later split into RLO (rough layout) and FLO (final layout). FLO is the stronger sublayer and overs the same prims RLO created, including the camera. Until that split, one `layout` layer owns both.

### Folder

```
sequences/<seq>/<seq>/
  <seq>.usda
  <seq>_light.usda               present when that department is created
  <seq>_fx.usda
  <seq>_cfx.usda
  <seq>_anim.usda
  <seq>_layout.usda
  <dcc>/                         work files for this sequence. Not referenced.

sequences/<seq>/<shot>/
  <shot>.usda
  <shot>_light.usda              present when that department is created
  <shot>_fx.usda
  <shot>_cfx.usda
  <shot>_anim.usda
  <shot>_layout.usda
  <shot>.<ext>                   optional work scene at the shot root. Not referenced.
  <dcc>/                         other work files for this shot. Not referenced.
```

Entry and department files are `.usda`. Project bootstrap leaves `sequences/` empty. Sequence bootstrap creates `sequences/<seq>/<seq>/`. Shot bootstrap writes directly into `sequences/<seq>/<shot>/`. A work scene may sit at the shot root beside the USD files.

`create_shot` defaults to five department layers. Callers may pass a shorter `departments` list, including `departments=()` when at least one base layer is given. `base_layers` is an ordered list appended after the departments. `base_layer` is a one-item alias for that list. Passing both is an error. New entries set `defaultPrim = "World"`. Existing entries and department layers stay as they are. Maya Sequence / Shot Bootstrap still requires at least one department and one base-layer field.

### Show template

`show.usda` is authored once, at the project root. It is not a department layer. Sequence and shot entry files may also set `upAxis` and `metersPerUnit`; those opinions are stronger and override the template for that entry.

```
# show.usda
(
    defaultPrim = "World"
    upAxis = "Y"
    metersPerUnit = 0.01
    startTimeCode = 1001
    endTimeCode = 1001
    timeCodesPerSecond = 24
    framesPerSecond = 24
)

def Scope "World" (kind = assembly) {
    def Scope "sets" (kind = group) {}
    def Scope "props" (kind = group) {}
    def Scope "characters" (kind = group) {}
    def Scope "cameras" (kind = group) {
        def Camera "cam" {}
    }
}

def Scope "Render" {
    def RenderSettings "Settings" {
        int2 resolution = (1920, 1080)
        float pixelAspectRatio = 1
        token[] includedPurposes = ["render"]
    }
}
```

`startTimeCode`, `endTimeCode`, `timeCodesPerSecond`, and `framesPerSecond` on the template are the project defaults. Sequence and shot entry files copy them onto their own root layer, because the stage range and rate come from the file that is opened. A later department can override that shot's range on the entry file. The Maya **Set Layer Time** shelf tool writes the same four fields onto a layer already open in the stage, or onto any USD file, so a shot entry or a custom layer can carry its own range. The template does not hold lights, asset references, or renderer-specific settings. Lighting authors those on the shot.

### Stage of the entry files

```
# sequences/s00/s00/s00.usda
(
    defaultPrim = "World"
    upAxis = "Y"
    metersPerUnit = 0.01
    startTimeCode = 1001
    endTimeCode = 1001
    timeCodesPerSecond = 24
    framesPerSecond = 24
    subLayers = [
        @./s00_light.usda@,
        @./s00_fx.usda@,
        @./s00_cfx.usda@,
        @./s00_anim.usda@,
        @./s00_layout.usda@,
        @../../../show.usda@,          # weakest: the show template
    ]
)

# sequences/s00/s00_01/s00_01.usda
(
    defaultPrim = "World"
    upAxis = "Y"
    metersPerUnit = 0.01
    startTimeCode = 1001
    endTimeCode = 1001
    timeCodesPerSecond = 24
    framesPerSecond = 24
    subLayers = [
        @./s00_01_light.usda@,
        @./s00_01_fx.usda@,
        @./s00_01_cfx.usda@,
        @./s00_01_anim.usda@,
        @./s00_01_layout.usda@,
        @../s00/s00.usda@,             # weakest: the sequence stack, including the show template
    ]
)
```

`metersPerUnit` on an entry file follows the Maya session that bootstrapped it. The frame range and rate are copied from `show.usda`. Open the entry file to see the shot. Do not open a department file as the scene.

### Prim hierarchy

`/World` is defined by the show template: a Scope (`kind = assembly`) so the world itself is not transformed. Layout does not create it. A shot that sublayers its sequence inherits `/World` and only adds opinions.

```
/World                         Scope, kind = assembly. Show template.
    /sets                      Scope, kind = group
        /beach                 reference to sets/beach/beach.usda. Sequence or shot layout.
    /props                     Scope, kind = group
        /heroMug               shot-only prop. Layout references the asset interface.
    /characters                Scope, kind = group
        /Hero                  reference to the character interface. Not instanceable.
    /cameras                   Scope, kind = group
        /cam                   Camera prim from the show template. Layout authors the framing.
/Render
    /Settings                  RenderSettings from the show template.
```

`/props` is only for props that are not inside the set. Props placed in the set stay inside the set reference (`/World/sets/beach/...`).

### Who writes which prim

| Prim | Created by | Later departments |
|---|---|---|
| `/World` and its empty groups, `/World/cameras/cam`, `/Render/Settings` | Show template. | `over` for a show-wide change, or a stronger entry-file override of stage metrics. |
| `/World/sets/<set>` | Sequence layout, when every shot shares it. Shot layout, when only this shot uses it. | `over` for a hide, a move, or a variant selection. |
| `/World/props/<Prop>` | Shot layout. `instanceable` when the prop is repeated and rigid. | `over` on that path. |
| `/World/characters/<Char>` | Shot layout, referencing the character interface. | Anim overlays the cache on this prim. |
| `/World/cameras/cam` transform and lens | Layout. | A stronger layout pass (later, FLO) overs this same camera. |

Anim does not reference the character again and does not parent it under an anim prim. The cache is a payload or value clip on `/World/characters/<Char>`, aimed at the rig and meshes that already exist inside the asset (`/<Char>/geo/...`). Cfx, fx, and light use that same path.

New fx geometry is its own payloaded component, referenced under a group, so the shot still opens with payloads unloaded.

### Camera

The show template defines `/World/cameras/cam`. Layout owns the framing: the transform, focal length, and clip planes, written as an `over` on that prim. Previs is a source for that work, not a second camera in the composed stage. A later layout pass overs the same prim.

A separate camera sublayer is unnecessary while one layout layer owns framing. Add one, stronger than layout and weaker than anim, only when a department other than layout must override the camera without editing the layout file.
