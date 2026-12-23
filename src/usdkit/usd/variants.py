"""Combining separately exported layers into variants."""

from __future__ import annotations

from collections.abc import Sequence

from pxr import Sdf

from ..core.log import get_logger
from .layers import export_layer

log = get_logger(__name__)


def assemble_variants(
    variant_files: Sequence[tuple[str, str]],
    variant_set: str,
    default_variant: str,
    file_path: str,
    file_format: str | None = None,
) -> None:
    """Combine per-variant exports into one layer with a variant set on each root prim.

    Args:
        variant_files: [(variant name, exported layer path)]; the first layer also provides the
            layer metadata and root prim specs
        variant_set: Variant set authored on the root prims
        default_variant: Variant selection authored on the root prims
        file_path: Destination of the combined layer, written once
        file_format: Encoding ("usda" / "usdc") when file_path is a .usd file
    """
    if not variant_files:
        raise ValueError("No variants to assemble")

    layer = Sdf.Layer.CreateAnonymous()
    layer.TransferContent(Sdf.Layer.OpenAsAnonymous(variant_files[0][1]))
    # The root prims only keep their own metadata; all hierarchy below them comes from variants
    removal = Sdf.BatchNamespaceEdit()
    for root in layer.rootPrims:
        for child in root.nameChildren:
            removal.Add(child.path, Sdf.Path.emptyPath)
    if not layer.Apply(removal):
        raise RuntimeError("Could not clear the root prims before adding the variants")

    for variant_name, variant_path in variant_files:
        source = Sdf.Layer.OpenAsAnonymous(variant_path)
        for source_root in source.rootPrims:
            root = layer.GetPrimAtPath(source_root.path)
            if not root:
                raise RuntimeError(
                    f"Variant {variant_name} has root prim {source_root.path}, which the first variant doesn't"
                )
            variant_set_spec = root.variantSets.get(variant_set) or Sdf.VariantSetSpec(root, variant_set)
            variant_spec = Sdf.VariantSpec(variant_set_spec, variant_name)
            for child in source_root.nameChildren:
                if not Sdf.CopySpec(source, child.path, layer, variant_spec.primSpec.path.AppendChild(child.name)):
                    raise RuntimeError(f"Could not copy {child.path} into variant {variant_set}={variant_name}")
        log.info("Authored variant %s=%s", variant_set, variant_name)

    for root in layer.rootPrims:
        if variant_set in root.variantSets:
            root.variantSetNameList.prependedItems.append(variant_set)
            root.variantSelections[variant_set] = default_variant
    export_layer(layer, file_path, file_format)
