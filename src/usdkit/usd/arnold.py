"""Arnold primvars on exported meshes."""

from __future__ import annotations

from collections.abc import Mapping

from pxr import Sdf, Tf, Usd, UsdGeom

from ..core.log import get_logger

log = get_logger(__name__)

# Arnold mesh parameter -> USD value type of its primvars:arnold:<param>
SUBDIV_PARAMS = {
    "subdiv_iterations": Sdf.ValueTypeNames.UChar,
    "subdiv_adaptive_metric": Sdf.ValueTypeNames.String,
    "subdiv_adaptive_error": Sdf.ValueTypeNames.Float,
}


def find_mesh_for_dag_path(stage: Usd.Stage, dag_path: str) -> Usd.Prim | None:
    """Find the USD mesh prim exported for a DCC transform path like "|asset|geo|render|mesh".

    Exporters merge transform + shape into one prim named after the transform with invalid
    characters (e.g. namespace ':') replaced, but the hierarchy above it can differ depending on
    export settings, so fall back to matching the longest trailing part of the path.
    """
    parts = [Tf.MakeValidIdentifier(part) for part in dag_path.split("|") if part]
    prim = stage.GetPrimAtPath("/" + "/".join(parts))
    if prim and prim.IsA(UsdGeom.Mesh):
        return prim

    best, best_len = None, 0
    for candidate in stage.Traverse():
        if not candidate.IsA(UsdGeom.Mesh):
            continue
        names = str(candidate.GetPath()).strip("/").split("/")
        matched = 0
        while matched < min(len(names), len(parts)) and names[-1 - matched] == parts[-1 - matched]:
            matched += 1
        if matched > best_len:
            best, best_len = candidate, matched
    return best


def write_subdiv_primvars(file_path: str, values_by_dag_path: Mapping[str, Mapping[str, object]]) -> list[str]:
    """Author constant primvars:arnold:subdiv_* on the meshes of a layer and save it.

    Args:
        file_path: Layer to edit in place (a temp export, not a shared file)
        values_by_dag_path: {DCC transform path: {arnold param: value}}, params from SUBDIV_PARAMS

    Returns:
        DCC paths that had no matching mesh in the layer
    """
    # The layer may still be cached from an earlier export in this session
    layer = Sdf.Layer.FindOrOpen(file_path)
    layer.Reload()
    stage = Usd.Stage.Open(layer)
    missing = []
    for dag_path, values in values_by_dag_path.items():
        prim = find_mesh_for_dag_path(stage, dag_path)
        if not prim:
            missing.append(dag_path)
            continue
        primvars = UsdGeom.PrimvarsAPI(prim)
        for param, value in values.items():
            primvars.CreatePrimvar(f"arnold:{param}", SUBDIV_PARAMS[param], UsdGeom.Tokens.constant).Set(value)
        log.info("Arnold data on %s: %s", prim.GetPath(), dict(values))
    stage.GetRootLayer().Save()
    return missing
