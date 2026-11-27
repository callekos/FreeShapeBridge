import ezdxf
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
import pytest

from freeshape.drawing import DrawingDoc
from lib_gab import ToolError
from freeshape_bridge import drawings


@pytest.fixture
def drawing(tmp_path, monkeypatch):
    monkeypatch.setenv("FREESHAPE_BRIDGE_DIRECTORY", str(tmp_path))
    shape = BRepPrimAPI_MakeBox(20.0, 10.0, 8.0).Shape()
    doc = DrawingDoc()
    doc.source = {"kind": "studio"}
    doc.resolver = lambda source: shape
    doc.refresh(notify=False)
    view = drawings.add_base_view(doc, "Top", 100, 100, drawings._revision(doc))
    drawings.dimension_span(doc, view["view_id"], "horizontal", drawings._revision(doc))
    return doc


def test_dxf_rejects_lost_dimension(drawing, tmp_path):
    drawing.annots[0]["a"]["lost"] = True
    with pytest.raises(ToolError, match="lost"):
        drawings.write_dxf(drawing, "lost.dxf", drawings._revision(drawing))
    assert not (tmp_path / "lost.dxf").exists()


def test_dxf_rejects_fallback_without_editable_dimension(drawing, tmp_path, monkeypatch):
    def fallback(doc, path):
        file = ezdxf.new()
        file.modelspace().add_line((0, 0), (20, 0), dxfattribs={"layer": "VISIBLE"})
        file.saveas(path)

    monkeypatch.setattr(drawings, "export_dxf", fallback)
    with pytest.raises(ToolError, match="editable"):
        drawings.write_dxf(drawing, "fallback.dxf", drawings._revision(drawing))
    assert not (tmp_path / "fallback.dxf").exists()
