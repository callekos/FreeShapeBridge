"""Select sheet-metal edges and publish flat patterns and stock layouts."""

from hashlib import sha256
import json

import numpy as np

from freeshape import features as F, kernel as K, nesting, sheetmetal as SM
from lib_gab import ToolError

from .files import publish_new, workspace_file


def _sheet(doc, part_id):
    if not isinstance(part_id, str) or part_id not in doc.state.sheet or part_id not in doc.state.parts:
        raise ToolError("Select a sheet metal part.")
    return doc.state.parts[part_id], doc.state.sheet[part_id]


def describe(doc, part_id):
    part, model = _sheet(doc, part_id)
    return {"part_id": part_id, "thickness_mm": model.thickness, "bend_count": len(model.bends),
            "bounds_mm": [bound.tolist() for bound in K.bbox(part.shape)]}


def _edges(doc, part_id):
    part, model = _sheet(doc, part_id)
    segment_ends = [
        (SM.apply(panel["fold"], (*start, z)), SM.apply(panel["fold"], (*end, z)))
        for panel in model.panels for start, end, _ in model.panel_edges(panel)
        for z in (0.0, model.thickness)
    ]

    def coincides(a, b):
        return np.allclose(a, b, rtol=0, atol=1e-6)

    for edge in K.edges(part.shape):
        info = K.edge_info(edge)
        if "p0" not in info or "p1" not in info:
            continue
        start, end = info["p0"], info["p1"]
        matches = sum((coincides(start, a) and coincides(end, b)) or
                      (coincides(start, b) and coincides(end, a)) for a, b in segment_ends)
        if matches != 1:
            continue
        edge_id = sha256(json.dumps([part_id, info], sort_keys=True).encode()).hexdigest()
        yield edge_id, edge, [start, end]


def list_edges(doc, part_id):
    return {"part_id": part_id, "edges": [{"edge_id": edge_id, "endpoints_mm": points}
                                         for edge_id, _, points in _edges(doc, part_id)]}


def flange_reference(doc, part_id, edge_id):
    selected = [edge for candidate, edge, _ in _edges(doc, part_id) if candidate == edge_id]
    if len(selected) != 1:
        raise ToolError("The edge changed or is ambiguous. List the sheet edges again.")
    part, _ = _sheet(doc, part_id)
    return F.make_ref(part.id, selected[0], "edge", part.shape)


def _flat(doc, part_id):
    part, model = _sheet(doc, part_id)
    try:
        pattern = SM.flat_pattern(part.shape, model)
    except K.KernelError as error:
        raise ToolError(str(error)) from None
    vertices = K.vertex_points(pattern.face)
    normal = pattern.M_base[:3, 2]
    origin = pattern.M_base[:3, 3]
    if not len(vertices) or not np.allclose((vertices - origin) @ normal, 0, rtol=0, atol=1e-6):
        raise ToolError("FreeShape did not produce a planar flat pattern.")
    return part, pattern


def export_flat(doc, part_id, filename):
    path = workspace_file(filename, {".dxf"})
    part, pattern = _flat(doc, part_id)
    faces = K.faces(pattern.face)
    area = sum(float(K.face_info(face)["area"]) for face in faces)
    publish_new(path, lambda temporary: SM.flat_dxf(pattern, str(temporary), name=part.name))
    return {"filename": path.name, "bend_count": len(pattern.bend_lines),
            "flat_area_mm2": area, "face_count": len(faces)}


def nest(doc, part_id, quantity, width_mm, height_mm, spacing_mm, margin_mm, filename):
    if type(quantity) is not int or not 1 <= quantity <= 100:
        raise ToolError("Choose an integer quantity between 1 and 100.")
    if any(type(value) not in (int, float) or not 0 <= value <= 1e9
           for value in (width_mm, height_mm, spacing_mm, margin_mm)) or not (width_mm and height_mm):
        raise ToolError("Stock width and height must be positive. Spacing and margin must be nonnegative.")
    path = workspace_file(filename, {".dxf"})
    part, pattern = _flat(doc, part_id)
    if len(K.faces(pattern.face)) != 1:
        raise ToolError("Nesting requires a single continuous flat pattern.")
    try:
        item = nesting.part_from_flat(pattern, part.name)
        layout = nesting.nest([item], [quantity], width_mm, height_mm,
                              spacing=spacing_mm, margin=margin_mm)
    except (ValueError, K.KernelError) as error:
        raise ToolError(str(error)) from None
    if layout.count != quantity:
        raise ToolError("FreeShape could not place all requested copies.")
    publish_new(path, lambda temporary: nesting.export_dxf(layout, str(temporary)))
    return {"filename": path.name, "sheet_count": len(layout.sheets), "placement_count": layout.count}
