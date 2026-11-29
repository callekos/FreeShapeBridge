import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QThread
from PySide6.QtWidgets import QApplication

from freeshape import plugins
from freeshape_bridge.plugin.freeshape_gabs import Dispatcher


def _hello(client, stream):
    from lib_gab.framing import encode_frame, read_frame

    client.sendall(encode_frame({"v": "gabp/1", "id": "hello", "type": "request",
                                 "method": "session/hello", "params": {"token": "test"}}))
    assert read_frame(stream)["result"]["app"]["name"] == "FreeShape"


def test_plugin_registers_and_dispatches_to_qt_thread():
    app = QApplication.instance() or QApplication([])
    path = (Path(__file__).resolve().parents[1]
            / "src/freeshape_bridge/plugin/freeshape_gabs.py")
    info = plugins.load_file(path)
    assert not info.error, info.trace
    assert len(info.commands) == 2

    parent = QObject()
    dispatcher = Dispatcher(parent)
    with ThreadPoolExecutor() as pool:
        future = pool.submit(dispatcher.call, QThread.currentThread)
        deadline = monotonic() + 2
        while not future.done() and monotonic() < deadline:
            app.processEvents()
            sleep(0.005)
        assert future.result(timeout=1) == app.thread()


def test_menu_bridge_restarts_with_existing_client(monkeypatch):
    import socket
    from types import SimpleNamespace

    import pytest
    from freeshape_bridge.plugin.freeshape_gabs import start, stop

    if os.name != "posix":
        pytest.skip("fixed-port restart is covered on POSIX")
    app = QApplication.instance() or QApplication([])
    window = QObject()
    window.status = SimpleNamespace(showMessage=lambda *_: None)
    errors = []
    context = SimpleNamespace(main=window, message=errors.append)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    monkeypatch.setenv("GABP_SERVER_PORT", str(port))
    monkeypatch.setenv("GABP_TOKEN", "test")

    try:
        start(context)
        assert not errors
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client, client.makefile("rb") as stream:
            _hello(client, stream)
            stop(context)
            assert stream.read(1) == b""
            assert window._freeshape_gabs_bridge is None
        start(context)
        assert not errors
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client, client.makefile("rb") as stream:
            _hello(client, stream)
    finally:
        stop(context)
        app.processEvents()


def test_host_lifecycle_reloads_the_bridge(tmp_path, monkeypatch):
    import shutil
    import socket

    import pytest

    if getattr(plugins, "API_VERSION", 1) < 2:
        pytest.skip("requires FreeShape's host lifecycle")
    app = QApplication.instance() or QApplication([])
    window = QObject()
    path = (Path(__file__).resolve().parents[1]
            / "src/freeshape_bridge/plugin/freeshape_gabs.py")
    shutil.copy(path, tmp_path)
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    monkeypatch.setenv("FREESHAPE_GABS_AUTOSTART", "1")
    monkeypatch.setenv("GABP_SERVER_PORT", str(port))
    monkeypatch.setenv("GABP_TOKEN", "test")

    plugins.attach_host(window)
    try:
        [info] = plugins.load_all([tmp_path])
        assert not info.error, info.trace
        assert getattr(window, "_freeshape_gabs_bridge", None) is None
        plugins.host_ready()
        first = window._freeshape_gabs_bridge
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client, client.makefile("rb") as stream:
            _hello(client, stream)
            [info] = plugins.load_all([tmp_path])
            assert not info.error, info.trace
            assert client.recv(1) == b""
        assert not first.dispatcher.active
        assert window._freeshape_gabs_bridge is not first
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client, client.makefile("rb") as stream:
            _hello(client, stream)
            plugins.host_shutdown()
            assert window._freeshape_gabs_bridge is None
            assert client.recv(1) == b""
    finally:
        plugins.host_shutdown()
        plugins.load_all([])
        app.processEvents()
