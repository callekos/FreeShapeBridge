from pathlib import Path
import pytest

from freeshape.document import Document
from lib_gab import ToolError
from freeshape_bridge.appearance import inspect, reset_part_color, set_part_color


BRACKET = Path(__file__).resolve().parents[2] / "FreeShape/examples/bracket.fshape"


@pytest.fixture
def part_studio():
    doc = Document.load(BRACKET)
    part_id = next(iter(doc.state.parts))
    return doc, part_id, tuple(doc.state.parts[part_id].color)


def test_set_part_color_is_visible_persistent_and_undoable(part_studio):
    doc, part_id, _ = part_studio
    result = set_part_color(doc, part_id, "#E84B72")
    assert result["parts"][0]["color_hex"] == "#E84B72"
    assert doc.part_overrides[part_id]["color"] == pytest.approx([232 / 255, 75 / 255, 114 / 255])
    assert doc.dirty
    doc.undo()
    assert inspect(doc)["parts"][0]["color_hex"] != "#E84B72"


def test_reset_part_color_restores_source_color(part_studio):
    doc, part_id, original = part_studio
    set_part_color(doc, part_id, [1, 0, 0])
    reset_part_color(doc, part_id)
    assert tuple(doc.state.parts[part_id].color) == pytest.approx(original)
    assert "color" not in doc.part_overrides.get(part_id, {})


@pytest.mark.parametrize("color", ["red", "#12345", [1, 0], [1, 0, 2], [True, 0, 0]])
def test_invalid_color_does_not_change_part(part_studio, color):
    doc, part_id, _ = part_studio
    before = doc._snapshot()
    with pytest.raises(ToolError):
        set_part_color(doc, part_id, color)
    assert doc._snapshot() == before


def test_unknown_part_is_rejected(part_studio):
    doc, _, _ = part_studio
    with pytest.raises(ToolError, match="current part ID"):
        set_part_color(doc, "missing", "#ff0000")


def test_reset_requires_color_override(part_studio):
    doc, part_id, _ = part_studio
    with pytest.raises(ToolError, match="no colour override"):
        reset_part_color(doc, part_id)
