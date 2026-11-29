"""Create linked drawings and publish exact DXF views."""

from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

import ezdxf

from freeshape import kernel as K
from freeshape.drawing import DIRECTIONS, DrawingDoc, export_dxf
from lib_gab import ToolError

from .files import linked_path, publish_new, studio_link_lookup, supports_guarded_open, workspace_file, workspace_guard

ORIENTATIONS = ("Front", "Top", "Right")


def active(window):
    if not isinstance(window.doc, DrawingDoc):
        raise ToolError("Open a Drawing in FreeShape.")
    return window.doc


def _revision(doc):
    if not hasattr(doc, "_bridge_session"):
        doc._bridge_session = uuid4().hex
    return sha256(f"{doc._bridge_session}:{id(doc.shape)}:{doc._snapshot()}".encode()).hexdigest()


def describe(window):
    doc = active(window)
    return {
        "document_id": doc.uid, "name": doc.name, "revision": _revision(doc),
        "dirty": doc.dirty, "error": doc.error,
        "filename": Path(doc.path).name if doc.path else None,
        "views": [{"id": view["id"], "type": view["type"]} for view in doc.views],
        "dimensions": [{"id": annot["id"], "view_id": annot["view"],
                        "measurement_mm": float(geometry[2])}
                       for annot in doc.annots if (geometry := doc.dim_geometry(annot)) is not None],
    }


def create(window, filename, part_id):
    path = workspace_file(filename, {".fshape"})
    studio = window.studio_by_uid(None, str(path), load=True)
    if studio is None or not isinstance(part_id, str) or part_id not in studio.state.parts:
        raise ToolError("Select a current part ID from the linked Part Studio.")
    if window.studio_by_uid(studio.uid, str(path), load=True) is not studio:
        raise ToolError("Close the other open copy of this Part Studio before linking the drawing.")
    doc = DrawingDoc()
    doc.name = studio.state.parts[part_id].name
    doc.title["title"] = doc.name
    doc.source = {"kind": "studio", "uid": studio.uid, "part": part_id,
                  "path": str(path), "studio_name": studio.name}
    config = studio.active_config()
    if config:
        doc.source["config"] = config
    doc.resolver = window._resolve_drawing_source
    doc.refresh(notify=False)
    _require_model(doc)
    doc.dirty = True
    window._open_in_tab(doc)
    return describe(window)


def _require_model(doc):
    if doc.shape is None or doc.error:
        raise ToolError("Resolve the linked model before using the drawing tools.")


def _require_current(doc, revision):
    doc.refresh(notify=False)
    if _revision(doc) != revision:
        raise ToolError("The drawing or linked part changed. Inspect it again.")
    _require_model(doc)


def add_base_view(doc, orientation, paper_x_mm, paper_y_mm, revision):
    _require_current(doc, revision)
    if orientation not in ORIENTATIONS:
        raise ToolError("Choose Front, Top, or Right.")
    x0, y0, x1, y1 = doc.drawing_area()
    if (type(paper_x_mm) not in (int, float) or type(paper_y_mm) not in (int, float)
            or not (x0 <= paper_x_mm <= x1 and y0 <= paper_y_mm <= y1)):
        raise ToolError("Place the view centre inside the drawing area.")
    view = doc.add_view(*DIRECTIONS[orientation], (paper_x_mm, paper_y_mm))
    return {"view_id": view["id"]}


def dimension_span(doc, view_id, axis, revision):
    _require_current(doc, revision)
    view = doc.view(view_id)
    if view is None or view["type"] != "base":
        raise ToolError("Select a base view in the drawing.")
    if axis not in ("horizontal", "vertical"):
        raise ToolError("Choose horizontal or vertical.")
    index = 0 if axis == "horizontal" else 1
    points = [point for point in doc.snap_points(view) if point[0] == "vertex"]
    if len(points) < 2:
        raise ToolError("The view needs at least two model vertices to measure a span.")
    first = min(points, key=lambda point: (point[2][index], point[2][1 - index]))
    last = max(points, key=lambda point: (point[2][index], -point[2][1 - index]))

    def endpoint(point):
        return {"kind": "vertex", "p": point[1].tolist(), **point[3]}

    lo_x, lo_y, hi_x, hi_y = doc.view_box(view)
    position = [(lo_x + hi_x) / 2, lo_y - 8] if index == 0 else [lo_x - 8, (lo_y + hi_y) / 2]
    annotation = {"type": "lin", "view": view_id, "a": endpoint(first), "b": endpoint(last),
                  "orient": "h" if index == 0 else "v", "pos": [float(value) for value in position]}
    value = float(doc.dim_geometry(annotation)[2])
    if value <= 1e-8:
        raise ToolError("The selected span has zero length.")
    annotation = doc.add_annot(annotation)
    return {"dimension_id": annotation["id"], "measurement_mm": value}


