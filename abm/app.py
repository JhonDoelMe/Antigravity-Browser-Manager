from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from . import __version__
from .cdp import check_cdp
from .chrome import (
    find_chrome, is_supported_for_antigravity, launch_chrome, read_chrome_version,
)
from .config import AppConfig, app_data_dir, profile_dir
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


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.log = configure_logging()
        self.config = AppConfig.load()
        self.chrome_process = None
        self.chrome_version = "Не перевірено"
        self.setWindowTitle(f"Antigravity Browser Manager {__version__}")
        self.setMinimumSize(720, 560)
        self._build_ui()
        self._load_config()
        self._detect_chrome()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_status)
        self.timer.start(1800)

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
        browse = QPushButton("Огляд…")
        browse.clicked.connect(self.choose_chrome)
        browse_row.addWidget(browse)
        chrome_layout.addLayout(browse_row)
        self.chrome_info = QLabel("Версія: —")
        self.chrome_info.setObjectName("muted")
        chrome_layout.addWidget(self.chrome_info)
        root.addWidget(chrome_card)

        settings_card = self._card()
        settings_layout = QVBoxLayout(settings_card)
        settings_layout.addWidget(self._section("Параметри сесії"))
        form = QFormLayout()
        self.profile = QComboBox()
        self.profile.setEditable(True)
        self.profile.addItems(["Default", "Development", "Testing"])
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(9222)
        self.port.setToolTip("Локальний порт Chrome DevTools Protocol")
        form.addRow("Профіль Chrome:", self.profile)
        form.addRow("CDP порт:", self.port)
        settings_layout.addLayout(form)
        note = QLabel("Профіль ізольований. CDP доступний лише на 127.0.0.1.")
        note.setObjectName("muted")
        settings_layout.addWidget(note)
        root.addWidget(settings_card)

        status_card = self._card()
        status_layout = QVBoxLayout(status_card)
        status_layout.addWidget(self._section("Діагностика"))
        self.chrome_status = QLabel("Chrome: очікування")
        self.cdp_status = QLabel("CDP: не перевірено")
        self.antigravity_status = QLabel(
            "Antigravity: перевірка виконується вручну через команду /browser"
        )
        self.antigravity_status.setWordWrap(True)
        for label in (self.chrome_status, self.cdp_status, self.antigravity_status):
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
        docs = QPushButton("Відкрити налаштування Chrome")
        docs.clicked.connect(self.open_remote_debugging)
        footer.addWidget(docs)
        footer.addStretch()
        footer_note = QLabel("Antigravity IDE / CLI: Node.js + npx потрібні окремо")
        footer_note.setObjectName("muted")
        footer.addWidget(footer_note)
        root.addLayout(footer)

        self.setStyleSheet("""
            QMainWindow { background: #111827; }
            QWidget { color: #e5e7eb; font-size: 10pt; }
            QLabel#title { font-size: 19pt; font-weight: 700; color: #f9fafb; }
            QLabel#muted { color: #9ca3af; font-size: 9pt; }
            QLabel#badge { background: #374151; color: #d1d5db; padding: 7px 12px;
                           border-radius: 9px; font-weight: 700; }
            QFrame#card { background: #1f2937; border: 1px solid #374151;
                          border-radius: 12px; }
            QLabel#section { color: #93c5fd; font-size: 11pt; font-weight: 700; }
            QLineEdit, QSpinBox, QComboBox {
                background: #111827; border: 1px solid #4b5563; border-radius: 7px;
                padding: 8px; min-height: 20px;
            }
            QPushButton {
                background: #374151; border: 1px solid #4b5563; border-radius: 8px;
                padding: 10px 12px; font-weight: 600;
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

    def _load_config(self) -> None:
        self.port.setValue(self.config.port)
        self.profile.setCurrentText(self.config.profile_name)
        if self.config.chrome_path:
            self.chrome_path.setText(self.config.chrome_path)

    def _current_config(self) -> AppConfig:
        return AppConfig(
            port=self.port.value(),
            profile_name=self.profile.currentText().strip(),
            chrome_path=self.chrome_path.text().strip(),
        )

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

    def choose_chrome(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Виберіть Google Chrome", "", "Chrome (chrome.exe)"
        )
        if path:
            self.chrome_path.setText(path)
            self._detect_chrome()

    def save_config(self) -> None:
        try:
            self.config = self._current_config()
            target = self.config.save()
            self.log.info("Settings saved: %s", target)
            self.cdp_status.setText(f"Налаштування збережено: {target}")
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Помилка налаштувань", str(exc))

    def start_chrome(self) -> None:
        if self.chrome_process and self.chrome_process.poll() is None:
            QMessageBox.information(self, "Chrome", "Керована сесія вже запущена.")
            return
        try:
            cfg = self._current_config()
            cfg.validate()
            executable = find_chrome(cfg.chrome_path)
            if executable is None:
                raise FileNotFoundError("Не вдалося знайти chrome.exe. Вкажіть шлях через «Огляд…».")
            self.config = cfg
            self.config.chrome_path = str(executable)
            self.config.save()
            profile_path = profile_dir(cfg.profile_name)
            profile_path.mkdir(parents=True, exist_ok=True)
            self.chrome_process = launch_chrome(
                executable, cfg.port, profile_path, cfg.start_url
            )
            self.log.info(
                "Chrome launched pid=%s port=%s profile=%s",
                self.chrome_process.pid, cfg.port, profile_path
            )
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.badge.setText("ЗАПУСК")
            self.refresh_status()
        except (ValueError, OSError) as exc:
            self.log.exception("Chrome launch failed")
            QMessageBox.critical(self, "Не вдалося запустити Chrome", str(exc))

    def stop_chrome(self) -> None:
        if not self.chrome_process:
            return
        try:
            stopped = stop_process_tree(self.chrome_process)
            self.log.info("Chrome stop requested; stopped=%s", stopped)
            self.chrome_process = None
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.badge.setText("ЗУПИНЕНО")
            self.chrome_status.setText("Chrome: керована сесія зупинена")
            self.refresh_status()
        except OSError as exc:
            self.log.exception("Chrome stop failed")
            QMessageBox.warning(self, "Помилка зупинки", str(exc))

    def refresh_status(self) -> None:
        port = self.port.value()
        result = check_cdp(port)
        if result.connected:
            self.cdp_status.setText(
                f"CDP: ПІДКЛЮЧЕНО — {result.browser} / protocol {result.protocol_version}"
            )
            self.badge.setText("CDP ГОТОВИЙ")
        else:
            self.cdp_status.setText(f"CDP: {result.message}")
            if self.chrome_process and self.chrome_process.poll() is None:
                self.badge.setText("ОЧІКУЄ ДОЗВІЛ")
            elif not self.chrome_process:
                self.badge.setText("НЕ ЗАПУЩЕНО")
        if self.chrome_process and self.chrome_process.poll() is not None:
            self.log.warning("Managed Chrome process exited with code %s", self.chrome_process.returncode)
            self.chrome_process = None
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            self.chrome_status.setText("Chrome: процес завершився")
        elif self.chrome_process:
            self.chrome_status.setText(f"Chrome: запущено (PID {self.chrome_process.pid})")

    def open_remote_debugging(self) -> None:
        import subprocess
        executable = find_chrome(self.chrome_path.text().strip() or None)
        if executable is None:
            QMessageBox.warning(self, "Chrome", "Спочатку вкажіть шлях до chrome.exe.")
            return
        try:
            profile = profile_dir(self.profile.currentText().strip())
            profile.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(
                [str(executable), f"--user-data-dir={profile}",
                 "chrome://inspect/#remote-debugging"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, close_fds=True,
            )
        except OSError as exc:
            QMessageBox.warning(self, "Не вдалося відкрити Chrome", str(exc))

    def closeEvent(self, event) -> None:
        if self.chrome_process and self.chrome_process.poll() is None:
            answer = QMessageBox.question(
                self, "Завершення роботи",
                "Зупинити Chrome, запущений цією утилітою?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
            )
            if answer == QMessageBox.Yes:
                self.stop_chrome()
        self.save_config()
        event.accept()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Antigravity Browser Manager")
    app.setFont(QFont("Segoe UI", 10))
    window = MainWindow()
    window.show()
    return app.exec()
