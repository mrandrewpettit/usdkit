import pytest

GEO_LAYER = """#usda 1.0
(
    defaultPrim = "{name}"
    metersPerUnit = 0.01
    upAxis = "Y"
)
def "{name}" (
    kind = "component"
)
{{
    def Scope "geo"
    {{
        def Scope "render"
        {{
            def Mesh "{mesh}"
            {{
                int[] faceVertexCounts = [3]
                float3[] extent = [(-1, 0, -1), (1, 2, 1)]
            }}
        }}
    }}
}}
"""


@pytest.fixture
def write_geo_layer():
    """Write a minimal exporter-like geo layer: /{name}/geo/render/{mesh}, centimeters, Y up."""
    from pxr import Sdf

    def write(path, name="Asset", mesh="Asset_mesh"):
        layer = Sdf.Layer.CreateAnonymous(".usda")
        layer.ImportFromString(GEO_LAYER.format(name=name, mesh=mesh))
        layer.Export(str(path))
        return str(path)

    return write


@pytest.fixture
def write_variant_geo(tmp_path, write_geo_layer):
    """Write a geo layer with model variants Main (Asset_mesh) and damaged (Asset_damaged), default Main."""
    from usdkit.core.constants import GEO_VARIANT, GEO_VARIANT_SET
    from usdkit.usd.variants import assemble_variants

    def write(path, models=(GEO_VARIANT, "damaged")):
        variant_files = []
        for model in models:
            mesh = "Asset_mesh" if model == GEO_VARIANT else f"Asset_{model}"
            variant_files.append((model, write_geo_layer(tmp_path / f"_{model}.usda", mesh=mesh)))
        assemble_variants(variant_files, GEO_VARIANT_SET, GEO_VARIANT, str(path))
        return str(path)

    return write
