from __future__ import annotations

import hashlib
import os
import shutil
import webbrowser
from pathlib import Path
from typing import Optional

from PyQt5.QtCore import QRect, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt5.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QStatusBar,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .config import (
    AppConfig,
    LOCAL_THUMB_CACHE_DIR,
    STEAM_META_CACHE_FILE,
    THUMB_CACHE_DIR,
    detect_default_paths,
    has_saved_config,
    list_detected_steam_profiles,
    load_config,
    save_config,
)
from .models import ModItem, SteamWorkshopMeta
from .steam_api import ThumbnailWorker, load_steam_meta_cache
from .sts2_io import save_settings_save, scan_all_mods, sort_mods_by_dependencies

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #11151d;
    color: #e6ecf5;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QWidget {
    color: #e6ecf5;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
}
QFrame#HeaderBar {
    background-color: #171c27;
    border-bottom: 1px solid #262f42;
}
QFrame#FilterBar {
    background-color: #141923;
    border-bottom: 1px solid #222a3b;
}
QFrame#DetailPanel {
    background-color: #161b26;
    border-left: 1px solid #252e40;
}
QFrame#InfoBox {
    background-color: #1c2332;
    border: 1px solid #2a3448;
    border-radius: 10px;
}
QLineEdit, QComboBox {
    background-color: #1c2230;
    border: 1px solid #2d374d;
    border-radius: 8px;
    padding: 7px 12px;
    color: #edf2fa;
    selection-background-color: #3b82f6;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #5b8def;
    background-color: #202838;
}
QComboBox QAbstractItemView {
    background-color: #1c2230;
    border: 1px solid #35415c;
    selection-background-color: #264273;
    color: #edf2fa;
}
QPushButton {
    background-color: #222a3a;
    border: 1px solid #313c54;
    border-radius: 7px;
    padding: 6px 12px;
    color: #e5ebf5;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #2b354a;
    border-color: #465678;
}
QPushButton:pressed {
    background-color: #1c2331;
}
QPushButton:disabled {
    color: #657188;
    background-color: #191f2b;
    border-color: #232b3b;
}
QPushButton[role="primary"] {
    background-color: #2563eb;
    border-color: #3b82f6;
    color: #ffffff;
}
QPushButton[role="primary"]:hover {
    background-color: #1d4ed8;
}
QPushButton[role="success"] {
    background-color: #15803d;
    border-color: #22c55e;
    color: #ffffff;
}
QPushButton[role="success"]:hover {
    background-color: #166534;
}
QPushButton[role="danger"] {
    background-color: #7f1d1d;
    border-color: #b91c1c;
    color: #fee2e2;
}
QPushButton[role="danger"]:hover {
    background-color: #991b1b;
}
QPushButton[role="filter"] {
    background-color: #1a2130;
    border: 1px solid #283247;
    border-radius: 14px;
    padding: 4px 12px;
    color: #a6b3c9;
    font-size: 12px;
}
QPushButton[role="filter"]:hover {
    background-color: #232d42;
    color: #e6ecf5;
}
QPushButton[role="filter"][active="true"] {
    background-color: #264273;
    border-color: #4c82e8;
    color: #ffffff;
    font-weight: 600;
}
QListWidget#ModList {
    background-color: #11151d;
    border: none;
    outline: none;
    padding: 8px;
}
QListWidget#ModList::item {
    background-color: transparent;
    border: none;
    margin: 3px 2px;
}
QListWidget#ModList::item:selected {
    background-color: transparent;
}
QScrollBar:vertical {
    background: #11151d;
    width: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #2b354a;
    border-radius: 5px;
    min-height: 36px;
}
QScrollBar::handle:vertical:hover {
    background: #3d4b69;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #11151d;
    height: 8px;
    margin: 2px;
}
QScrollBar::handle:horizontal {
    background: #2b354a;
    border-radius: 4px;
    min-width: 36px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
QTextBrowser {
    background-color: #151b26;
    border: 1px solid #263044;
    border-radius: 8px;
    padding: 8px;
    color: #cfd8e8;
}
QStatusBar {
    background-color: #151a24;
    border-top: 1px solid #242d3f;
    color: #98a5bc;
    font-size: 12px;
}
QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3c4a66;
    background-color: #1c2230;
}
QCheckBox::indicator:checked {
    background-color: #2563eb;
    border-color: #3b82f6;
}
"""

PALETTE_GRADIENTS = [
    ("#2d3a68", "#1c2440"),
    ("#3b2d68", "#231b40"),
    ("#1f4d4b", "#143030"),
    ("#5c3a21", "#362213"),
    ("#4d2541", "#2e1627"),
    ("#244463", "#16293d"),
]


def make_rounded_pixmap(src: QPixmap, width: int, height: int, radius: int = 8) -> QPixmap:
    """Center-crops src to fill (width, height) and clips with rounded corners."""
    scaled = src.scaled(width, height, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x = max(0, (scaled.width() - width) // 2)
    y = max(0, (scaled.height() - height) // 2)
    cropped = scaled.copy(x, y, width, height)

    out = QPixmap(width, height)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, cropped)
    painter.setClipping(False)
    painter.setPen(QPen(QColor(255, 255, 255, 24), 1))
    painter.drawRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), radius, radius)
    painter.end()
    return out


def make_placeholder_pixmap(title: str, mod_id: str, width: int, height: int, radius: int = 8) -> QPixmap:
    """Draws a crisp gradient monogram tile when no thumbnail is available."""
    digest = hashlib.md5((mod_id or title).encode("utf-8")).digest()
    c1_hex, c2_hex = PALETTE_GRADIENTS[digest[0] % len(PALETTE_GRADIENTS)]

    out = QPixmap(width, height)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.Antialiasing, True)

    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    grad = QLinearGradient(0, 0, width, height)
    grad.setColorAt(0.0, QColor(c1_hex))
    grad.setColorAt(1.0, QColor(c2_hex))
    painter.fillPath(path, QBrush(grad))

    painter.setPen(QPen(QColor(255, 255, 255, 28), 1))
    painter.drawRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), radius, radius)

    clean = (title or mod_id or "?").strip()
    label = clean[:2].upper() if clean.isascii() else clean[:2]
    font = QFont("Microsoft YaHei UI", max(12, min(width, height) // 3), QFont.Bold)
    painter.setFont(font)
    painter.setPen(QColor(235, 242, 255, 215))
    painter.drawText(QRect(0, 0, width, height), Qt.AlignCenter, label)
    painter.end()
    return out


class ToggleSwitch(QAbstractButton):
    """Clean pill-shaped toggle switch."""

    def __init__(self, checked: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(46, 26)

    def sizeHint(self) -> QSize:
        return QSize(46, 26)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        radius = rect.height() / 2.0

        if not self.isEnabled():
            bg = QColor("#2a3242")
            knob = QColor("#647087")
        elif self.isChecked():
            bg = QColor("#22c55e") if not self.underMouse() else QColor("#16a34a")
            knob = QColor("#ffffff")
        else:
            bg = QColor("#374151") if not self.underMouse() else QColor("#4b5563")
            knob = QColor("#d1d5db")

        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(bg))
        painter.drawRoundedRect(rect, radius, radius)

        margin = 3.5
        knob_d = self.height() - margin * 2
        knob_x = (self.width() - margin - knob_d) if self.isChecked() else margin
        painter.setBrush(QBrush(knob))
        painter.drawEllipse(QRectF(knob_x, margin, knob_d, knob_d))
        painter.end()


def make_badge(text: str, bg: str, fg: str, tooltip: str = "") -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"background-color: {bg}; color: {fg}; border-radius: 5px; "
        f"padding: 2px 7px; font-size: 11px; font-weight: 600;"
    )
    if tooltip:
        lbl.setToolTip(tooltip)
    return lbl


class ModListWidget(QListWidget):
    """QListWidget supporting drag-and-drop internal reordering with custom card widgets."""

    order_changed = pyqtSignal(list, object)  # (ordered_unique_keys, moved_key)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ModList")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(22)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)

    def dropEvent(self, event) -> None:
        moved_item = self.currentItem()
        moved_key = moved_item.data(Qt.UserRole) if moved_item else None
        super().dropEvent(event)
        new_keys = [self.item(i).data(Qt.UserRole) for i in range(self.count())]
        # Defer signal slightly so Qt completes its internal drag-drop cleanup cleanly
        QTimer.singleShot(0, lambda: self.order_changed.emit(new_keys, moved_key))


class ModCardWidget(QFrame):
    toggled = pyqtSignal(str, str, bool)  # mod_id, source, new_state

    def __init__(
        self,
        mod: ModItem,
        load_order_num: int,
        prefer_steam_title: bool,
        missing_deps: list[str],
        pixmap: QPixmap,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.mod = mod
        self._selected = False
        self.setObjectName("ModCard")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 12, 8)
        layout.setSpacing(10)

        # Left drag grip + load order index
        grip_col = QVBoxLayout()
        grip_col.setContentsMargins(0, 0, 0, 0)
        grip_col.setSpacing(2)
        grip_col.setAlignment(Qt.AlignCenter)

        grip_lbl = QLabel("⋮⋮")
        grip_lbl.setAlignment(Qt.AlignCenter)
        grip_lbl.setFixedWidth(30)
        grip_lbl.setToolTip("按住拖动调整模组加载顺序")
        grip_lbl.setCursor(Qt.OpenHandCursor)
        grip_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #5b6985;")
        grip_col.addWidget(grip_lbl)

        order_lbl = QLabel(f"#{load_order_num}")
        order_lbl.setAlignment(Qt.AlignCenter)
        order_lbl.setFixedWidth(30)
        order_lbl.setToolTip(f"当前加载顺序：第 {load_order_num} 位")
        order_lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #7e8da8;")
        grip_col.addWidget(order_lbl)
        layout.addLayout(grip_col)

        # Thumbnail
        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(64, 64)
        self.thumb_label.setPixmap(pixmap)
        layout.addWidget(self.thumb_label)

        # Middle info
        mid = QVBoxLayout()
        mid.setContentsMargins(0, 1, 0, 1)
        mid.setSpacing(4)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        primary_title = (
            (mod.steam_title or mod.name or mod.id)
            if prefer_steam_title
            else (mod.name or mod.steam_title or mod.id)
        )
        self.title_label = QLabel(primary_title)
        self.title_label.setStyleSheet("font-size: 14px; font-weight: 700; color: #f0f4fc;")
        self.title_label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        row1.addWidget(self.title_label)

        if mod.version:
            ver_lbl = QLabel(mod.version)
            ver_lbl.setStyleSheet(
                "font-size: 11px; color: #8c9ab5; background: #20283a; border-radius: 4px; padding: 1px 6px;"
            )
            row1.addWidget(ver_lbl)
        row1.addStretch(1)
        mid.addLayout(row1)

        sub_parts: list[str] = []
        alt_title = mod.name if prefer_steam_title else mod.steam_title
        if alt_title and alt_title.strip().lower() != primary_title.strip().lower():
            sub_parts.append(alt_title)
        if mod.author:
            sub_parts.append(f"作者: {mod.author}")
        sub_parts.append(f"ID: {mod.id}")
        self.sub_label = QLabel("  ·  ".join(sub_parts))
        self.sub_label.setStyleSheet("font-size: 12px; color: #8b98b0;")
        mid.addWidget(self.sub_label)

        row3 = QHBoxLayout()
        row3.setSpacing(6)
        if mod.is_workshop:
            row3.addWidget(make_badge(f"创意工坊 {mod.workshop_id}", "#1c3354", "#7cc4ff"))
        else:
            row3.addWidget(make_badge("本地 mods", "#352154", "#d8b4fe"))

        if mod.is_workshop and mod.steam_disabled_locally is True:
            row3.addWidget(
                make_badge(
                    "Steam 本地已禁用",
                    "#4a3112",
                    "#fbbf24",
                    "该模组在 Steam 客户端创意工坊属性中被本地禁用，游戏启动时 Steam 不会加载它；如需启用请先在 Steam 创意工坊设置中勾选。",
                )
            )
        elif mod.is_workshop and mod.steam_subscribed is False:
            row3.addWidget(
                make_badge(
                    "Steam 未订阅",
                    "#2b2f3a",
                    "#9ca3af",
                    "该目录在本地工坊文件夹中存在，但未出现在当前账号的 Steam 订阅列表中。",
                )
            )
        elif mod.is_enabled:
            row3.addWidget(make_badge("下次启动生效", "#143d27", "#4ade80"))

        if mod.is_enabled and missing_deps:
            row3.addWidget(
                make_badge(
                    f"依赖未启: {', '.join(missing_deps[:2])}" + ("…" if len(missing_deps) > 2 else ""),
                    "#4f1d24",
                    "#fda4af",
                    "依赖项未安装或未启用：" + ", ".join(missing_deps),
                )
            )

        row3.addStretch(1)
        mid.addLayout(row3)
        layout.addLayout(mid, 1)

        # Right toggle switch
        right = QVBoxLayout()
        right.setAlignment(Qt.AlignCenter)
        right.setSpacing(3)
        self.switch = ToggleSwitch(checked=mod.is_enabled)
        self.switch.clicked.connect(self._on_switch_clicked)
        right.addWidget(self.switch, 0, Qt.AlignCenter)

        self.state_lbl = QLabel("已启用" if mod.is_enabled else "已禁用")
        self.state_lbl.setAlignment(Qt.AlignCenter)
        self._update_state_label()
        right.addWidget(self.state_lbl)
        layout.addLayout(right)

        self._apply_card_style()

    def _on_switch_clicked(self, checked: bool) -> None:
        self.mod.is_enabled = checked
        self._update_state_label()
        self.toggled.emit(self.mod.id, self.mod.source, checked)

    def _update_state_label(self) -> None:
        if self.mod.is_enabled:
            self.state_lbl.setText("已启用")
            self.state_lbl.setStyleSheet("font-size: 11px; color: #4ade80;")
        else:
            self.state_lbl.setText("已禁用")
            self.state_lbl.setStyleSheet("font-size: 11px; color: #7b879e;")

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self._apply_card_style()

    def set_thumbnail(self, pixmap: QPixmap) -> None:
        self.thumb_label.setPixmap(pixmap)

    def _apply_card_style(self) -> None:
        if self._selected:
            bg = "#212b40"
            border = "#4c82e8"
        elif self.mod.is_enabled and not (self.mod.is_workshop and self.mod.steam_disabled_locally):
            bg = "#181e2b"
            border = "#28344b"
        else:
            bg = "#151923"
            border = "#202736"
        self.setStyleSheet(
            f"QFrame#ModCard {{ background-color: {bg}; border: 1px solid {border}; border-radius: 10px; }}"
            f"QFrame#ModCard:hover {{ border-color: #4b6594; }}"
        )


class SettingsDialog(QDialog):
    cache_cleared = pyqtSignal()

    def __init__(self, cfg: AppConfig, is_first_run_prompt: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("首次启动引导 · 路径与选项设置" if is_first_run_prompt else "路径与选项设置")
        self.setMinimumWidth(720)
        self._cfg = AppConfig(**cfg.__dict__)
        self._status_badges: list[tuple[QLineEdit, QLabel, bool]] = []

        layout = QVBoxLayout(self)
        layout.setSpacing(14)
        layout.setContentsMargins(18, 18, 18, 18)

        if is_first_run_prompt:
            banner = QLabel(
                "未能自动定位到全部游戏或模组路径，请核对下方路径或点击「浏览...」自定义你的模组文件夹。"
            )
            banner.setWordWrap(True)
            banner.setStyleSheet(
                "background-color: #3b2a14; color: #fde68a; border: 1px solid #92400e; "
                "border-radius: 8px; padding: 10px 12px; font-size: 12px;"
            )
            layout.addWidget(banner)

        # Optional multi-account selector if >1 Steam profiles found
        profiles = list_detected_steam_profiles()
        if len(profiles) > 1:
            prof_row = QHBoxLayout()
            prof_lbl = QLabel("检测到多个 Steam 存档账号，快速切换:")
            prof_lbl.setStyleSheet("color: #c2cee0;")
            self.profile_combo = QComboBox()
            for sid, spath in profiles:
                self.profile_combo.addItem(f"SteamID: {sid}", str(spath))
            cur_idx = next((i for i, (_, p) in enumerate(profiles) if str(p) == self._cfg.settings_save_path), 0)
            self.profile_combo.setCurrentIndex(cur_idx)
            self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
            prof_row.addWidget(prof_lbl)
            prof_row.addWidget(self.profile_combo, 1)
            layout.addLayout(prof_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        self.ws_edit = self._add_path_row(
            grid, 0, "Steam 创意工坊目录 (2868840):", self._cfg.workshop_dir, is_dir=True
        )
        self.local_edit = self._add_path_row(
            grid, 1, "游戏本地 mods 目录 (可选):", self._cfg.local_mods_dir, is_dir=True
        )
        self.save_edit = self._add_path_row(
            grid, 2, "游戏配置文件 settings.save:", self._cfg.settings_save_path, is_dir=False
        )
        self.vdf_edit = self._add_path_row(
            grid, 3, "Steam 订阅文件 (可选):", self._cfg.subscriptions_vdf_path, is_dir=False
        )
        layout.addLayout(grid)

        hint_lbl = QLabel(
            "提示：启动时会自动通过 Windows 注册表与 Steam 库配置 (libraryfolders.vdf) 定位路径；"
            "你也可以随时手动指定自定义的工坊目录或本地 mods 文件夹。"
        )
        hint_lbl.setWordWrap(True)
        hint_lbl.setStyleSheet("font-size: 12px; color: #8c9db8;")
        layout.addWidget(hint_lbl)

        self.fetch_cb = QCheckBox("联网获取 Steam 创意工坊缩略图与工坊标题（自动本地缓存）")
        self.fetch_cb.setChecked(self._cfg.fetch_steam_thumbnails)
        layout.addWidget(self.fetch_cb)

        self.prefer_title_cb = QCheckBox("列表优先显示 Steam 创意工坊标题（关闭则优先显示模组内置名称）")
        self.prefer_title_cb.setChecked(self._cfg.prefer_steam_title)
        layout.addWidget(self.prefer_title_cb)

        util_row = QHBoxLayout()
        auto_btn = QPushButton("自动重新检测路径")
        auto_btn.clicked.connect(self._auto_detect)
        clear_btn = QPushButton("清除缩略图缓存")
        clear_btn.clicked.connect(self._clear_cache)
        util_row.addWidget(auto_btn)
        util_row.addWidget(clear_btn)
        util_row.addStretch(1)
        layout.addLayout(util_row)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("保存设置")
        buttons.button(QDialogButtonBox.Save).setProperty("role", "primary")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._refresh_path_badges()

    def _add_path_row(self, grid: QGridLayout, row: int, label_text: str, value: str, is_dir: bool) -> QLineEdit:
        lbl = QLabel(label_text)
        lbl.setStyleSheet("color: #c2cee0;")
        edit = QLineEdit(value)
        status_lbl = QLabel("")
        status_lbl.setFixedWidth(68)
        status_lbl.setAlignment(Qt.AlignCenter)
        btn = QPushButton("浏览...")
        btn.setFixedWidth(74)
        btn.clicked.connect(lambda: self._browse(edit, is_dir))
        edit.textChanged.connect(self._refresh_path_badges)

        grid.addWidget(lbl, row, 0)
        grid.addWidget(edit, row, 1)
        grid.addWidget(status_lbl, row, 2)
        grid.addWidget(btn, row, 3)
        self._status_badges.append((edit, status_lbl, is_dir))
        return edit

    def _refresh_path_badges(self) -> None:
        for edit, badge, is_dir in self._status_badges:
            text = edit.text().strip()
            exists = (Path(text).is_dir() if is_dir else Path(text).is_file()) if text else False
            if exists:
                badge.setText("✔ 已找到")
                badge.setStyleSheet(
                    "background-color: #143d27; color: #4ade80; border-radius: 5px; padding: 2px 6px; font-size: 11px;"
                )
            else:
                badge.setText("未找到")
                badge.setStyleSheet(
                    "background-color: #3b2a14; color: #fbbf24; border-radius: 5px; padding: 2px 6px; font-size: 11px;"
                )

    def _on_profile_changed(self, idx: int) -> None:
        save_path = self.profile_combo.itemData(idx)
        if save_path:
            self.save_edit.setText(str(save_path))

    def _browse(self, edit: QLineEdit, is_dir: bool) -> None:
        start = edit.text().strip() or str(Path.home())
        if is_dir:
            chosen = QFileDialog.getExistingDirectory(self, "选择文件夹", start)
        else:
            chosen, _ = QFileDialog.getOpenFileName(self, "选择文件", start)
        if chosen:
            edit.setText(os.path.normpath(chosen))

    def _auto_detect(self) -> None:
        detected = detect_default_paths()
        if detected.workshop_dir:
            self.ws_edit.setText(detected.workshop_dir)
        if detected.local_mods_dir:
            self.local_edit.setText(detected.local_mods_dir)
        if detected.settings_save_path:
            self.save_edit.setText(detected.settings_save_path)
        if detected.subscriptions_vdf_path:
            self.vdf_edit.setText(detected.subscriptions_vdf_path)
        self._refresh_path_badges()

    def _clear_cache(self) -> None:
        for d in (THUMB_CACHE_DIR, LOCAL_THUMB_CACHE_DIR):
            if d.is_dir():
                shutil.rmtree(d, ignore_errors=True)
                d.mkdir(parents=True, exist_ok=True)
        if STEAM_META_CACHE_FILE.is_file():
            try:
                STEAM_META_CACHE_FILE.unlink()
            except Exception:
                pass
        self.cache_cleared.emit()
        QMessageBox.information(self, "已清除缓存", "缩略图与工坊信息缓存已清除，保存后将重新加载。")

    def get_config(self) -> AppConfig:
        return AppConfig(
            workshop_dir=self.ws_edit.text().strip(),
            local_mods_dir=self.local_edit.text().strip(),
            settings_save_path=self.save_edit.text().strip(),
            subscriptions_vdf_path=self.vdf_edit.text().strip(),
            fetch_steam_thumbnails=self.fetch_cb.isChecked(),
            prefer_steam_title=self.prefer_title_cb.isChecked(),
        )


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("杀戮尖塔 2 模组管理器")
        self.resize(1200, 770)
        self.setMinimumSize(940, 600)

        self._was_first_run = not has_saved_config()
        self.cfg: AppConfig = load_config()
        self.global_mods_enabled: bool = True
        self.all_mods: list[ModItem] = []
        self.filtered_mods: list[ModItem] = []
        self.selected_key: tuple[str, str] | None = None
        self.touched_keys: set[tuple[str, str]] = set()
        self.current_filter: str = "all"
        self.card_widgets: dict[tuple[str, str], ModCardWidget] = {}
        self.pixmap_cache_small: dict[str, QPixmap] = {}
        self.worker: Optional[ThumbnailWorker] = None

        self._build_ui()
        self.reload_mods(force_steam_refresh=False)

        # Guide first-time users only if auto-detection couldn't find key paths
        if self._was_first_run and (not self.cfg.has_valid_mod_source() or not self.cfg.has_valid_settings_save()):
            QTimer.singleShot(250, lambda: self._open_settings(is_first_run_prompt=True))

    def _build_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ---- Header Bar ----
        header = QFrame()
        header.setObjectName("HeaderBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 12, 18, 12)
        header_layout.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel("杀戮尖塔 2 模组管理器")
        title_lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #f5f8ff;")
        self.stats_lbl = QLabel("正在扫描模组...")
        self.stats_lbl.setStyleSheet("font-size: 12px; color: #90a0bc;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(self.stats_lbl)
        header_layout.addLayout(title_col)

        header_layout.addStretch(1)

        master_box = QFrame()
        master_box.setStyleSheet(
            "QFrame { background-color: #1f2636; border: 1px solid #303c54; border-radius: 10px; }"
        )
        master_layout = QHBoxLayout(master_box)
        master_layout.setContentsMargins(12, 6, 12, 6)
        master_layout.setSpacing(10)
        master_lbl = QLabel("游戏模组总开关")
        master_lbl.setToolTip("对应 settings.save 中的 mod_settings.mods_enabled，关闭将禁用游戏内所有模组。")
        master_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #d9e2f2; border: none;")
        self.master_switch = ToggleSwitch(checked=True)
        self.master_switch.clicked.connect(self._on_master_toggled)
        master_layout.addWidget(master_lbl)
        master_layout.addWidget(self.master_switch)
        header_layout.addWidget(master_box)

        refresh_btn = QPushButton("刷新列表")
        refresh_btn.clicked.connect(lambda: self.reload_mods(force_steam_refresh=False))
        header_layout.addWidget(refresh_btn)

        thumb_btn = QPushButton("更新缩略图")
        thumb_btn.setToolTip("重新向 Steam 创意工坊拉取最新缩略图与标题")
        thumb_btn.clicked.connect(lambda: self.reload_mods(force_steam_refresh=True))
        header_layout.addWidget(thumb_btn)

        settings_btn = QPushButton("路径设置")
        settings_btn.setToolTip("自动检测或自定义模组文件夹与配置文件路径")
        settings_btn.clicked.connect(lambda: self._open_settings(is_first_run_prompt=False))
        header_layout.addWidget(settings_btn)

        root_layout.addWidget(header)

        # ---- Filter & Search Bar ----
        fbar = QFrame()
        fbar.setObjectName("FilterBar")
        fbar_vbox = QVBoxLayout(fbar)
        fbar_vbox.setContentsMargins(18, 9, 18, 9)
        fbar_vbox.setSpacing(8)

        # Row 1: Search + Order/Batch Actions
        fbar_row1 = QHBoxLayout()
        fbar_row1.setSpacing(10)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("搜索模组名称、工坊标题、ID 或作者...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumWidth(260)
        self.search_input.setMaximumWidth(440)
        self.search_input.textChanged.connect(self._apply_filters)
        fbar_row1.addWidget(self.search_input, 1)

        drag_hint = QLabel("拖动卡片可调整加载顺序（从上到下加载）")
        drag_hint.setStyleSheet("font-size: 12px; color: #75849e;")
        fbar_row1.addWidget(drag_hint)

        fbar_row1.addStretch(1)

        dep_sort_btn = QPushButton("按依赖自动排序")
        dep_sort_btn.setToolTip("自动将前置依赖排到依赖它们的模组之前，其余模组保持当前相对顺序，并写入 settings.save")
        dep_sort_btn.clicked.connect(self._auto_sort_by_dependencies)
        fbar_row1.addWidget(dep_sort_btn)

        enable_all_btn = QPushButton("当前列表全开")
        enable_all_btn.setToolTip("启用当前筛选列表中的所有模组")
        enable_all_btn.clicked.connect(lambda: self._batch_toggle(True))
        fbar_row1.addWidget(enable_all_btn)

        disable_all_btn = QPushButton("当前列表全关")
        disable_all_btn.setToolTip("禁用当前筛选列表中的所有模组")
        disable_all_btn.clicked.connect(lambda: self._batch_toggle(False))
        fbar_row1.addWidget(disable_all_btn)
        fbar_vbox.addLayout(fbar_row1)

        # Row 2: Filter Pills
        fbar_row2 = QHBoxLayout()
        fbar_row2.setSpacing(8)

        self.filter_buttons: dict[str, QPushButton] = {}
        for key, text in [
            ("all", "全部"),
            ("enabled", "已启用"),
            ("disabled", "已禁用"),
            ("steam_active", "Steam 可加载"),
            ("steam_disabled", "Steam 本地禁用"),
            ("local", "本地 mods"),
        ]:
            btn = QPushButton(text)
            btn.setProperty("role", "filter")
            btn.setProperty("active", key == "all")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            fbar_row2.addWidget(btn)
            self.filter_buttons[key] = btn

        fbar_row2.addStretch(1)
        fbar_vbox.addLayout(fbar_row2)

        root_layout.addWidget(fbar)

        # ---- Main Split Content ----
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        self.mod_list = ModListWidget()
        self.mod_list.currentRowChanged.connect(self._on_row_selected)
        self.mod_list.order_changed.connect(self._on_list_reordered)
        splitter.addWidget(self.mod_list)

        # Right Detail Panel
        self.detail_panel = QFrame()
        self.detail_panel.setObjectName("DetailPanel")
        self.detail_panel.setMinimumWidth(340)
        detail_outer = QVBoxLayout(self.detail_panel)
        detail_outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")

        detail_body = QWidget()
        detail_body.setStyleSheet("background: transparent;")
        self.detail_layout = QVBoxLayout(detail_body)
        self.detail_layout.setContentsMargins(16, 16, 16, 16)
        self.detail_layout.setSpacing(12)

        self.detail_thumb = QLabel()
        self.detail_thumb.setFixedSize(280, 158)
        self.detail_thumb.setAlignment(Qt.AlignCenter)
        self.detail_layout.addWidget(self.detail_thumb, 0, Qt.AlignHCenter)

        self.detail_title = QLabel("请选择一个模组")
        self.detail_title.setWordWrap(True)
        self.detail_title.setStyleSheet("font-size: 17px; font-weight: 700; color: #f4f7ff;")
        self.detail_layout.addWidget(self.detail_title)

        self.detail_alt_title = QLabel("")
        self.detail_alt_title.setWordWrap(True)
        self.detail_alt_title.setStyleSheet("font-size: 12px; color: #8c9db8;")
        self.detail_alt_title.hide()
        self.detail_layout.addWidget(self.detail_alt_title)

        # Status + toggle + load order fine-tune box
        self.status_box = QFrame()
        self.status_box.setObjectName("InfoBox")
        status_box_layout = QVBoxLayout(self.status_box)
        status_box_layout.setContentsMargins(12, 10, 12, 10)
        status_box_layout.setSpacing(8)

        toggle_row = QHBoxLayout()
        self.detail_status_lbl = QLabel("")
        self.detail_status_lbl.setWordWrap(True)
        self.detail_toggle_btn = QPushButton("启用")
        self.detail_toggle_btn.setFixedWidth(88)
        self.detail_toggle_btn.clicked.connect(self._toggle_selected_mod)
        toggle_row.addWidget(self.detail_status_lbl, 1)
        toggle_row.addWidget(self.detail_toggle_btn)
        status_box_layout.addLayout(toggle_row)

        order_row = QHBoxLayout()
        order_row.setSpacing(6)
        self.detail_order_lbl = QLabel("加载顺序: -")
        self.detail_order_lbl.setStyleSheet("font-size: 12px; color: #9fb0cc;")
        self.move_top_btn = QPushButton("置顶")
        self.move_top_btn.setFixedWidth(52)
        self.move_top_btn.clicked.connect(lambda: self._move_selected_order("top"))
        self.move_up_btn = QPushButton("↑")
        self.move_up_btn.setFixedWidth(34)
        self.move_up_btn.setToolTip("加载顺序上移一位")
        self.move_up_btn.clicked.connect(lambda: self._move_selected_order("up"))
        self.move_down_btn = QPushButton("↓")
        self.move_down_btn.setFixedWidth(34)
        self.move_down_btn.setToolTip("加载顺序下移一位")
        self.move_down_btn.clicked.connect(lambda: self._move_selected_order("down"))
        order_row.addWidget(self.detail_order_lbl, 1)
        order_row.addWidget(self.move_top_btn)
        order_row.addWidget(self.move_up_btn)
        order_row.addWidget(self.move_down_btn)
        status_box_layout.addLayout(order_row)

        self.detail_steam_note = QLabel("")
        self.detail_steam_note.setWordWrap(True)
        self.detail_steam_note.setStyleSheet("font-size: 12px; color: #fbbf24;")
        self.detail_steam_note.hide()
        status_box_layout.addWidget(self.detail_steam_note)
        self.detail_layout.addWidget(self.status_box)

        # Metadata box
        self.meta_box = QFrame()
        self.meta_box.setObjectName("InfoBox")
        self.meta_grid = QGridLayout(self.meta_box)
        self.meta_grid.setContentsMargins(12, 10, 12, 10)
        self.meta_grid.setHorizontalSpacing(10)
        self.meta_grid.setVerticalSpacing(6)
        self.meta_values: dict[str, QLabel] = {}
        for idx, (field_key, label_text) in enumerate(
            [
                ("id", "模组 ID"),
                ("version", "版本"),
                ("author", "作者"),
                ("source", "来源"),
                ("workshop_id", "工坊 ID"),
                ("min_game", "最低游戏版本"),
                ("gameplay", "影响玩法"),
            ]
        ):
            k_lbl = QLabel(label_text)
            k_lbl.setStyleSheet("font-size: 12px; color: #7e8da8;")
            v_lbl = QLabel("-")
            v_lbl.setWordWrap(True)
            v_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v_lbl.setStyleSheet("font-size: 12px; color: #e2e8f4;")
            self.meta_grid.addWidget(k_lbl, idx, 0, Qt.AlignTop)
            self.meta_grid.addWidget(v_lbl, idx, 1)
            self.meta_values[field_key] = v_lbl
        self.detail_layout.addWidget(self.meta_box)

        # Dependencies box
        self.deps_box = QFrame()
        self.deps_box.setObjectName("InfoBox")
        deps_layout = QVBoxLayout(self.deps_box)
        deps_layout.setContentsMargins(12, 10, 12, 10)
        deps_layout.setSpacing(6)
        deps_hdr = QLabel("前置依赖")
        deps_hdr.setStyleSheet("font-size: 12px; font-weight: 700; color: #c7d3e8;")
        deps_layout.addWidget(deps_hdr)
        self.deps_content = QLabel("无前置依赖")
        self.deps_content.setWordWrap(True)
        self.deps_content.setStyleSheet("font-size: 12px; color: #95a4bd;")
        deps_layout.addWidget(self.deps_content)
        self.enable_deps_btn = QPushButton("一键启用已安装的缺失依赖")
        self.enable_deps_btn.setProperty("role", "primary")
        self.enable_deps_btn.clicked.connect(self._enable_missing_deps_for_selected)
        self.enable_deps_btn.hide()
        deps_layout.addWidget(self.enable_deps_btn)
        self.detail_layout.addWidget(self.deps_box)

        # Description
        desc_hdr = QLabel("模组简介")
        desc_hdr.setStyleSheet("font-size: 12px; font-weight: 700; color: #c7d3e8;")
        self.detail_layout.addWidget(desc_hdr)
        self.detail_desc = QTextBrowser()
        self.detail_desc.setOpenExternalLinks(True)
        self.detail_desc.setMinimumHeight(96)
        self.detail_desc.setMaximumHeight(170)
        self.detail_layout.addWidget(self.detail_desc)

        # Action buttons
        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        self.open_dir_btn = QPushButton("打开模组目录")
        self.open_dir_btn.clicked.connect(self._open_selected_mod_dir)
        self.open_ws_btn = QPushButton("打开创意工坊")
        self.open_ws_btn.clicked.connect(self._open_selected_workshop_page)
        act_row.addWidget(self.open_dir_btn)
        act_row.addWidget(self.open_ws_btn)
        self.detail_layout.addLayout(act_row)

        open_save_btn = QPushButton("打开 settings.save 所在目录")
        open_save_btn.clicked.connect(self._open_settings_dir)
        self.detail_layout.addWidget(open_save_btn)

        self.detail_layout.addStretch(1)
        scroll.setWidget(detail_body)
        detail_outer.addWidget(scroll)
        splitter.addWidget(self.detail_panel)

        splitter.setSizes([780, 410])
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        root_layout.addWidget(splitter, 1)

        self.setCentralWidget(central)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("就绪")

    # ---- Data Loading & Persistence ----

    def reload_mods(self, force_steam_refresh: bool = False) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(1500)

        self.global_mods_enabled, self.all_mods = scan_all_mods(self.cfg)
        self.master_switch.setChecked(self.global_mods_enabled)
        self.pixmap_cache_small.clear()

        steam_cache = load_steam_meta_cache()
        for m in self.all_mods:
            if m.workshop_id and m.workshop_id in steam_cache:
                meta = steam_cache[m.workshop_id]
                m.steam_title = meta.title
                m.steam_preview_url = meta.preview_url

        self._update_stats()
        self._apply_filters()

        if not self.all_mods:
            self.status_bar.showMessage("未扫描到模组，请点击右上角「路径设置」检查或自定义模组文件夹。")
            return

        self.worker = ThumbnailWorker(
            self.all_mods,
            fetch_steam=self.cfg.fetch_steam_thumbnails,
            force_refresh=force_steam_refresh,
            parent=self,
        )
        self.worker.meta_updated.connect(self._on_steam_meta_updated)
        self.worker.thumb_ready.connect(self._on_thumb_ready)
        self.worker.progress.connect(self.status_bar.showMessage)
        self.worker.finished_ok.connect(self.status_bar.showMessage)
        self.worker.start()

    def _persist_settings(self, message: str = "", save_full_order: bool = False) -> bool:
        try:
            save_settings_save(
                self.cfg.settings_save_path,
                self.global_mods_enabled,
                self.all_mods,
                self.touched_keys,
                save_full_order=save_full_order,
            )
            self._update_stats()
            self.status_bar.showMessage(message or "已自动保存至 settings.save", 5000)
            return True
        except Exception as exc:
            QMessageBox.critical(self, "保存失败", f"写入 settings.save 失败：\n{exc}")
            return False

    # ---- Drag-and-Drop & Load Order ----

    def _on_list_reordered(self, new_visible_keys: list[tuple[str, str]], moved_key) -> None:
        if not new_visible_keys:
            return
        by_key = {m.unique_key: m for m in self.all_mods}
        visible_set = set(new_visible_keys)

        # Find current global slots occupied by the visible mods
        visible_slots = [idx for idx, m in enumerate(self.all_mods) if m.unique_key in visible_set]
        if len(visible_slots) != len(new_visible_keys):
            return

        new_all = list(self.all_mods)
        changed = False
        for slot_idx, key in zip(visible_slots, new_visible_keys):
            target_mod = by_key[key]
            if new_all[slot_idx].unique_key != key:
                changed = True
            new_all[slot_idx] = target_mod

        if moved_key in by_key:
            self.selected_key = moved_key

        if changed:
            self.all_mods = new_all
            moved_name = by_key[moved_key].display_name if moved_key in by_key else "模组"
            new_pos = (
                next((i + 1 for i, m in enumerate(self.all_mods) if m.unique_key == moved_key), 0)
                if moved_key in by_key
                else 0
            )
            msg = (
                f"已将「{moved_name}」移至第 #{new_pos} 位并写入 settings.save"
                if new_pos
                else "已更新模组加载顺序并写入 settings.save"
            )
            self._persist_settings(msg, save_full_order=True)

        # Always re-render after InternalMove because Qt detaches custom item widgets on drop
        self._apply_filters()

    def _move_selected_order(self, direction: str) -> None:
        if not self.selected_key:
            return
        cur_idx = next((i for i, m in enumerate(self.all_mods) if m.unique_key == self.selected_key), -1)
        if cur_idx < 0:
            return

        if direction == "top":
            new_idx = 0
        elif direction == "up":
            new_idx = max(0, cur_idx - 1)
        elif direction == "down":
            new_idx = min(len(self.all_mods) - 1, cur_idx + 1)
        else:
            return

        if new_idx == cur_idx:
            return

        mod = self.all_mods.pop(cur_idx)
        self.all_mods.insert(new_idx, mod)
        self._persist_settings(
            f"已将「{mod.display_name}」移至第 #{new_idx + 1} 位并写入 settings.save",
            save_full_order=True,
        )
        self._apply_filters()

    def _auto_sort_by_dependencies(self) -> None:
        if len(self.all_mods) <= 1:
            return
        sorted_mods = sort_mods_by_dependencies(self.all_mods)
        if [m.unique_key for m in sorted_mods] == [m.unique_key for m in self.all_mods]:
            self.status_bar.showMessage("当前加载顺序已满足所有前置依赖，无需调整", 4000)
            return
        self.all_mods = sorted_mods
        self._persist_settings("已按前置依赖自动排好加载顺序并写入 settings.save", save_full_order=True)
        self._apply_filters()

    # ---- Thumbnail Helpers ----

    def _get_mod_thumb_path(self, mod: ModItem) -> str:
        if mod.cached_thumb_path and Path(mod.cached_thumb_path).is_file():
            return mod.cached_thumb_path
        if mod.local_thumb_path and Path(mod.local_thumb_path).is_file():
            return mod.local_thumb_path
        return ""

    def _get_small_pixmap(self, mod: ModItem) -> QPixmap:
        thumb_path = self._get_mod_thumb_path(mod)
        if thumb_path:
            cached = self.pixmap_cache_small.get(thumb_path)
            if cached is not None:
                return cached
            src = QPixmap(thumb_path)
            if not src.isNull():
                rounded = make_rounded_pixmap(src, 64, 64, radius=8)
                self.pixmap_cache_small[thumb_path] = rounded
                return rounded
        return make_placeholder_pixmap(mod.display_name, mod.id, 64, 64, radius=8)

    def _get_large_pixmap(self, mod: ModItem) -> QPixmap:
        thumb_path = self._get_mod_thumb_path(mod)
        if thumb_path:
            src = QPixmap(thumb_path)
            if not src.isNull():
                return make_rounded_pixmap(src, 280, 158, radius=10)
        return make_placeholder_pixmap(mod.display_name, mod.id, 280, 158, radius=10)

    def _on_steam_meta_updated(self, cache: dict[str, SteamWorkshopMeta]) -> None:
        changed = False
        for m in self.all_mods:
            if m.workshop_id and m.workshop_id in cache:
                meta = cache[m.workshop_id]
                if m.steam_title != meta.title or m.steam_preview_url != meta.preview_url:
                    m.steam_title = meta.title
                    m.steam_preview_url = meta.preview_url
                    changed = True
        if changed:
            self._apply_filters()

    def _on_thumb_ready(self, mod_id: str, source: str, file_path: str) -> None:
        key = (mod_id, source)
        target: ModItem | None = None
        for m in self.all_mods:
            if m.unique_key == key:
                target = m
                break
        if target is None:
            return

        if str(THUMB_CACHE_DIR) in file_path:
            target.cached_thumb_path = file_path
        else:
            target.local_thumb_path = file_path

        self.pixmap_cache_small.pop(file_path, None)
        card = self.card_widgets.get(key)
        if card is not None:
            card.set_thumbnail(self._get_small_pixmap(target))
        if self.selected_key == key:
            self.detail_thumb.setPixmap(self._get_large_pixmap(target))

    # ---- Dependencies Helper ----

    def _get_missing_deps(self, mod: ModItem) -> list[str]:
        if not mod.dependencies:
            return []
        enabled_ids = {m.id for m in self.all_mods if m.is_enabled}
        return [dep.id for dep in mod.dependencies if dep.id not in enabled_ids]

    # ---- Filtering & Rendering ----

    def _set_filter(self, filter_key: str) -> None:
        self.current_filter = filter_key
        for k, btn in self.filter_buttons.items():
            btn.setProperty("active", k == filter_key)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._apply_filters()

    def _apply_filters(self) -> None:
        query = self.search_input.text().strip().lower()
        filtered: list[ModItem] = []

        for m in self.all_mods:
            if self.current_filter == "enabled" and not m.is_enabled:
                continue
            elif self.current_filter == "disabled" and m.is_enabled:
                continue
            elif self.current_filter == "steam_active":
                if m.is_workshop and (m.steam_disabled_locally is True or m.steam_subscribed is False):
                    continue
            elif self.current_filter == "steam_disabled":
                if not (m.is_workshop and m.steam_disabled_locally is True):
                    continue
            elif self.current_filter == "local":
                if m.is_workshop:
                    continue

            if query:
                haystack = " ".join(
                    [m.name, m.steam_title, m.id, m.author, m.workshop_id, m.description]
                ).lower()
                if query not in haystack:
                    continue
            filtered.append(m)

        self.filtered_mods = filtered
        self._render_list()

    def _render_list(self) -> None:
        prev_selected = self.selected_key
        prev_scroll = self.mod_list.verticalScrollBar().value()
        global_order_map = {m.unique_key: i + 1 for i, m in enumerate(self.all_mods)}

        self.mod_list.blockSignals(True)
        self.mod_list.clear()
        self.card_widgets.clear()

        select_row = -1
        for idx, mod in enumerate(self.filtered_mods):
            item = QListWidgetItem(self.mod_list)
            item.setData(Qt.UserRole, mod.unique_key)
            item.setSizeHint(QSize(0, 88))
            card = ModCardWidget(
                mod=mod,
                load_order_num=global_order_map.get(mod.unique_key, idx + 1),
                prefer_steam_title=self.cfg.prefer_steam_title,
                missing_deps=self._get_missing_deps(mod),
                pixmap=self._get_small_pixmap(mod),
            )
            card.toggled.connect(self._on_mod_toggled)
            self.mod_list.setItemWidget(item, card)
            self.card_widgets[mod.unique_key] = card
            if mod.unique_key == prev_selected:
                select_row = idx

        self.mod_list.blockSignals(False)

        if self.filtered_mods:
            if select_row < 0:
                select_row = 0
            self.mod_list.setCurrentRow(select_row)
            self._on_row_selected(select_row)
            self.mod_list.verticalScrollBar().setValue(prev_scroll)
        else:
            self.selected_key = None
            self._render_empty_detail()

    def _update_stats(self) -> None:
        total = len(self.all_mods)
        enabled = sum(1 for m in self.all_mods if m.is_enabled)
        effective = sum(1 for m in self.all_mods if m.effective_loaded_by_game)
        steam_dis = sum(1 for m in self.all_mods if m.is_workshop and m.steam_disabled_locally is True)

        if not self.global_mods_enabled:
            self.stats_lbl.setText(f"⚠ 游戏模组总开关已关闭 · 共 {total} 个模组（配置已启用 {enabled} 个）")
            self.stats_lbl.setStyleSheet("font-size: 12px; color: #f59e0b;")
        else:
            extra = f" · Steam 本地禁用 {steam_dis} 个" if steam_dis else ""
            self.stats_lbl.setText(f"共 {total} 个模组 · 已启用 {enabled} 个 · 下次启动实际生效 {effective} 个{extra}")
            self.stats_lbl.setStyleSheet("font-size: 12px; color: #90a0bc;")

        counts = {
            "all": total,
            "enabled": enabled,
            "disabled": total - enabled,
            "steam_active": sum(
                1
                for m in self.all_mods
                if not (m.is_workshop and (m.steam_disabled_locally is True or m.steam_subscribed is False))
            ),
            "steam_disabled": steam_dis,
            "local": sum(1 for m in self.all_mods if not m.is_workshop),
        }
        labels = {
            "all": "全部",
            "enabled": "已启用",
            "disabled": "已禁用",
            "steam_active": "Steam 可加载",
            "steam_disabled": "Steam 本地禁用",
            "local": "本地 mods",
        }
        for k, btn in self.filter_buttons.items():
            btn.setText(f"{labels[k]} ({counts[k]})")

    # ---- Selection & Detail Panel ----

    def _on_row_selected(self, row: int) -> None:
        for card in self.card_widgets.values():
            card.set_selected(False)
        if row < 0 or row >= len(self.filtered_mods):
            self.selected_key = None
            self._render_empty_detail()
            return
        mod = self.filtered_mods[row]
        self.selected_key = mod.unique_key
        card = self.card_widgets.get(mod.unique_key)
        if card:
            card.set_selected(True)
        self._render_detail(mod)

    def _render_empty_detail(self) -> None:
        self.detail_thumb.setPixmap(make_placeholder_pixmap("STS2", "empty", 280, 158, radius=10))
        self.detail_title.setText("没有匹配的模组")
        self.detail_alt_title.hide()
        self.detail_status_lbl.setText("调整搜索词或筛选条件查看模组")
        self.detail_toggle_btn.setEnabled(False)
        self.detail_order_lbl.setText("加载顺序: -")
        self.move_top_btn.setEnabled(False)
        self.move_up_btn.setEnabled(False)
        self.move_down_btn.setEnabled(False)
        self.detail_steam_note.hide()
        for lbl in self.meta_values.values():
            lbl.setText("-")
        self.deps_content.setText("-")
        self.enable_deps_btn.hide()
        self.detail_desc.setPlainText("")
        self.open_dir_btn.setEnabled(False)
        self.open_ws_btn.setEnabled(False)

    def _render_detail(self, mod: ModItem) -> None:
        self.detail_thumb.setPixmap(self._get_large_pixmap(mod))

        primary = (mod.steam_title or mod.name) if self.cfg.prefer_steam_title else (mod.name or mod.steam_title)
        alt = mod.name if self.cfg.prefer_steam_title else mod.steam_title
        self.detail_title.setText(primary or mod.id)
        if alt and alt.strip().lower() != (primary or "").strip().lower():
            prefix = "模组内置名称: " if self.cfg.prefer_steam_title else "Steam 工坊标题: "
            self.detail_alt_title.setText(prefix + alt)
            self.detail_alt_title.show()
        else:
            self.detail_alt_title.hide()

        self.detail_toggle_btn.setEnabled(True)
        if mod.is_enabled:
            self.detail_status_lbl.setText("游戏配置状态：已启用")
            self.detail_status_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #4ade80;")
            self.detail_toggle_btn.setText("点击禁用")
            self.detail_toggle_btn.setProperty("role", "danger")
        else:
            self.detail_status_lbl.setText("游戏配置状态：已禁用")
            self.detail_status_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #94a3b8;")
            self.detail_toggle_btn.setText("点击启用")
            self.detail_toggle_btn.setProperty("role", "success")
        self.detail_toggle_btn.style().unpolish(self.detail_toggle_btn)
        self.detail_toggle_btn.style().polish(self.detail_toggle_btn)

        # Load order display & controls
        order_idx = next((i for i, m in enumerate(self.all_mods) if m.unique_key == mod.unique_key), -1)
        total = len(self.all_mods)
        if order_idx >= 0:
            self.detail_order_lbl.setText(f"加载顺序: 第 #{order_idx + 1} / {total} 位")
            self.move_top_btn.setEnabled(order_idx > 0)
            self.move_up_btn.setEnabled(order_idx > 0)
            self.move_down_btn.setEnabled(order_idx < total - 1)
        else:
            self.detail_order_lbl.setText("加载顺序: -")
            self.move_top_btn.setEnabled(False)
            self.move_up_btn.setEnabled(False)
            self.move_down_btn.setEnabled(False)

        if mod.is_workshop and mod.steam_disabled_locally is True:
            self.detail_steam_note.setText(
                "⚠ Steam 客户端当前将该工坊模组设为「本地禁用」，游戏启动时不会加载它。"
                "如需在游戏中使用，请先在 Steam -> 游戏属性 -> 创意工坊 中勾选启用。"
            )
            self.detail_steam_note.show()
        elif mod.is_workshop and mod.steam_subscribed is False:
            self.detail_steam_note.setText("⚠ 本地存在该工坊文件夹，但当前账号未订阅此模组，游戏启动时不会加载。")
            self.detail_steam_note.show()
        elif not self.global_mods_enabled:
            self.detail_steam_note.setText("⚠ 顶部的「游戏模组总开关」当前为关闭状态，所有模组均不会加载。")
            self.detail_steam_note.show()
        else:
            self.detail_steam_note.hide()

        self.meta_values["id"].setText(mod.id)
        self.meta_values["version"].setText(mod.version or "-")
        self.meta_values["author"].setText(mod.author or "-")
        self.meta_values["source"].setText("Steam 创意工坊" if mod.is_workshop else "游戏本地 mods 目录")
        self.meta_values["workshop_id"].setText(mod.workshop_id or "-")
        self.meta_values["min_game"].setText(mod.min_game_version or "-")
        if mod.affects_gameplay is True:
            self.meta_values["gameplay"].setText("是（影响联机一致性）")
        elif mod.affects_gameplay is False:
            self.meta_values["gameplay"].setText("否（纯视觉/辅助）")
        else:
            self.meta_values["gameplay"].setText("-")

        if not mod.dependencies:
            self.deps_content.setText("无前置依赖")
            self.enable_deps_btn.hide()
        else:
            installed_by_id = {m.id: m for m in self.all_mods}
            lines: list[str] = []
            can_auto_enable = False
            for dep in mod.dependencies:
                ver_txt = f" (>= {dep.min_version})" if dep.min_version else ""
                found = installed_by_id.get(dep.id)
                if found and found.is_enabled:
                    lines.append(f"✔ {dep.id}{ver_txt} — 已启用")
                elif found and not found.is_enabled:
                    lines.append(f"⚠ {dep.id}{ver_txt} — 已安装但未启用")
                    can_auto_enable = True
                else:
                    lines.append(f"✖ {dep.id}{ver_txt} — 未找到")
            self.deps_content.setText("\n".join(lines))
            self.enable_deps_btn.setVisible(can_auto_enable)

        self.detail_desc.setPlainText(mod.description.strip() or "（该模组未填写简介）")
        self.open_dir_btn.setEnabled(Path(mod.mod_dir).is_dir())
        self.open_ws_btn.setEnabled(bool(mod.workshop_id))

    # ---- Toggle Handlers ----

    def _on_master_toggled(self, checked: bool) -> None:
        self.global_mods_enabled = checked
        self._persist_settings("已开启游戏模组总开关" if checked else "已关闭游戏模组总开关")
        if self.selected_key:
            for m in self.all_mods:
                if m.unique_key == self.selected_key:
                    self._render_detail(m)
                    break

    def _on_mod_toggled(self, mod_id: str, source: str, checked: bool) -> None:
        key = (mod_id, source)
        self.touched_keys.add(key)
        target: ModItem | None = None
        for m in self.all_mods:
            if m.unique_key == key:
                m.is_enabled = checked
                target = m
                break
        if target is None:
            return
        action = "启用" if checked else "禁用"
        self._persist_settings(f"已{action}「{target.display_name}」并写入 settings.save")
        self._apply_filters()

    def _toggle_selected_mod(self) -> None:
        if not self.selected_key:
            return
        for m in self.all_mods:
            if m.unique_key == self.selected_key:
                self._on_mod_toggled(m.id, m.source, not m.is_enabled)
                return

    def _enable_missing_deps_for_selected(self) -> None:
        if not self.selected_key:
            return
        target = next((m for m in self.all_mods if m.unique_key == self.selected_key), None)
        if not target:
            return
        installed_by_id = {m.id: m for m in self.all_mods}
        changed: list[str] = []
        for dep in target.dependencies:
            found = installed_by_id.get(dep.id)
            if found and not found.is_enabled:
                found.is_enabled = True
                self.touched_keys.add(found.unique_key)
                changed.append(found.display_name)
        if changed:
            self._persist_settings(f"已启用依赖: {', '.join(changed)}")
            self._apply_filters()

    def _batch_toggle(self, enable: bool) -> None:
        targets = [m for m in self.filtered_mods if m.is_enabled != enable]
        if not targets:
            self.status_bar.showMessage("当前列表中没有需要更改状态的模组", 3000)
            return
        action_txt = "启用" if enable else "禁用"
        if len(targets) > 5:
            ans = QMessageBox.question(
                self,
                f"确认批量{action_txt}",
                f"确定要{action_txt}当前筛选列表中的 {len(targets)} 个模组吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if ans != QMessageBox.Yes:
                return
        for m in targets:
            m.is_enabled = enable
            self.touched_keys.add(m.unique_key)
        self._persist_settings(f"已批量{action_txt} {len(targets)} 个模组并保存至 settings.save")
        self._apply_filters()

    # ---- Utility Actions ----

    def _open_selected_mod_dir(self) -> None:
        if not self.selected_key:
            return
        mod = next((m for m in self.all_mods if m.unique_key == self.selected_key), None)
        if mod and Path(mod.mod_dir).is_dir():
            os.startfile(mod.mod_dir)

    def _open_selected_workshop_page(self) -> None:
        if not self.selected_key:
            return
        mod = next((m for m in self.all_mods if m.unique_key == self.selected_key), None)
        if mod and mod.workshop_id:
            webbrowser.open(f"https://steamcommunity.com/sharedfiles/filedetails/?id={mod.workshop_id}")

    def _open_settings_dir(self) -> None:
        if self.cfg.settings_save_path:
            parent = Path(self.cfg.settings_save_path).parent
            if parent.is_dir():
                os.startfile(str(parent))
                return
        QMessageBox.warning(self, "未找到路径", "请先在「路径设置」中配置有效的 settings.save 路径。")

    def _open_settings(self, is_first_run_prompt: bool = False) -> None:
        dlg = SettingsDialog(self.cfg, is_first_run_prompt=is_first_run_prompt, parent=self)
        cache_was_cleared = False

        def _mark_cleared() -> None:
            nonlocal cache_was_cleared
            cache_was_cleared = True

        dlg.cache_cleared.connect(_mark_cleared)
        if dlg.exec_() == QDialog.Accepted:
            self.cfg = dlg.get_config()
            save_config(self.cfg)
            self.reload_mods(force_steam_refresh=cache_was_cleared)

    def closeEvent(self, event) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(1500)
        super().closeEvent(event)
