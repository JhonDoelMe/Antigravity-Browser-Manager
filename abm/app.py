from __future__ import annotations

import logging
import subprocess
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from . import __version__
from .cdp import CDPStatus, check_cdp, detect_active_port_conflict, is_port_in_use
from .chrome import (
    find_chrome, is_supported_for_antigravity, launch_chrome, read_chrome_version,
)
from .config import (
    DEFAULT_START_URL, AppConfig, app_data_dir, list_profiles, profile_dir,
    profiles_root,
)
from .env import ToolStatus, check_node_env
from .process import stop_process_tree


def configure_logging() -> logging.Logger:
    folder = app_data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("abm")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        handler = RotatingFileHandler(
            folder / "manager.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(handler)
    return logger


class _WorkerSignals(QObject):
    cdp_ready = Signal(int, object)
    env_ready = Signal(object)


class _CDPCheckWorker(QRunnable):
    def __init__(self, port: int, signals: _WorkerSignals) -> None:
        super().__init__()
        self._port = port
        self._signals = signals

    def run(self) -> None:
        try:
            status = check_cdp(self._port)
        except Exception as exc:  # pragma: no cover - defensive guard against permanent poll stall
            status = CDPStatus(False, f"Помилка перевірки CDP: {exc}")
        try:
            self._signals.cdp_ready.emit(self._port, status)
        except RuntimeError:
            pass


class _EnvCheckWorker(QRunnable):
    def __init__(self, signals: _WorkerSignals) -> None:
        super().__init__()
        self._signals = signals

    def run(self) -> None:
        try:
            status = check_node_env()
        except Exception:  # pragma: no cover - defensive guard
            status = ToolStatus(None, "", None)
        try:
            self._signals.env_ready.emit(status)
        except RuntimeError:
            pass


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.log = configure_logging()
        self.config = AppConfig.load()
        self.chrome_process: subprocess.Popen | None = None
        self.active_port: int | None = None
        self.active_profile: str | None = None
        self.chrome_version = "Не перевірено"
        self._cdp_check_in_flight = False
        self._closing = False
        self._last_cdp: CDPStatus | None = None
        self._thread_pool = QThreadPool.globalInstance()
        self._signals = _WorkerSignals(self)
        self._signals.cdp_ready.connect(self._on_cdp_result)
        self._signals.env_ready.connect(self._on_env_result)

        self.setWindowTitle(f"Antigravity Browser Manager {__version__}")
        self.setMinimumSize(760, 620)
        self._build_ui()
        self._load_config()
        self._detect_chrome()
        self._check_env_async()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_status)
        self.timer.start(1800)
        self.refresh_status()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(14)

        header = QHBoxLayout()
        title = QLabel("Antigravity Browser Manager")
        title.setObjectName("title")
        subtitle = QLabel(f"Chrome DevTools Control Center  •  v{__version__}")
        subtitle.setObjectName("muted")
        title_col = QVBoxLayout()
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addStretch()
        self.badge = QLabel("НЕ ЗАПУЩЕНО")
        self.badge.setObjectName("badge")
        self._set_badge("НЕ ЗАПУЩЕНО", "idle")
        header.addWidget(self.badge)
        root.addLayout(header)

        chrome_card = self._card()
        chrome_layout = QVBoxLayout(chrome_card)
        chrome_layout.addWidget(self._section("Google Chrome"))
        self.chrome_path = QLineEdit()
        self.chrome_path.setReadOnly(True)
        self.chrome_path.setPlaceholderText("Chrome не знайдено")
        browse_row = QHBoxLayout()
        browse_row.addWidget(self.chrome_path, 1)
        self.browse_button = QPushButton("Огляд…")
        self.browse_button.clicked.connect(self.choose_chrome)
        browse_row.addWidget(self.browse_button)
        chrome_layout.addLayout(browse_row)
        self.chrome_info = QLabel("Версія: —")
        self.chrome_info.setObjectName("muted")
        self.chrome_info.setWordWrap(True)
        chrome_layout.addWidget(self.chrome_info)
        root.addWidget(chrome_card)

        settings_card = self._card()
        settings_layout = QVBoxLayout(settings_card)
        settings_layout.addWidget(self._section("Параметри сесії"))
        form = QFormLayout()
        self.profile = QComboBox()
        self.profile.setEditable(True)
        self.profile.setToolTip("Назва ізольованого профілю в ChromeProfiles/")
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(9222)
        self.port.setToolTip("Локальний порт Chrome DevTools Protocol (127.0.0.1)")
        self.start_url = QLineEdit()
        self.start_url.setPlaceholderText(DEFAULT_START_URL)
        self.start_url.setToolTip("URL, який відкриється під час запуску (chrome://, http://, https://, about:)")
        form.addRow("Профіль Chrome:", self.profile)
        form.addRow("CDP порт:", self.port)
        form.addRow("Стартовий URL:", self.start_url)
        settings_layout.addLayout(form)
        note = QLabel("Профіль ізольований. CDP доступний лише на 127.0.0.1.")
        note.setObjectName("muted")
        settings_layout.addWidget(note)
        root.addWidget(settings_card)

        status_card = self._card()
        status_layout = QVBoxLayout(status_card)
        status_layout.addWidget(self._section("Діагностика"))
        self.chrome_status = QLabel("Chrome: очікування")
        self.cdp_status = QLabel("CDP: перевірка…")
        self.cdp_status.setWordWrap(True)
        self.conflict_status = QLabel("")
        self.conflict_status.setObjectName("warning")
        self.conflict_status.setWordWrap(True)
        self.conflict_status.setVisible(False)
        self.env_status = QLabel("Оточення: перевірка Node.js / npx…")
        self.env_status.setWordWrap(True)
        self.antigravity_status = QLabel(
            "Antigravity: перевірка виконується вручну через команду /browser"
        )
        self.antigravity_status.setWordWrap(True)
        for label in (
            self.chrome_status,
            self.cdp_status,
            self.conflict_status,
            self.env_status,
            self.antigravity_status,
        ):
            status_layout.addWidget(label)
        root.addWidget(status_card)

        actions = QHBoxLayout()
        self.start_button = QPushButton("▶  Запустити Chrome")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self.start_chrome)
        self.stop_button = QPushButton("■  Зупинити Chrome")
        self.stop_button.clicked.connect(self.stop_chrome)
        self.stop_button.setEnabled(False)
        refresh = QPushButton("Оновити статус")
        refresh.clicked.connect(self.refresh_status)
        settings = QPushButton("Зберегти")
        settings.clicked.connect(self.save_config)
        actions.addWidget(self.start_button)
        actions.addWidget(self.stop_button)
        actions.addWidget(refresh)
        actions.addWidget(settings)
        root.addLayout(actions)

        footer = QHBoxLayout()
        docs = QPushButton("Налаштування Chrome")
        docs.clicked.connect(self.open_remote_debugging)
        copy_url = QPushButton("Копіювати CDP URL")
        copy_url.clicked.connect(self.copy_cdp_url)
        open_profiles = QPushButton("Папка профілів")
        open_profiles.clicked.connect(self.open_profiles_folder)
        open_log = QPushButton("Відкрити лог")
        open_log.clicked.connect(self.open_log_file)
        footer.addWidget(docs)
        footer.addWidget(copy_url)
        footer.addWidget(open_profiles)
        footer.addWidget(open_log)
        footer.addStretch()
        root.addLayout(footer)

        self.setStyleSheet("""
            QMainWindow { background: #111827; }
            QWidget { color: #e5e7eb; font-size: 10pt; }
            QLabel#title { font-size: 19pt; font-weight: 700; color: #f9fafb; }
            QLabel#muted { color: #9ca3af; font-size: 9pt; }
            QLabel#warning { color: #fde68a; background: #78350f; border: 1px solid #b45309;
                             border-radius: 6px; padding: 6px 9px; font-size: 9pt; }
            QLabel#badge {
                background: #374151; color: #d1d5db; padding: 7px 14px;
                border-radius: 9px; font-weight: 700;
            }
            QLabel#badge[state="ready"] { background: #065f46; color: #a7f3d0; }
            QLabel#badge[state="waiting"] { background: #92400e; color: #fde68a; }
            QLabel#badge[state="error"] { background: #991b1b; color: #fecaca; }
            QFrame#card {
                background: #1f2937; border: 1px solid #374151; border-radius: 12px;
            }
            QLabel#section { color: #93c5fd; font-size: 11pt; font-weight: 700; }
            QLineEdit, QSpinBox, QComboBox {
                background: #111827; border: 1px solid #4b5563; border-radius: 7px;
                padding: 8px; min-height: 20px;
            }
            QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {
                color: #9ca3af; background: #172030; border-color: #374151;
            }
            QPushButton {
                background: #374151; border: 1px solid #4b5563; border-radius: 8px;
                padding: 9px 12px; font-weight: 600;
            }
            QPushButton:hover { background: #4b5563; }
            QPushButton:disabled { color: #6b7280; background: #252f3d; }
            QPushButton#primary { background: #2563eb; border-color: #3b82f6; }
            QPushButton#primary:hover { background: #1d4ed8; }
        """)

    @staticmethod
    def _card() -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        return frame

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section")
        return label

    def _set_badge(self, text: str, state: str) -> None:
        self.badge.setText(text)
        if self.badge.property("state") != state:
            self.badge.setProperty("state", state)
            self.badge.style().unpolish(self.badge)
            self.badge.style().polish(self.badge)

    def _set_session_controls_enabled(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        self.port.setEnabled(not running)
        self.profile.setEnabled(not running)
        self.start_url.setEnabled(not running)
        self.browse_button.setEnabled(not running)

    def _refresh_profiles_list(self, selected: str | None = None) -> None:
        current = selected if selected is not None else self.profile.currentText().strip()
        items = list_profiles()
        self.profile.blockSignals(True)
        self.profile.clear()
        self.profile.addItems(items)
        self.profile.setCurrentText(current or "Default")
        self.profile.blockSignals(False)

    def _load_config(self) -> None:
        self.port.setValue(self.config.port)
        self._refresh_profiles_list(self.config.profile_name)
        self.start_url.setText(self.config.start_url)
        if self.config.chrome_path:
            self.chrome_path.setText(self.config.chrome_path)

    def _current_config(self) -> AppConfig:
        return AppConfig(
            port=self.port.value(),
            profile_name=self.profile.currentText().strip(),
            chrome_path=self.chrome_path.text().strip(),
            start_url=self.start_url.text().strip() or DEFAULT_START_URL,
        )

    def _monitored_port(self) -> int:
        return self.active_port if self.active_port is not None else self.port.value()

    def _detect_chrome(self) -> None:
        path = find_chrome(self.chrome_path.text().strip() or None)
        if path:
            self.chrome_path.setText(str(path))
            self.chrome_version = read_chrome_version(path)
            support = is_supported_for_antigravity(self.chrome_version)
            if support is True:
                suffix = "Підходить для Chrome-based Antigravity (144+)."
            elif support is False:
                suffix = "Потрібен Chrome 144 або новіший для Chrome-based Antigravity."
            else:
                suffix = "Не вдалося перевірити мінімальну версію."
            self.chrome_info.setText(f"Версія: {self.chrome_version}. {suffix}")
            self.chrome_status.setText("Chrome: знайдено")
        else:
            self.chrome_version = "—"
            self.chrome_info.setText("Версія: Chrome не знайдено")
            self.chrome_status.setText("Chrome: не знайдено — вкажіть chrome.exe")
        self.log.info("Chrome detection: %s (%s)", path, self.chrome_version)

    def _check_env_async(self) -> None:
        self._thread_pool.start(_EnvCheckWorker(self._signals))

    def _on_env_result(self, status: ToolStatus) -> None:
        if self._closing:
            return
        self.env_status.setText(f"Оточення: {status.summary()}")
        self.log.info("Environment check: %s", status.summary())

    def choose_chrome(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Виберіть Google Chrome", "", "Chrome (chrome.exe)"
        )
        if path:
            self.chrome_path.setText(path)
            self._detect_chrome()

    def save_config(self) -> bool:
        try:
            self.config = self._current_config()
            target = self.config.save()
            self._refresh_profiles_list(self.config.profile_name)
            self.start_url.setText(self.config.start_url)
            self.log.info("Settings saved: %s", target)
            self.cdp_status.setText(f"Налаштування збережено: {target}")
            return True
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Помилка налаштувань", str(exc))
            return False

    def start_chrome(self) -> None:
        if self.chrome_process and self.chrome_process.poll() is None:
            QMessageBox.information(self, "Chrome", "Керована сесія вже запущена.")
            return
        try:
            cfg = self._current_config()
            cfg.validate()
            executable = find_chrome(cfg.chrome_path)
            if executable is None:
                raise FileNotFoundError(
                    "Не вдалося знайти chrome.exe. Вкажіть шлях через «Огляд…»."
                )
            if is_port_in_use(cfg.port):
                existing = check_cdp(cfg.port, timeout=0.8)
                if existing.connected:
                    msg = (
                        f"Порт {cfg.port} вже зайнятий запущеним Chrome CDP "
                        f"({existing.browser}). Оберіть інший порт або закрийте ту сесію."
                    )
                else:
                    msg = (
                        f"Порт {cfg.port} вже зайнятий іншим процесом. "
                        "Оберіть вільний локальний порт."
                    )
                self._set_badge("ПОРТ ЗАЙНЯТО", "error")
                QMessageBox.warning(self, "Конфлікт порту", msg)
                return

            self.config = cfg
            self.config.chrome_path = str(executable)
            self.config.save()
            profile_path = profile_dir(cfg.profile_name)
            profile_path.mkdir(parents=True, exist_ok=True)
            self._refresh_profiles_list(cfg.profile_name)
            self.chrome_process = launch_chrome(
                executable, cfg.port, profile_path, cfg.start_url
            )
            self.active_port = cfg.port
            self.active_profile = cfg.profile_name
            self.log.info(
                "Chrome launched pid=%s port=%s profile=%s",
                self.chrome_process.pid, cfg.port, profile_path,
            )
            self._set_session_controls_enabled(True)
            self._set_badge("ЗАПУСК", "waiting")
            self.chrome_status.setText(
                f"Chrome: запущено (PID {self.chrome_process.pid}, порт {self.active_port})"
            )
            self.refresh_status()
        except (ValueError, OSError) as exc:
            self.log.exception("Chrome launch failed")
            self._set_badge("ПОМИЛКА", "error")
            QMessageBox.critical(self, "Не вдалося запустити Chrome", str(exc))

    def stop_chrome(self) -> None:
        if not self.chrome_process:
            return
        try:
            stopped = stop_process_tree(self.chrome_process)
            self.log.info("Chrome stop requested; stopped=%s", stopped)
            if not stopped:
                self._set_badge("ПОМИЛКА", "error")
                QMessageBox.warning(
                    self, "Помилка зупинки",
                    "Не вдалося завершити процес Chrome. Закрийте вікно браузера вручну.",
                )
                return
            self.chrome_process = None
            self.active_port = None
            self.active_profile = None
            self._set_session_controls_enabled(False)
            self._set_badge("ЗУПИНЕНО", "idle")
            self.chrome_status.setText("Chrome: керована сесія зупинена")
            self.refresh_status()
        except (OSError, subprocess.SubprocessError) as exc:
            self.log.exception("Chrome stop failed")
            self._set_badge("ПОМИЛКА", "error")
            QMessageBox.warning(self, "Помилка зупинки", str(exc))

    def refresh_status(self) -> None:
        if self._closing:
            return
        if self.chrome_process and self.chrome_process.poll() is not None:
            self.log.warning(
                "Managed Chrome process exited with code %s",
                self.chrome_process.returncode,
            )
            self.chrome_process = None
            self.active_port = None
            self.active_profile = None
            self._set_session_controls_enabled(False)
            self.chrome_status.setText("Chrome: процес завершився")
        elif self.chrome_process:
            self.chrome_status.setText(
                f"Chrome: запущено (PID {self.chrome_process.pid}, порт {self.active_port})"
            )

        if self._cdp_check_in_flight:
            return
        self._cdp_check_in_flight = True
        port = self._monitored_port()
        self._thread_pool.start(_CDPCheckWorker(port, self._signals))

    def _on_cdp_result(self, port: int, result: CDPStatus) -> None:
        self._cdp_check_in_flight = False
        if self._closing or port != self._monitored_port():
            return
        self._last_cdp = result
        running = self.chrome_process is not None and self.chrome_process.poll() is None

        if result.connected:
            detail = f"{result.browser} / protocol {result.protocol_version}"
            conflict = detect_active_port_conflict(port, result.websocket_url)
            if conflict:
                self.conflict_status.setText(f"⚠ {conflict}")
                self.conflict_status.setVisible(True)
            else:
                self.conflict_status.setVisible(False)
            if running:
                self.cdp_status.setText(f"CDP: ПІДКЛЮЧЕНО — {detail}")
                if conflict:
                    self._set_badge("CDP (КОНФЛІКТ)", "waiting")
                else:
                    self._set_badge("CDP ГОТОВИЙ", "ready")
            else:
                self.cdp_status.setText(f"CDP: ПІДКЛЮЧЕНО (зовнішня сесія) — {detail}")
                if conflict:
                    self._set_badge("CDP (КОНФЛІКТ)", "waiting")
                else:
                    self._set_badge("CDP (ЗОВНІШНІЙ)", "ready")
        else:
            self.conflict_status.setVisible(False)
            self.cdp_status.setText(f"CDP: {result.message}")
            if running:
                self._set_badge("ОЧІКУЄ ДОЗВІЛ", "waiting")
            else:
                self._set_badge("НЕ ЗАПУЩЕНО", "idle")

    def open_remote_debugging(self) -> None:
        if not (self.chrome_process and self.chrome_process.poll() is None):
            answer = QMessageBox.question(
                self,
                "Chrome не запущено",
                "Щоб уникнути блокування профілю без CDP, краще спочатку запустити "
                "Chrome через «Запустити Chrome». Запустити зараз?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if answer == QMessageBox.Yes:
                self.start_chrome()
            return

        executable = find_chrome(self.chrome_path.text().strip() or None)
        if executable is None:
            QMessageBox.warning(self, "Chrome", "Спочатку вкажіть шлях до chrome.exe.")
            return
        try:
            target_profile = self.active_profile or self.profile.currentText().strip()
            profile = profile_dir(target_profile)
            profile.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(
                [
                    str(executable),
                    f"--user-data-dir={profile}",
                    DEFAULT_START_URL,
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Не вдалося відкрити Chrome", str(exc))

    def copy_cdp_url(self) -> None:
        port = self._monitored_port()
        url = f"http://127.0.0.1:{port}"
        QApplication.clipboard().setText(url)
        self.cdp_status.setText(f"Скопійовано CDP URL: {url}")

    def open_profiles_folder(self) -> None:
        folder = profiles_root()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def open_log_file(self) -> None:
        log_file = app_data_dir() / "manager.log"
        if log_file.is_file():
            target = log_file
        else:
            target = app_data_dir()
            target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def closeEvent(self, event) -> None:
        self._closing = True
        self.timer.stop()
        if self.chrome_process and self.chrome_process.poll() is None:
            answer = QMessageBox.question(
                self, "Завершення роботи",
                "Зупинити Chrome, запущений цією утилітою?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
            )
            if answer == QMessageBox.Yes:
                self.stop_chrome()
        try:
            cfg = self._current_config()
            cfg.save()
        except (ValueError, OSError) as exc:
            self.log.warning("Skipping config save on close: %s", exc)
        self._thread_pool.waitForDone(5000)
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Antigravity Browser Manager")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    return app.exec()
