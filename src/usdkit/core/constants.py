"""Names and options shared by every usdkit host."""

FORMATS = ("usda", "usdc")
# Geo and mat layers hold the heavy data: binary by default, ASCII only to debug. They use the .usd
# extension, so switching encoding never changes the paths that point at them
DATA_FORMAT = "usdc"
DATA_EXT = "usd"
# Asset, payload and look layers only wire files together: always readable
INTERFACE_FORMAT = "usda"
ASSET_TYPES = ("prop", "character", "set")
# Show folder for each asset type. The asset folder inside it is the asset name.
ASSET_TYPE_DIRS = {"prop": "props", "character": "chars", "set": "sets"}

# Parent class prim; asset type and asset name classes live underneath it, unprefixed
CLASS_PREFIX = "_class_"
# Scope under the asset root holding a look's materials, where MayaUSD creates new ones
MATERIALS_SCOPE = "mtl"
# Folder inside the asset folder holding every USD layer, beside other DCCs' folders
USD_DIR = "usd"

# Asset hierarchy below the root prim, e.g. /{name}/geo/render/<meshes>
GEO_GROUP = "geo"
RENDER_GROUP = "render"

# Asset root is an untyped def. The prim that references it supplies Xform or Scope.
# geo / render / mtl are Scope.
ROOT_PRIM_TYPE = ""
SCOPE_PRIM_TYPE = "Scope"
USD_TYPE_ATTR = "USD_typeName"

GEO_VARIANT_SET = "Model"
GEO_VARIANT = "Main"
SHADING_VARIANT_SET = "Look"
SHADING_VARIANT = "Main"
# Maya object sets named {GEO_VARIANT_SET}_<variant> define the geo variants of an asset
GEO_VARIANT_SET_PREFIX = f"{GEO_VARIANT_SET}_"

# Shot entry file sublayers these strongest → weakest (light overrides fx, ..., layout is the base)
SHOT_DEPARTMENTS = ("light", "fx", "cfx", "anim", "layout")

# Project root created by create_project. sequences/ is left empty.
SHOW_FILE = "show.usda"
# show.usda customLayerData. When set, asset bootstrap writes a look file per material variant.
MAYA_LOOK_LAYERS = "mayaLookLayers"
PROJECT_DIRS = ("chars", "props", "libraries", "sets", "sequences")
SHOW_FPS = 24.0
SHOW_START_TIME = 1001.0
SHOW_END_TIME = 1001.0
SHOW_RESOLUTION = (1920, 1080)
