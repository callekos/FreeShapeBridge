"""Exercise the production app and GABS MCP client in isolated directories."""

import json
import os
from pathlib import Path
from queue import Queue
import shutil
import subprocess
import sys
from threading import Thread

import pytest


@pytest.mark.skipif(not os.environ.get("FREESHAPE_TEST_GABS"), reason="requires a GABS binary")
def test_gabs_launch_and_edit(tmp_path):
    root = Path(__file__).resolve().parents[1]
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    shutil.copy(root / "src/freeshape_bridge/plugin/freeshape_gabs.py", plugins)
    studio = tmp_path / "bracket.fshape"
    shutil.copy(root.parent / "FreeShape/examples/bracket.fshape", studio)
    # QSettings uses native preferences on macOS unless its format is overridden.
    # Apply the test override before running FreeShape's normal entry point.
    settings = tmp_path / "freeshape.ini"
    launcher = tmp_path / "launch.py"
    launcher.write_text(
        "import sys\n"
        "from PySide6 import QtCore\n"
        "from PySide6.QtCore import QSettings\n"
        "from PySide6.QtWidgets import QApplication\n"
        "from freeshape.__main__ import main\n"
        "from freeshape.ui.mainwindow import MainWindow\n"
        "open_any = MainWindow.open_any\n"
        "def open_startup_document(window, path):\n"
        "    QApplication.processEvents()\n"
        "    assert getattr(window, '_freeshape_gabs_bridge', None) is None\n"
        "    return open_any(window, path)\n"
        "MainWindow.open_any = open_startup_document\n"
        "settings = sys.argv.pop(1)\n"
        "QtCore.QSettings = lambda *_: QSettings(settings, QSettings.Format.IniFormat)\n"
        "main()\n"
    )
    config = {
        "version": "1.0",
        "games": {"freeshape": {
            "id": "freeshape", "name": "FreeShape bridge test", "launchMode": "DirectPath",
            "target": sys.executable, "args": [str(launcher), str(settings), str(studio)],
            "workingDir": str(tmp_path),
            "env": {
                "FREESHAPE_PLUGINS": str(plugins),
                "FREESHAPE_BRIDGE_DIRECTORY": str(tmp_path),
                "FREESHAPE_GABS_AUTOSTART": "1",
                "FREESHAPE_NO_RECOVERY": "1",
                "FREESHAPE_NO_SPLASH": "1",
                "FREESHAPE_AUTOSAVE_DIR": str(tmp_path / "autosave"),
                "QT_QPA_PLATFORM": "offscreen",
            },
            "unsetEnv": ["FREESHAPE_NO_PLUGINS"],
        }},
    }
    config_dir = tmp_path / "gabs"
    config_dir.mkdir()
    (config_dir / "config.json").write_text(json.dumps(config))
    responses = Queue()
    serial = 0
    with (tmp_path / "gabs.log").open("w") as log, subprocess.Popen(
        [os.environ["FREESHAPE_TEST_GABS"], "--configDir", str(config_dir),
         "--log-level", "error", "server", "stdio"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, text=True,
    ) as gabs:
        def read():
            for line in gabs.stdout:
                responses.put(json.loads(line))
            responses.put(None)

        Thread(target=read, daemon=True).start()

        def send(method, params, request_id=None):
            message = {"jsonrpc": "2.0", "method": method, "params": params}
            if request_id is not None:
                message["id"] = request_id
            gabs.stdin.write(json.dumps(message) + "\n")
            gabs.stdin.flush()

        def rpc(method, params):
            nonlocal serial
            serial += 1
            send(method, params, serial)
            while True:
                response = responses.get(timeout=30)
                assert response is not None, (tmp_path / "gabs.log").read_text()
                if response.get("id") == serial:
                    assert "error" not in response, response
                    return response["result"]

        def tool(name, /, **kwargs):
            result = rpc("tools/call", {"name": name, "arguments": kwargs})
            assert not result.get("isError"), result
            return result.get("structuredContent") or json.loads(result["content"][0]["text"])

        try:
            rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                               "clientInfo": {"name": "FreeShapeBridge test", "version": "1"}})
            send("notifications/initialized", {})
            start = tool("games_start", gameId="freeshape", timeout=15)
            names = tool("games_tool_names", gameId="freeshape")
            assert "freeshape_document_inspect" in json.dumps(names), (start, names)
            view = tool("freeshape_document_inspect")
            assert view["parts"] and not view["errors"]
            updated = tool("freeshape_feature_set_extrusion_depth", document_id=view["document_id"],
                           feature_id="F2", depth_mm=36)
            assert not updated["errors"]
            assert next(f for f in updated["features"] if f["id"] == "F2")["depth_mm"] == 36
            document_id = view["document_id"]
            rectangle = tool("freeshape_sketch_add_rectangle", document_id=document_id,
                             plane="Top", width_mm=20, height_mm=10)
            assert rectangle["degrees_of_freedom"] == 0
            assert rectangle["regions"][0]["area_mm2"] == pytest.approx(200)
            variable = tool("freeshape_feature_add_variable", document_id=document_id,
                 name="bridge_depth", expression="8 mm")
            extrusion = tool("freeshape_feature_add_extrusion", document_id=document_id,
                             sketch_id=rectangle["feature_id"], depth="#bridge_depth")
            assert not extrusion["errors"]
            new_part = next(part for part in extrusion["parts"]
                            if part["id"] not in {part["id"] for part in updated["parts"]})
            assert new_part["volume_mm3"] == pytest.approx(1600)
            resized = tool("freeshape_feature_set_variable", document_id=document_id,
                           feature_id=variable["feature_id"], expression="16 mm")
            assert not resized["errors"]
            assert next(part for part in resized["parts"] if part["id"] == new_part["id"])[
                "volume_mm3"] == pytest.approx(3200)
            reverted = tool("freeshape_document_undo", document_id=document_id)
            assert next(part for part in reverted["parts"] if part["id"] == new_part["id"])[
                "volume_mm3"] == pytest.approx(1600)
            backing = tool("freeshape_document_backing_file", document_id=document_id)
            original = studio.read_bytes()
            studio.write_bytes(original + b"\n")
            rejected = rpc("tools/call", {
                "name": "freeshape_document_save", "arguments": {"document_id": document_id, **backing},
            })
            assert rejected["isError"], rejected
            assert studio.read_bytes() == original + b"\n"
            current = tool("freeshape_document_backing_file", document_id=document_id)
            saved = tool("freeshape_document_save", document_id=document_id, **current)
            assert not saved["dirty"]
            from freeshape.document import Document
            from freeshape import kernel as K

            reloaded = Document.load(str(studio))
            assert not reloaded.errors
            assert reloaded.uid == document_id
            assert reloaded.feature(extrusion["feature_id"])["params"]["depth"] == "#bridge_depth"
            assert K.volume(reloaded.state.parts[new_part["id"]].shape) == pytest.approx(1600)
            assert not (tmp_path / "bracket.fshape.tmp").exists()
            assert reloaded.versions
            tool("freeshape_exchange_export_part", document_id=document_id,
                 part_id=new_part["id"], filename="solid.step")
            imported = K.import_step(str(tmp_path / "solid.step"))
            assert len(imported) == 1
            assert K.volume(imported[0]) == pytest.approx(1600)
            for actual, expected in zip(K.bbox(imported[0]),
                                        K.bbox(reloaded.state.parts[new_part["id"]].shape)):
                assert actual == pytest.approx(expected, abs=1e-6)
            tool("freeshape_exchange_export_part", document_id=document_id,
                 part_id=new_part["id"], filename="solid.stl")
            mesh = (tmp_path / "solid.stl").read_bytes()
            triangles = int.from_bytes(mesh[80:84], "little")
            assert triangles == 12 and len(mesh) == 84 + 50 * triangles
            for filename in ("solid.stl", "../outside.stl"):
                rejected = rpc("tools/call", {
                    "name": "freeshape_exchange_export_part",
                    "arguments": {"document_id": document_id, "part_id": new_part["id"],
                                  "filename": filename},
                })
                assert rejected["isError"], rejected
            assert (tmp_path / "solid.stl").read_bytes() == mesh
            assert not (tmp_path.parent / "outside.stl").exists()
            roundtrip = tool("freeshape_exchange_import_step", document_id=document_id,
                             filename="solid.step")
            assert not roundtrip["errors"]
            inserted = [part for part in roundtrip["parts"] if part["id"] not in
                        {existing["id"] for existing in reverted["parts"]}]
            assert [part["volume_mm3"] for part in inserted] == pytest.approx([1600])
            undo_import = tool("freeshape_document_undo", document_id=document_id)
            assert undo_import["parts"] == reverted["parts"]
            undone = tool("freeshape_document_undo", document_id=document_id)
            assert {part["id"] for part in undone["parts"]} == {part["id"] for part in updated["parts"]}
            assert settings.is_file(), "FreeShape settings escaped isolation"
        finally:
            try:
                rpc("tools/call", {"name": "games_kill", "arguments": {"gameId": "freeshape"}})
            finally:
                gabs.terminate()