def write_dxf(doc, filename, revision):
    _require_current(doc, revision)
    path = workspace_file(filename, {".dxf"})
    if not doc.views:
        raise ToolError("Add at least one view before exporting.")
    dimensions = [annot for annot in doc.annots if doc.dim_geometry(annot) is not None]
    if any(isinstance(annot.get(key), dict) and annot[key].get("lost")
           for annot in dimensions for key in ("a", "b", "b2")):
        raise ToolError("Reattach lost dimension endpoints before exporting.")
    for view in doc.views:
        shape = doc.view_shape(view)
        curves = K.hlr_cached(shape, view["d"], view["up"])
        if curves is None:
            curves = K.hlr_project(shape, view["d"], view["up"])
        if not curves.get("visible"):
            raise ToolError(f"Could not project visible geometry for view {view['id']}.")
    doc.changed(notify=False)
    def write(temporary):
        try:
            export_dxf(doc, str(temporary))
            entities = ezdxf.readfile(temporary).modelspace()
        except ezdxf.DXFError as error:
            raise ToolError(f"FreeShape could not create a valid DXF: {error}") from None
        if len(entities.query('DIMENSION[layer=="DIM"]')) != len(dimensions):
            raise ToolError("FreeShape could not export all dimensions as editable DXF dimensions.")
        if not any(entity.dxf.layer == "VISIBLE" for entity in entities):
            raise ToolError("The exported DXF has no visible model geometry.")

    publish_new(path, write)
    return {"filename": path.name}

def open_file(window, filename, *, host=None):
    path = workspace_file(filename, {".fdwg"})
    for doc in host.documents() if host else window.docs.values():
        if doc.path and Path(doc.path).resolve() == path:
            if host:
                host.activate(doc)
            else:
                window.tabs.setCurrentIndex(window._tab_index(doc))
            return describe(window)
    try:
        with path.open() as stream:
            data = json.load(stream)
        source = data.get("source") or {}
        if source.get("kind") != "studio":
            raise ToolError("Open a drawing linked to a Part Studio in the bridge directory.")
        if supports_guarded_open(host) and ("path" in source or "relpath" in source):
            linked_path(source, path, ".fshape")
            host.open(path, allow=workspace_guard(path.parent))
            return describe(window)
        lookup = studio_link_lookup(path)
        canonical = linked_path(source, path, ".fshape", studio_lookup=lookup)
        studio = window.studio_by_uid(None, str(canonical), load=True)
        if studio is None:
            raise ToolError("The linked Part Studio could not be opened.")
        if window.studio_by_uid(studio.uid, str(canonical), load=True) is not studio:
            raise ToolError("Close the other open copy of the linked Part Studio.")
        source.update(path=str(canonical), relpath=canonical.name, uid=studio.uid)
        doc = DrawingDoc.from_dict(data, str(path), resolver=window._resolve_drawing_source)
    except ToolError:
        raise
    except (OSError, ValueError, KeyError, RuntimeError, K.KernelError) as error:
        raise ToolError(f"Could not open the drawing: {error}") from None
    _require_model(doc)
    window._open_in_tab(doc)
    return describe(window)


def save_new(window, doc, filename, revision):
    _require_current(doc, revision)
    if doc.path:
        raise ToolError("This drawing already has a backing file.")
    target = workspace_file(filename, {".fdwg"})
    canonical = linked_path({"path": doc.source.get("path")}, target, ".fshape")
    studio = window.studio_by_uid(None, str(canonical), load=True)
    if not canonical.is_file() or studio is None or studio.dirty:
        raise ToolError("Save the linked Part Studio before saving this drawing.")

    def write(temporary):
        doc.path = str(target)
        try:
            payload = doc.to_json()
        finally:
            doc.path = None
        temporary.write_text(payload, encoding="utf-8")

    publish_new(target, write)
    doc.path = str(target)
    doc.dirty = False
    doc.notify()
    return {"filename": target.name}
