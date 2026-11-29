"""Run the bundled plugin inside the Windows portable executable."""

import os
import socket
import subprocess
from pathlib import Path
from time import monotonic, sleep
from zipfile import ZipFile

import pytest

from lib_gab.framing import encode_frame, read_frame


@pytest.mark.skipif(not os.environ.get("FREESHAPE_TEST_EXECUTABLE"), reason="requires a frozen FreeShape executable")
def test_frozen_plugin(tmp_path):
    plugin_dir = tmp_path / "plugins"
    with ZipFile(os.environ["FREESHAPE_TEST_BUNDLE"]) as archive:
        archive.extractall(plugin_dir)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    env = {**os.environ, "FREESHAPE_PLUGINS": str(plugin_dir),
           "FREESHAPE_BRIDGE_DIRECTORY": str(tmp_path), "FREESHAPE_GABS_AUTOSTART": "1",
           "GABP_SERVER_PORT": str(port), "GABP_TOKEN": "frozen-test",
           "FREESHAPE_NO_RECOVERY": "1", "FREESHAPE_NO_SPLASH": "1",
           "FREESHAPE_AUTOSAVE_DIR": str(tmp_path / "autosave"), "QT_QPA_PLATFORM": "offscreen"}
    env.pop("PYTHONPATH", None)
    env.pop("FREESHAPE_NO_PLUGINS", None)
    example = Path(__file__).resolve().parents[2] / "FreeShape/examples/bracket.fshape"
    proc = subprocess.Popen([os.environ["FREESHAPE_TEST_EXECUTABLE"], str(example)],
                            cwd=tmp_path, env=env)
    try:
        stop_at = monotonic() + 25
        while True:
            try:
                client = socket.create_connection(("127.0.0.1", port), timeout=1)
                break
            except OSError:
                assert proc.poll() is None, f"FreeShape exited with {proc.returncode}"
                assert monotonic() < stop_at, "Frozen FreeShape never opened the bridge socket"
                sleep(.15)
        with client, client.makefile("rb") as stream:
            client.settimeout(10)

            def call(method, params):
                client.sendall(encode_frame({"v": "gabp/1", "type": "request", "id": method,
                                             "method": method, "params": params}))
                response = read_frame(stream)
                assert response and "error" not in response, response
                return response["result"]

            assert call("session/hello", {"token": "frozen-test"})["app"]["name"] == "FreeShape"
            result = call("tools/call", {"name": "document/inspect", "arguments": {}})
            assert "bracket" in str(result).lower() and "volume_mm3" in str(result), result
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)
