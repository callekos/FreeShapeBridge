"""Part Studio tools. Call these on FreeShape's main thread."""

from copy import deepcopy
from math import isfinite

from PySide6.QtWidgets import QApplication

from freeshape.document import Document
from lib_gab import Tool, ToolError


def _schema(**properties):
    return {"type": "object", "properties": properties, "required": list(properties),
            "additionalProperties": False}


def _document(window):
    doc = window.doc
    if not isinstance(doc, Document):
        raise ToolError("Open a Part Studio in FreeShape.")
    return doc


def _inspect(window):
    doc = _document(window)
    return {
        "document_id": doc.uid,
        "name": doc.name,
        "dirty": doc.dirty,
        "features": [
            {"id": feature["id"], "name": feature["name"], "type": feature["type"],
             "suppressed": feature.get("suppressed", False),
             "depth_mm": feature["params"].get("depth", 10) if feature["type"] == "extrude" else None}
            for feature in doc.features
        ],
        "parts": [{"id": part.id, "name": part.name} for part in doc.state.parts.values()],
        "errors": dict(doc.errors),
    }


def _set_extrusion_depth(window, args):
    doc = _document(window)
    if set(args) != {"document_id", "feature_id", "depth_mm"}:
        raise ToolError("Provide document_id, feature_id, and depth_mm.")
    if doc.uid != args["document_id"]:
        raise ToolError("The active document changed. Inspect it again.")
    if window.mode != "idle" or QApplication.activeModalWidget() is not None:
        raise ToolError("Finish the current FreeShape edit first.")
    depth = args["depth_mm"]
    if type(depth) not in (float, int) or not 0 < depth <= 1e9 or not isfinite(depth):
        raise ToolError("Depth must be greater than zero and at most 1e9 mm.")
    index = doc.feature_index(args["feature_id"])
    if index is None or not 0 <= index < doc.active_count():
        raise ToolError("Select an active extrusion.")
    feature = deepcopy(doc.features[index])
    params = feature["params"]
    effective = doc._configured(feature, doc._config_row())
    if (feature["type"] != "extrude" or effective.get("suppressed")
            or params.get("end", "blind") not in {"blind", "symmetric"}):
        raise ToolError("Select an active, unsuppressed blind or symmetric extrusion.")
    if isinstance(params.get("depth"), str):
        raise ToolError("This extrusion depth uses an expression. Edit the expression in FreeShape.")
    params["depth"] = depth
    doc.replace_feature(feature)
    return _inspect(window)


def register_tools(server, window, dispatch):
    def inspect(args):
        if args:
            raise ToolError("This tool takes no arguments.")
        return dispatch(lambda: _inspect(window))

    server.register_tool(Tool(
        "document/inspect", "Inspect the active Part Studio, its features, parts, and rebuild errors.",
        _schema(), inspect,
    ))
    server.register_tool(Tool(
        "feature/set_extrusion_depth",
        "Set the depth of an existing blind or symmetric extrusion in mm. Returns the model and any rebuild errors.",
        _schema(document_id={"type": "string"}, feature_id={"type": "string"},
                depth_mm={"type": "number", "exclusiveMinimum": 0, "maximum": 1e9}),
        lambda args: dispatch(lambda: _set_extrusion_depth(window, args)),
    ))
