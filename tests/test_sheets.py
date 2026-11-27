from types import SimpleNamespace

import numpy as np
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
import pytest

from lib_gab import ToolError
from freeshape_bridge import sheets


def test_flat_export_refuses_nonplanar_kernel_result(tmp_path, monkeypatch):
    monkeypatch.setenv("FREESHAPE_BRIDGE_DIRECTORY", str(tmp_path))
    shape = BRepPrimAPI_MakeBox(20.0, 10.0, 8.0).Shape()
    doc = SimpleNamespace(state=SimpleNamespace(
        parts={"p": SimpleNamespace(name="Test", shape=shape)}, sheet={"p": object()},
    ))
    result = sheets.SM.FlatPattern(shape, [], np.eye(4), 1)
    monkeypatch.setattr(sheets.SM, "flat_pattern", lambda shape, model: result)
    with pytest.raises(ToolError, match="planar"):
        sheets.export_flat(doc, "p", "invalid.dxf")
    assert not (tmp_path / "invalid.dxf").exists()
