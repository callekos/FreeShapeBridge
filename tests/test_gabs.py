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
            undone = tool("freeshape_document_undo", document_id=document_id)
            assert {part["id"] for part in undone["parts"]} == {part["id"] for part in updated["parts"]}
            assert settings.is_file(), "FreeShape settings escaped isolation"
        finally:
            try:
                rpc("tools/call", {"name": "games_kill", "arguments": {"gameId": "freeshape"}})
            finally:
                gabs.terminate()
