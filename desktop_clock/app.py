"""Qt application lifecycle, local-only single instance and isolated smoke test."""
from __future__ import annotations

import hashlib
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMessageBox

from .store import Store, data_directory
from .window import MainWindow


def application():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName('DesktopClock')
    app.setOrganizationName('DesktopClock')
    return app


def smoke_test():
    app = application()
    with tempfile.TemporaryDirectory() as directory:
        window = MainWindow(Store(Path(directory)), testing=True)
        try:
            window.show()
            app.processEvents()
            if not window.isVisible() or window.stack.count() != 6:
                raise RuntimeError('Main window did not initialize')
            for i in range(6):
                window.navigate(i)
                app.processEvents()
            window.change('theme', 'dark')
            window.change('language', 'en', rebuild=True)
            app.processEvents()
            if not window.clock_label.text() or window.mascot_panel.findChildren(type(window.bubble)) == []:
                raise RuntimeError('Clock or companion did not render')
        finally:
            window.exit_app()
            window.deleteLater()
            app.processEvents()


def main(tray=False, screenshot=None):
    app = application()
    app.setQuitOnLastWindowClosed(not QSystemTrayIcon.isSystemTrayAvailable())
    if screenshot:
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory))
            store.settings['language'] = 'zh-CN'
            store.settings['theme'] = 'light'
            window = MainWindow(store, testing=True)
            window.show()
            app.processEvents()
            window.resize(1280, 800)
            app.processEvents()
            if not window.grab().save(str(Path(screenshot).resolve())):
                raise RuntimeError('Could not save screenshot')
            window.exit_app()
            app.processEvents()
        return 0
    directory = data_directory()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        lock_directory = directory
    except OSError:
        lock_directory = Path(tempfile.gettempdir())
    name = 'DesktopClock-' + hashlib.sha256(str(directory).encode()).hexdigest()[:24]
    lock = QLockFile(str(lock_directory / (name + '.lock')))
    lock.setStaleLockTime(0)
    acquired = lock.tryLock(100)
    if not acquired and lock.error() == QLockFile.LockError.PermissionError:
        lock = QLockFile(str(Path(tempfile.gettempdir()) / (name + '.lock')))
        lock.setStaleLockTime(0)
        acquired = lock.tryLock(100)
    if not acquired:
        connection = QLocalSocket()
        connection.connectToServer(name)
        if connection.waitForConnected(1500):
            connection.write(b'show')
            connection.waitForBytesWritten(1500)
            connection.disconnectFromServer()
            return 0
        QMessageBox.critical(None, 'Desktop Clock', '无法打开已有实例或创建本地锁。请检查权限后重试。\nCould not activate an existing instance or create a local lock. Check permissions and retry.')
        return 1
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    QLocalServer.removeServer(name)
    if not server.listen(name):
        lock.unlock()
        return 1
    window = MainWindow()
    def receive():
        while server.hasPendingConnections():
            connection = server.nextPendingConnection()
            window.reveal()
            connection.disconnectFromServer()
            connection.deleteLater()
    server.newConnection.connect(receive)
    app.screenRemoved.connect(lambda _screen: QTimer.singleShot(0, window.keep_visible))
    app.screenAdded.connect(lambda screen: screen.availableGeometryChanged.connect(lambda _rect: window.keep_visible()))
    for screen in app.screens():
        screen.availableGeometryChanged.connect(lambda _rect: window.keep_visible())
    app.styleHints().colorSchemeChanged.connect(lambda _mode: window.apply_theme())
    if not tray or window.tray is None:
        window.show()
    app.aboutToQuit.connect(window.stop_sound)
    try:
        return app.exec()
    finally:
        if not window.exiting:
            window.save()
            window.store.close()
        server.close()
        lock.unlock()
