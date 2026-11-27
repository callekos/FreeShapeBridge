from pathlib import Path
from types import SimpleNamespace

import pytest

from freeshape.document import Document
from lib_gab import ToolError
from freeshape_bridge.tools import _inspect, _set_extrusion_depth

BRACKET = Path(__file__).resolve().parents[2] / "FreeShape/examples/bracket.fshape"


@pytest.fixture
def studio():
    doc = Document.load(BRACKET)
    window = SimpleNamespace(doc=doc, mode="idle")
    extrusion = next(feature for feature in doc.features if feature["type"] == "extrude")
    args = {"document_id": doc.uid, "feature_id": extrusion["id"], "depth_mm": 36}
    return window, args


def test_edit_rebuild_and_undo(studio):
    window, args = studio
    before = _inspect(window)
    assert before["parts"] and not before["errors"]
    changed = _set_extrusion_depth(window, args)
    assert not changed["errors"]
    assert changed["dirty"]
    assert window.doc.feature(args["feature_id"])["params"]["depth"] == 36
    window.doc.undo()
    assert _inspect(window)["features"] == before["features"]


@pytest.mark.parametrize("depth", [True, "12", -1, float("nan"), float("inf")])
def test_invalid_depth_does_not_mutate(studio, depth):
    window, args = studio
    before = _inspect(window)
    with pytest.raises(ToolError):
        _set_extrusion_depth(window, dict(args, depth_mm=depth))
    assert _inspect(window) == before


def test_document_and_ui_guards(studio):
    window, args = studio
    with pytest.raises(ToolError, match="active document changed"):
        _set_extrusion_depth(window, dict(args, document_id="another-document"))
    window.mode = "sketch"
    with pytest.raises(ToolError, match="current FreeShape edit"):
        _set_extrusion_depth(window, args)


def test_depth_edit_preserves_expression(studio):
    window, args = studio
    feature = window.doc.feature(args["feature_id"])
    feature["params"]["depth"] = "20 mm * 2"
    window.doc.rebuild()
    before = _inspect(window)
    with pytest.raises(ToolError, match="expression"):
        _set_extrusion_depth(window, args)
    assert _inspect(window) == before
