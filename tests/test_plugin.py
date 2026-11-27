import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import monotonic, sleep

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QThread
from PySide6.QtWidgets import QApplication

from freeshape import plugins
from freeshape_bridge.plugin.freeshape_gabs import Dispatcher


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
