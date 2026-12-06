"""Personal Vehicle Coding Center, Companion Tools Hub, and UDS Pro Workspace."""
from __future__ import annotations

import csv
import json
import sqlite3
import subprocess
import sys
from html import escape
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app import icons, theme
from app.i18n import pick
from app.pages.live_dialog import LiveDialog
from app.personal import session_log
from app.personal.access import password_matches
from app.personal.bench import BenchWidget
from app.personal.catalog import discover, read_recording
from app.personal.coding_bytes import (
    byte_bit_matrix,
    bytes_to_hex,
    hex_to_bytes,
    list_backup_snapshots,
    parse_abt_file,
    toggle_bit,
)
from app.personal.coding_executor import (
    DEMO_UDS_CAPABILITIES,
    CapabilitySpec,
    PreparedAction,
    WriteOutcomeError,
    execute_uds_action,
    matching_capabilities,
    prepare_uds_action,
    restore_uds_action,
)
from app.personal.coding_packs import (
    PUBLIC_READONLY_DID_SETS,
    approval_problem,
    approve_for_live,
    discover_supported_dids,
    export_pack_template,
    install_coding_pack,
    live_capabilities,
    live_scan_targets,
    load_installed_packs,
    load_live_approvals,
)
from app.personal.companion_tools import (
    COMPANION_CATALOG,
    CompanionTool,
    audit_post_change_dtcs,
    compare_before_after_abt,
    detect_installed_executable,
    recommend_companion_tool,
    run_preflight_and_release_port,
)
from app.personal.module_inventory import load_inventory, parse_inventory
from app.personal.scan_worker import run_reader
try:    # the ported 0x27 unlock algorithms stay in the source tree but not in the EXE (plan of 6 Dec 2026, phase 1)
    from app.personal.security_providers import (
        compute_key,
        find_security_records,
        install_unlockecu_db,
        load_installed_unlockecu_db,
        summarize_unlock_capabilities,
    )
    UNLOCK_ALGORITHMS = True
except ImportError:
    UNLOCK_ALGORITHMS = False
from app.personal.setting_learner import (
    Snapshot,
    candidate_dids,
    is_single_setting,
    learned_option,
    learned_pack,
    module_fingerprint,
    module_identity,
    save_learned,
)
from app.personal.setting_learner import diff as learn_diff
from app.personal.setting_learner import snapshot as learn_snapshot
from app.personal.uds_client import (
    DEFAULT_ECU_TARGETS,
    Elm327Transport,
    SimulatedUdsTransport,
    UdsClient,
    UdsNegativeResponse,
    UdsTransportError,
    _sim_compute_test_key,
    decode_ascii_did,
    list_serial_ports,
    probe_uds_adapter,
    scan_modules_uds,
)
from app.widgets.common import Card, Pill, button, h1, h2, hline, muted, readonly_table, wrap
from core.paths import (
    default_save_path,
    discover_quick_files,
    remember_dir,
    remembered_dir,
    smart_open_dir,
    user_data_dir,
    user_exports_dir,
)

_CATEGORY_LABELS = {
    "owner_menu": ("من شاشة السيارة مجانًا (لا يحتاج أداة)", "Owner menu (free, no tool required)"),
    "hardware_only": ("يتطلب تجهيز/مفتاح مصنع فعلي", "Hardware & physical switch (if equipped)"),
    "owner_or_dealer": ("قائمة المالك أو فحص الوكيل", "Owner menu or dealer"),
    "owner_and_dealer_split": ("مقسّم موثّق: مالك [A]/[B] مقابل وكيل فقط [C]", "Split: owner [A]/[B] vs dealer-only [C]"),
}


def _known_manual_vehicles() -> list[tuple[str, str, int, str]]:
    """Load distinct (make, model, year, market) combinations from bundled owner_options.json."""
    path = Path(__file__).resolve().parents[1] / "personal" / "owner_options.json"
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    seen: list[tuple[str, str, int, str]] = []
    for item in items:
        key = (str(item["make"]), str(item["model"]), int(item["year"]), str(item["market"]))
        if key not in seen:
            seen.append(key)
    return seen



def _origin_words(origin: str) -> str:
    """Where a coding command ran, in words (the record keeps the internal name)."""
    return {"live_uds": pick("على العربية", "on the car"),
            "uds_simulator": pick("في المحاكي", "in the simulator")}.get(origin, origin)


def _no_overflow(box: QComboBox) -> None:
    """T17: a combo sized to its longest item pushed the first tab wider than its window (horizontal scroll)."""
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(16)



class _StackWhenNarrow(QObject):
    """T17: side-by-side columns that do not fit (larger font, small screen) go one under the other instead of scrolling sideways."""

    def __init__(self, layout: QBoxLayout, viewport: QWidget):
        super().__init__(viewport)
        self._layout = layout
        viewport.installEventFilter(self)

    def needed_width(self) -> int:
        lay = self._layout
        margins = lay.contentsMargins()
        widths = [lay.itemAt(i).minimumSize().width() for i in range(lay.count())]
        return sum(widths) + lay.spacing() * max(len(widths) - 1, 0) + margins.left() + margins.right()

    def eventFilter(self, obj, event):
        # REV-070: Resize when the window changes; LayoutRequest (sent to the viewport when the columns' size
        # changes, e.g. a larger font) when what the columns need changes and the window does not.
        if event.type() in (QEvent.Resize, QEvent.LayoutRequest):
            fits = obj.width() >= self.needed_width()
            want = QBoxLayout.LeftToRight if fits else QBoxLayout.TopToBottom
            if self._layout.direction() != want:
                self._layout.setDirection(want)
        return False


class AccessDialog(QDialog):
    """Focused, spacious PIN/password unlock dialog matching AutoGuard theme."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(pick("دخول التكويد الشخصي", "Unlock vehicle coding"))
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(icons.tile("lock", theme.LINK, theme.ACCENT_SOFT, size=44))
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(h2(pick("دخول مساحة التكويد", "Vehicle Coding Access")))
        titles.addWidget(muted(pick(
            "تضم دليل خيارات عربيتك، مساعد الأدوات المتخصصة، وفاحص الوحدات UDS.",
            "Includes owner options guide, specialist companion tools, and UDS Pro.",
        )))
        head.addLayout(titles, 1)
        layout.addLayout(head)
        layout.addWidget(hline())

        label = wrap(pick("كلمة مرور التكويد", "Vehicle coding password"), bold=True)
        layout.addWidget(label)
        self.password = QLineEdit()
        self.password.setMinimumHeight(38)
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setInputMethodHints(Qt.ImhHiddenText | Qt.ImhNoPredictiveText)
        self.password.setAccessibleName(label.text())
        label.setBuddy(self.password)
        layout.addWidget(self.password)

        self.feedback = QLabel()
        self.feedback.setStyleSheet(f"color: {theme.WARNING}; font-weight: 600; background: transparent;")
        layout.addWidget(self.feedback)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addStretch(1)
        row.addWidget(button(pick("إلغاء", "Cancel"), "", self.reject))
        unlock = button(pick("فتح المساحة", "Unlock"), "primary", self.accept)
        unlock.setDefault(True)
        row.addWidget(unlock)
        layout.addLayout(row)
        self.password.setFocus()

    def accept(self):
        correct = password_matches(self.password.text())
        self.password.clear()
        if correct:
            super().accept()
        else:
            self.feedback.setText(pick("كلمة المرور غير صحيحة.", "Incorrect password."))
            self.password.setFocus()

    def reject(self):
        self.password.clear()
        super().reject()


class UdsCodingWidget(QWidget):
    """High-craft UDS Pro workspace: calm graphite hero header, clear status pills,
    spacious ECU table, simple guided mode by default, and clean collapsible Expert drawer."""

    def __init__(
        self,
        parent: QWidget | None = None,
        log_path: str | Path | None = None,
        backup_dir: str | Path | None = None,
        packs_dir: str | Path | None = None,
    ):
        super().__init__(parent)
        base_dir = user_data_dir()
        self.log_path = Path(log_path) if log_path else base_dir / "personal_uds_log.db"
        self.backup_dir = Path(backup_dir) if backup_dir else base_dir / "ecu_backups"
        self.packs_dir = Path(packs_dir) if packs_dir else base_dir / "coding_packs"
        # The owner's (or reviewer's) approvals that let a pack function write to the real car.
        self.live_approvals_path = self.packs_dir.parent / "coding_live_approvals.json"
        self.log_db = session_log.open_log(self.log_path)
        self._sim_transport = SimulatedUdsTransport()
        self._last_inventory: dict | None = None
        self._matched_specs: list[CapabilitySpec] = []
        self._approval_candidates: list[CapabilitySpec] = []
        self._installed_specs: list[CapabilitySpec] = load_installed_packs(self.packs_dir)
        self._unlock_records: list[dict] = load_installed_unlockecu_db(self.packs_dir) if UNLOCK_ALGORITHMS else []
        self._prepared: PreparedAction | None = None
        self._last_executed: PreparedAction | None = None
        self._trace_entries: list[dict] = []
        self._current_bytes: bytes = b""
        self._syncing_bits = False
        self._expert_mode = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        root = QVBoxLayout(body)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # 1. Signature Graphite Hero Panel (matches HomePage connectPanel)
        hero = QFrame()
        hero.setObjectName("connectPanel")
        hero_lay = QHBoxLayout(hero)
        hero_lay.setContentsMargins(22, 18, 22, 18)
        hero_lay.setSpacing(16)
        hero_lay.addWidget(icons.tile("cpu", theme.ON_CHROME, theme.CHROME_2, size=48))

        left_col = QVBoxLayout()
        left_col.setSpacing(6)
        left_col.addWidget(h2(pick("فاحص الوحدات والبروتوكول (UDS Pro)", "ECU & UDS Pro Inspector")))
        left_col.addWidget(wrap(pick(
            "افحص وحدات سيارتك والأعطال عبر منفذ القراءة الآمن، أو جرّب دورة التكويد والاسترجاع كاملة في المحاكي.",
            "Scan live ECU IDs and DTCs read-only, or practice full coding + backup + restore in the safe simulator.",
        )))
        port_row = QHBoxLayout()
        port_row.setSpacing(8)
        self.port_box = QComboBox()
        self._refresh_ports()
        self.port_box.currentIndexChanged.connect(self._connection_changed)
        port_row.addWidget(self.port_box, 1)
        self.refresh_ports_btn = button(pick("تحديث", "Refresh"), "onNavy", self._refresh_ports)
        port_row.addWidget(self.refresh_ports_btn)
        left_col.addLayout(port_row)
        hero_lay.addLayout(left_col, 1)

        right_col = QVBoxLayout()
        right_col.setSpacing(8)
        self.scan_btn = button(pick("فحص وحدات السيارة", "Scan ECUs and DTCs"), "connectAction", self.scan_ecus)
        self.probe_btn = button(pick("فحص المحول والبطارية", "Pre-flight check"), "onNavy", self.probe_connection)
        right_col.addWidget(self.scan_btn)
        right_col.addWidget(self.probe_btn)
        hero_lay.addLayout(right_col)
        root.addWidget(hero)

        # 2. Calm Status Pills Strip + Progressive Expert Toggle
        status_strip = QHBoxLayout()
        status_strip.setSpacing(8)
        self.adapter_pill = Pill(pick("المحول: لم يُفحص", "Adapter: ready"), theme.MUTED, theme.NEUTRAL_SOFT)
        self.voltage_pill = Pill(pick("البطارية: —", "Battery: —"), theme.MUTED, theme.NEUTRAL_SOFT)
        self.canfd_pill = Pill(pick("الشبكة: —", "Bus: —"), theme.MUTED, theme.NEUTRAL_SOFT)
        self.pack_pill = Pill("", theme.SYNTHETIC, theme.SYNTHETIC_SOFT)
        self._refresh_pack_pill()
        status_strip.addWidget(self.adapter_pill)
        status_strip.addWidget(self.voltage_pill)
        status_strip.addWidget(self.canfd_pill)
        status_strip.addWidget(self.pack_pill)
        status_strip.addStretch(1)
        self.mode_toggle = QPushButton(pick("أدوات الخبير (Byte/Bit و 0x27)", "Expert tools (byte/bit and 0x27)"))
        self.mode_toggle.setCheckable(True)
        self.mode_toggle.setCursor(Qt.PointingHandCursor)
        self.mode_toggle.toggled.connect(self._toggle_expert_mode)
        status_strip.addWidget(self.mode_toggle)
        root.addLayout(status_strip)

        # 3. ECU Topology Card
        ecu_card = Card(margins=16)
        ecu_head = QHBoxLayout()
        ecu_head.addWidget(h2(pick("خريطة وحدات السيارة", "Discovered ECU Modules")))
        ecu_head.addStretch(1)
        self.open_exports_btn = button(pick("فتح مجلد التصديرات", "Open exports folder"), "link", self._open_exports_folder)
        self.export_inventory_btn = button(pick("حفظ الجرد للمراجعة (JSON)", "Save ECU inventory"), "link", self.export_inventory)
        self.export_inventory_btn.setEnabled(False)
        ecu_head.addWidget(self.open_exports_btn)
        ecu_head.addWidget(self.export_inventory_btn)
        ecu_card.lay.addLayout(ecu_head)

        self.ecu_table = readonly_table()
        self.ecu_table.setColumnCount(7)
        self.ecu_table.setHorizontalHeaderLabels([
            pick("الوحدة", "ECU"),
            pick("العنوان", "Addr"),
            pick("الحالة", "Status"),
            pick("رقم القطعة", "Part #"),
            pick("إصدار السوفتوير", "SW Version"),
            pick("الجلسة", "Session"),
            pick("الأعطال", "DTCs"),
        ])
        self.ecu_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.ecu_table.horizontalHeader().setStretchLastSection(True)
        self.ecu_table.setMinimumHeight(115)
        self.ecu_table.setMaximumHeight(165)
        self.ecu_table.cellClicked.connect(self._on_ecu_row_clicked)
        ecu_card.lay.addWidget(self.ecu_table)
        root.addWidget(ecu_card)

        # 4. Guided Action Card
        action_card = Card(margins=16)
        action_card.lay.addWidget(h2(pick("تنفيذ ومراجعة التغيير (مع حفظ نسخة أصلية تلقائيًا)", "Guided Change & Auto-Backup")))
        form = QFormLayout()
        form.setSpacing(10)
        self.cap_box = QComboBox()
        self.cap_box.currentIndexChanged.connect(self._spec_changed)
        form.addRow(pick("الوظيفة المتاحة", "Available capability"), self.cap_box)

        opt_row = QWidget()
        opt_row.setObjectName("cardRow")
        opt_lay = QHBoxLayout(opt_row)
        opt_lay.setContentsMargins(0, 0, 0, 0)
        opt_lay.setSpacing(12)
        self.opt_box = QComboBox()
        self.opt_box.currentIndexChanged.connect(self._option_changed)
        opt_lay.addWidget(self.opt_box, 1)
        self.reset_check = QCheckBox(pick("إعادة ضبط الوحدة (0x11 Reset) بعد الكتابة", "ECU Reset (0x11) after write"))
        opt_lay.addWidget(self.reset_check)
        form.addRow(pick("الوضع المطلوب", "Target value"), opt_row)
        action_card.lay.addLayout(form)

        btn_row_w = QWidget()
        btn_row_w.setObjectName("cardRow")
        btn_row = QHBoxLayout(btn_row_w)
        btn_row.setContentsMargins(0, 4, 0, 0)
        btn_row.setSpacing(10)
        self.prepare_btn = button(pick("1. معاينة وحفظ نسخة أصلية", "1. Preview and back up"), "", self.prepare_action)
        self.apply_btn = button(pick("2. تأكيد التنفيذ والتحقق", "2. Confirm and verify"), "primary", self.confirm_action)
        self.restore_btn = button(pick("استرجاع النسخة الأصلية", "Restore original"), "", self.restore_action)
        self.approve_btn = button(
            pick("اعتماد وظيفة من الحزمة لعربيتي", "Approve a pack function for my car"), "", self.approve_for_car
        )
        self.apply_btn.setEnabled(False)
        self.restore_btn.setEnabled(False)
        self.approve_btn.setEnabled(False)
        btn_row.addWidget(self.prepare_btn)
        btn_row.addWidget(self.apply_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.approve_btn)
        btn_row.addWidget(self.restore_btn)
        action_card.lay.addWidget(btn_row_w)
        root.addWidget(action_card)

        # 5. Collapsible Expert Drawer (cleanly separated with hline dividers)
        self.expert_panel = Card(margins=16)
        exp_lay = self.expert_panel.lay
        exp_lay.addWidget(h2(pick("أدوات الفني المتقدمة (Expert Drawer)", "Expert Technician Drawer")))

        pack_w = QWidget()
        pack_w.setObjectName("cardRow")
        pack_row = QHBoxLayout(pack_w)
        pack_row.setContentsMargins(0, 0, 0, 0)
        pack_row.setSpacing(8)
        self.import_pack_btn = button(pick("استيراد حزمة تكويد (.json)", "Import Coding Pack"), "", self._open_import_pack)
        self.import_db_btn = button(pick("استيراد UnlockECU (db.json)", "Import UnlockECU db.json"), "", self._open_import_unlockecu)
        if not UNLOCK_ALGORITHMS:
            self.import_db_btn.setEnabled(False)
            self.import_db_btn.setToolTip(pick("فك الحماية 0x27 مش موجود في النسخة دي. المفتاح بيتكتب بإيدك بس.",
                                               "0x27 unlocking is not in this build. A key can only be typed by hand."))
        self.export_template_btn = button(pick("تصدير قالب حزمة", "Export Pack Template"), "link", self._export_pack_template)
        self.open_packs_btn = button(pick("فتح مجلد الحزم", "Open packs folder"), "link", self._open_packs_folder)
        pack_row.addWidget(self.import_pack_btn)
        pack_row.addWidget(self.import_db_btn)
        pack_row.addStretch(1)
        pack_row.addWidget(self.open_packs_btn)
        pack_row.addWidget(self.export_template_btn)
        exp_lay.addWidget(pack_w)
        exp_lay.addWidget(hline())

        did_w = QWidget()
        did_w.setObjectName("cardRow")
        did_row = QHBoxLayout(did_w)
        did_row.setContentsMargins(0, 0, 0, 0)
        did_row.setSpacing(8)
        did_row.addWidget(QLabel(pick("فاحص DID (0x22 قراءة فقط):", "Live DID (0x22 read-only):")))
        self.read_did_ecu = QComboBox()
        for t in DEFAULT_ECU_TARGETS:
            self.read_did_ecu.addItem(f"{t['module_id']} ({t['tx_id']}/{t['rx_id']})", (t["tx_id"], t["rx_id"]))
        did_row.addWidget(self.read_did_ecu)
        self.did_input = QLineEdit("DE00")
        self.did_input.setMaximumWidth(84)
        self.did_input.setPlaceholderText("DID hex")
        did_row.addWidget(self.did_input)
        self.read_did_btn = button(pick("قراءة DID", "Read DID"), "", self.read_live_did)
        did_row.addWidget(self.read_did_btn)
        self.sweep_preset_box = QComboBox()
        for preset in PUBLIC_READONLY_DID_SETS:
            self.sweep_preset_box.addItem(pick(preset["title_ar"], preset["title_en"]), preset)
        did_row.addWidget(self.sweep_preset_box, 1)
        self.sweep_btn = button(pick("مسح النطاق", "Sweep DIDs"), "", self.run_did_sweep)
        did_row.addWidget(self.sweep_btn)
        exp_lay.addWidget(did_w)

        # Learn a setting from the owner's own car: read, change it from the car's screen, read again.
        learn_w = QWidget()
        learn_w.setObjectName("cardRow")
        learn_row = QHBoxLayout(learn_w)
        learn_row.setContentsMargins(0, 0, 0, 0)
        learn_row.setSpacing(8)
        learn_row.addWidget(QLabel(pick("اتعلّم إعداد من عربيتك (قراءة بس):", "Learn a setting from your car (read only):")))
        self.learn_before_btn = button(pick("1. اقرا قبل", "1. Read before"), "", self.learn_before)
        learn_row.addWidget(self.learn_before_btn)
        self.learn_after_btn = button(pick("2. غيّره من شاشة العربية واقرا تاني", "2. Change it on the car, read again"),
                                      "", self.learn_after)
        self.learn_after_btn.setEnabled(False)
        learn_row.addWidget(self.learn_after_btn)
        self.learn_name = QLineEdit()
        self.learn_name.setPlaceholderText(pick("اسم الإعداد، مثلًا: قفل تلقائي", "Setting name, e.g. auto lock"))
        learn_row.addWidget(self.learn_name, 1)
        self.learn_save_btn = button(pick("3. احفظه", "3. Save it"), "", self.learn_save)
        self.learn_save_btn.setEnabled(False)
        learn_row.addWidget(self.learn_save_btn)
        exp_lay.addWidget(learn_w)
        self._learn_before: Snapshot | None = None
        self._learn_change: dict | None = None
        self._learn_sw = ""
        self._link_generation = 0       # bumped on every connection change: readings across it never compare
        self.learned_path = self.packs_dir.parent / "coding_learned_options.json"
        exp_lay.addWidget(hline())

        sec_w = QWidget()
        sec_w.setObjectName("cardRow")
        sec_row = QHBoxLayout(sec_w)
        sec_row.setContentsMargins(0, 0, 0, 0)
        sec_row.setSpacing(8)
        sec_row.addWidget(QLabel(pick("أمان 0x27:", "Security 0x27:")))
        self.sec_level_box = QComboBox()
        for lvl, lbl in ((0x01, "Level 0x01"), (0x03, "Level 0x03"), (0x11, "Level 0x11"), (0x61, "Level 0x61")):
            self.sec_level_box.addItem(lbl, lvl)
        sec_row.addWidget(self.sec_level_box)
        self.req_seed_btn = button(pick("طلب Seed", "Request Seed"), "", self.request_security_seed)
        sec_row.addWidget(self.req_seed_btn)
        self.sec_key_input = QLineEdit()
        self.sec_key_input.setPlaceholderText(
            pick("مفتاح 0x27 بالـ Hex (يُحسب تلقائيًا مع UnlockECU)", "0x27 Key hex (auto-filled with UnlockECU)")
            if UNLOCK_ALGORITHMS else pick("مفتاح 0x27 بالـ Hex", "0x27 Key hex"))
        sec_row.addWidget(self.sec_key_input, 1)
        self.send_key_btn = button(pick("إرسال Key", "Send Key"), "", self.send_security_key)
        sec_row.addWidget(self.send_key_btn)
        exp_lay.addWidget(sec_w)
        exp_lay.addWidget(hline())

        hex_w = QWidget()
        hex_w.setObjectName("cardRow")
        hex_row = QHBoxLayout(hex_w)
        hex_row.setContentsMargins(0, 0, 0, 0)
        hex_row.setSpacing(8)
        hex_row.addWidget(QLabel(pick("بايتات Long Coding:", "Long Coding Hex:")))
        self.hex_input = QLineEdit()
        self.hex_input.setPlaceholderText("07 48 00 19")
        self.hex_input.textEdited.connect(self._on_hex_edited)
        hex_row.addWidget(self.hex_input, 1)
        exp_lay.addWidget(hex_w)

        self.bit_table = QTableWidget(0, 11)
        self.bit_table.setHorizontalHeaderLabels([
            "Byte", "Hex", "Binary", "B7", "B6", "B5", "B4", "B3", "B2", "B1", "B0",
        ])
        self.bit_table.verticalHeader().setVisible(False)
        self.bit_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.bit_table.setMinimumHeight(90)
        self.bit_table.setMaximumHeight(135)
        self.bit_table.itemChanged.connect(self._on_bit_item_changed)
        exp_lay.addWidget(self.bit_table)
        self.bit_legend = muted("")
        exp_lay.addWidget(self.bit_legend)
        self.expert_panel.setVisible(False)
        root.addWidget(self.expert_panel)

        # 6. Spacious Output & Audit Inspector Card
        out_card = Card(margins=14)
        self.inspector_tabs = QTabWidget()
        self.inspector_tabs.setMinimumHeight(165)
        self.output = QTextBrowser()
        self.trace_view = QTextBrowser()
        self.backups_view = QTextBrowser()
        self.inspector_tabs.addTab(self.output, pick("الملخص والفرق", "Summary and diff"))
        self.inspector_tabs.addTab(self.trace_view, pick("تتبع UDS الحي", "Live UDS Trace"))
        self.inspector_tabs.addTab(self.backups_view, pick("النسخ الاحتياطية", "Auto Backups"))
        out_card.lay.addWidget(self.inspector_tabs)
        root.addWidget(out_card, 1)

        self._refresh_backups_view()
        self.destroyed.connect(self._close_log)

    def _toggle_expert_mode(self, checked: bool) -> None:
        self._expert_mode = checked
        self.expert_panel.setVisible(checked)

    def _refresh_pack_pill(self) -> None:
        p_cnt = len(self._installed_specs)
        k_cnt = sum(1 for r in self._unlock_records if r.get("supported"))
        self.pack_pill.set(
            pick(f"حزم موثقة: {p_cnt} · مفاتيح 0x27: {k_cnt}", f"Packs: {p_cnt} · 0x27 keys: {k_cnt}"),
            theme.OK if (p_cnt or k_cnt) else theme.SYNTHETIC,
            theme.OK_SOFT if (p_cnt or k_cnt) else theme.SYNTHETIC_SOFT,
        )

    def _open_exports_folder(self) -> None:
        folder = remembered_dir("inventory") or remembered_dir("export") or user_exports_dir()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _open_packs_folder(self) -> None:
        self.packs_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.packs_dir)))

    def _open_import_pack(self) -> None:
        start_dir = str(smart_open_dir("coding_pack", extra_dir=self.packs_dir))
        name, _ = QFileDialog.getOpenFileName(self, pick("استيراد حزمة تكويد موثقة", "Import verified Coding Pack"), start_dir, "JSON (*.json)")
        if name:
            remember_dir("coding_pack", name)
            self.import_pack_file(Path(name))

    def import_pack_file(self, path: Path) -> bool:
        try:
            _, meta, _ = install_coding_pack(path, self.packs_dir)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self.output.setPlainText(pick("رفض حزمة التكويد:", "Coding pack rejected:") + f" {exc}")
            return False
        self._installed_specs = load_installed_packs(self.packs_dir)
        self._refresh_pack_pill()
        self.output.setPlainText(pick(
            f"تم تثبيت الحزمة '{meta['name']}' ({meta['count']} قدرة)\nالمصدر: {meta['source']}\nالترخيص: {meta['license']}\nSHA256: {meta['sha256']}",
            f"Installed pack '{meta['name']}' ({meta['count']} capability)\nSource: {meta['source']}\nLicense: {meta['license']}\nSHA256: {meta['sha256']}",
        ))
        if self._last_inventory is not None:
            self._populate_matched_specs(self._last_inventory)
        return True

    def _open_import_unlockecu(self) -> None:
        start_dir = str(smart_open_dir("unlockecu", extra_dir=self.packs_dir))
        name, _ = QFileDialog.getOpenFileName(self, pick("استيراد قاعدة UnlockECU (db.json)", "Import UnlockECU db.json"), start_dir, "JSON (*.json)")
        if name:
            remember_dir("unlockecu", name)
            self.import_unlockecu_file(Path(name))

    def import_unlockecu_file(self, path: Path) -> bool:
        if not UNLOCK_ALGORITHMS:
            self.output.setPlainText(pick("فك الحماية 0x27 مش موجود في النسخة دي.", "0x27 unlocking is not in this build."))
            return False
        try:
            _, records = install_unlockecu_db(path, self.packs_dir)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            self.output.setPlainText(pick("رفض ملف UnlockECU:", "UnlockECU import failed:") + f" {exc}")
            return False
        self._unlock_records = records
        self._refresh_pack_pill()
        summary = summarize_unlock_capabilities(records)
        self.output.setPlainText(pick(
            f"تم تحميل قاعدة UnlockECU (MIT): {summary['supported_records']}/{summary['total_records']} سجل جاهز لحساب 0x27.\n"
            f"أمثلة الوحدات: {', '.join(summary['sample_ecus'][:12]) or '—'}",
            f"Loaded UnlockECU DB (MIT): {summary['supported_records']}/{summary['total_records']} runnable 0x27 entries.\n"
            f"Sample ECUs: {', '.join(summary['sample_ecus'][:12]) or '—'}",
        ))
        return True

    def _export_pack_template(self) -> None:
        suggested = str(default_save_path("coding_pack_template.json", "coding_pack"))
        name, _ = QFileDialog.getSaveFileName(self, pick("حفظ قالب حزمة تكويد", "Save Coding Pack template"), suggested, "JSON (*.json)")
        if not name:
            return
        remember_dir("coding_pack", name)
        try:
            saved = export_pack_template(Path(name))
            self.output.setPlainText(pick(f"تم حفظ قالب الحزمة في {saved}", f"Saved coding pack template to {saved}"))
        except OSError as exc:
            self.output.setPlainText(str(exc))

    def export_inventory(self) -> Path | None:
        if self._last_inventory is None:
            return None
        suggested = str(default_save_path("ecu_inventory.json", "inventory"))
        name, _ = QFileDialog.getSaveFileName(self, pick("حفظ جرد الوحدات", "Save ECU inventory"), suggested, "JSON (*.json)")
        if not name:
            return None
        remember_dir("inventory", name)
        payload = parse_inventory({
            "schema_version": self._last_inventory.get("schema_version", "module-inventory-v1"),
            "read_only": True,
            "vehicle": {"scan_mode": self._last_inventory.get("scan_mode")},
            "modules": self._last_inventory.get("modules", []),
        })
        out = Path(name)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.output.setPlainText(pick(f"تم حفظ جرد الوحدات في {out}", f"Saved ECU inventory to {out}"))
        return out

    def run_did_sweep(self) -> list[dict]:
        preset = self.sweep_preset_box.currentData()
        if not preset:
            return []
        tx_id, rx_id = self.read_did_ecu.currentData()
        transport, _ = self._transport()
        try:
            hits = self._read_operation(transport, lambda: discover_supported_dids(
                transport, tx_id, rx_id, preset["start_did"], preset["end_did"], trace_hook=self._append_trace,
            ))
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("فشل مسح DIDs:", "DID sweep failed:") + f" {exc}")
            return []
        self._render_trace()
        lines = [pick(
            f"مسح 0x22 (قراءة فقط) على {tx_id}->{rx_id} ({preset['title_ar']}) — المرجع: {preset['source']}",
            f"Read-only 0x22 sweep on {tx_id}->{rx_id} ({preset['title_en']}) — Source: {preset['source']}",
        )]
        if not hits:
            lines.append(pick("لم تستجب الوحدة لأي DID في هذا النطاق.", "ECU did not reply to any DID in this range."))
        else:
            for h in hits:
                lines.append(f"- {h['did']} ({h['length']}B): {h['hex']}  |  ASCII: {h['ascii']}")
        self.output.setPlainText("\n".join(lines))
        return hits

    def _learn_snapshot(self) -> Snapshot | None:
        tx_id, rx_id = self.read_did_ecu.currentData()
        transport, _ = self._transport()
        link = f"{type(transport).__name__}:{getattr(transport, 'port', id(transport))}#{self._link_generation}"

        def read() -> Snapshot:
            with UdsClient(transport, trace_hook=self._append_trace) as client:
                identity = module_identity(client, tx_id, rx_id)
                snap = learn_snapshot(client, tx_id, rx_id, candidate_dids(), link=link, identity=identity)
                try:
                    self._learn_sw = decode_ascii_did(client.read_did(0xF195))   # software version, not private
                except (UdsTransportError, UdsNegativeResponse):
                    self._learn_sw = ""
                return snap
        try:
            snap = self._read_operation(transport, read)
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("القراءة فشلت، ومفيش حاجة اتغيرت في العربية:",
                                          "Reading failed; nothing on the car was changed:") + f" {exc}")
            return None
        self._render_trace()
        return snap

    def learn_before(self) -> Snapshot | None:
        """Step 1: read the module's values (0x22 only) before the owner changes a setting on the car."""
        snap = self._learn_snapshot()
        self._learn_before, self._learn_change = snap, None
        self.learn_save_btn.setEnabled(False)
        if snap is None:
            self.learn_after_btn.setEnabled(False)
            return None
        self.learn_after_btn.setEnabled(bool(snap.values))
        self.output.setPlainText(pick(
            f"اتقرا {len(snap.values)} قيمة من {snap.tx_id}. دلوقتي غيّر إعداد واحد بس من شاشة العربية "
            "(مثلًا القفل التلقائي)، وبعدين دوس «2».",
            f"Read {len(snap.values)} values from {snap.tx_id}. Now change one setting on the car's own screen "
            "(e.g. auto lock), then press 2.") if snap.values else pick(
            "الوحدة دي ما ردتش بأي قيمة في النطاق ده. جرّب وحدة تانية.",
            "This module returned no values in this range. Try another module."))
        return snap

    def learn_after(self) -> list[dict]:
        """Step 2: read again and show exactly which value changed."""
        if self._learn_before is None:
            return []
        snap = self._learn_snapshot()
        if snap is None:
            return []
        try:
            changes = learn_diff(self._learn_before, snap)
        except ValueError as exc:
            self.output.setPlainText(str(exc))
            return []
        single = is_single_setting(changes)
        self._learn_change = changes[0] if single else None
        self.learn_save_btn.setEnabled(single)
        if not changes:
            self.output.setPlainText(pick(
                "مفيش ولا قيمة اتغيرت في الوحدة دي. يمكن الإعداد في وحدة تانية، أو ما اتغيرش فعلًا.",
                "No value changed in this module. The setting may live in another module, or it did not change."))
            return changes
        lines = []
        for c in changes:
            parts = ", ".join(f"byte {b['byte']}: {b['before']} -> {b['after']} bits {b['bits']}" for b in c["bytes"])
            lines.append(f"0x{c['did']:04X}: {bytes_to_hex(c['before'])} -> {bytes_to_hex(c['after'])} ({parts})")
        head = pick("اتغيرت قيمة واحدة بس، يعني ده مكان الإعداد. اكتب اسمه ودوس «3».",
                    "Exactly one value changed: that is where the setting lives. Name it and press 3.") if single else pick(
            "اتغير أكتر من قيمة، فمش واضح أنهي الإعداد. رجّع الإعداد زي ما كان وكرر من «1».",
            "More than one value changed, so the setting is unclear. Set it back and start again from 1.")
        self.output.setPlainText(head + "\n" + "\n".join(lines))
        return changes

    def learn_save(self) -> dict | None:
        """Step 3: keep it on this PC as a learned candidate. Writing it still needs approval and a backup."""
        name = self.learn_name.text().strip()
        if self._learn_change is None or self._learn_before is None or not name:
            self.output.setPlainText(pick("اكتب اسم الإعداد الأول.", "Name the setting first."))
            return None
        tx_id, rx_id = self._learn_before.tx_id, self._learn_before.rx_id
        module = self.read_did_ecu.currentText().split(" ", 1)[0]
        option = learned_option(name, name, self._learn_change, tx_id, rx_id, module,
                                module_fingerprint(self._learn_sw.encode(), module.encode()),
                                "owner changed it from the car's own settings screen; read before and after")
        option["software_version"] = self._learn_sw
        path = save_learned(self.learned_path, option)
        self.learn_save_btn.setEnabled(False)
        if not self._learn_sw:
            self.output.setPlainText(pick(
                f"اتحفظ «{name}» في {path}، بس الوحدة ما بعتتش إصدار برنامجها (F195)، فمش هيبقى حزمة تتكتب.",
                f"Saved \"{name}\" to {path}, but the module sent no software version (F195), so it cannot become "
                "a writable pack."))
            return option
        pack_path = self.packs_dir.parent / "learned_packs" / f"{option['id']}.json"
        pack_path.parent.mkdir(parents=True, exist_ok=True)
        pack_path.write_text(json.dumps(learned_pack(option, self._learn_sw), ensure_ascii=False, indent=2),
                             encoding="utf-8")
        if self.import_pack_file(pack_path):
            self.output.setPlainText(pick(
                f"اتحفظ «{name}» واتعمل حزمة تجريبية. ده متعلَّم من عربيتك بس لسه مش معتمد للكتابة: "
                "علشان يتكتب على العربية دوس «اعتمد للعربية»، والبرنامج هياخد نسخة احتياطية ويقرا بعد الكتابة.",
                f"Saved \"{name}\" as a simulation pack. Learned from your car, not yet approved for writing: to "
                "write it, press Approve for car; the app keeps a backup and reads back after writing."))
        return option

    def request_security_seed(self) -> bytes | None:
        tx_id, rx_id = self.read_did_ecu.currentData()
        level = int(self.sec_level_box.currentData() or 0x01)
        transport, is_live = self._transport()
        try:
            with UdsClient(transport, trace_hook=self._append_trace) as client:
                client.target(tx_id, rx_id)
                client.diagnostic_session(0x03)
                seed = client.security_access_seed(level)
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("فشل طلب Seed (0x27):", "Security Seed request failed:") + f" {exc}")
            return None
        self._render_trace()
        seed_hex = bytes_to_hex(seed)
        ecu_hint = self.read_did_ecu.currentText().split(" ", 1)[0]
        auto_msg = ""
        matches = find_security_records(self._unlock_records, ecu_hint, level) if UNLOCK_ALGORITHMS else []
        if matches and matches[0].get("supported"):
            try:
                key = compute_key(matches[0]["provider"], seed, level, matches[0]["parameters"])
                self.sec_key_input.setText(bytes_to_hex(key))
                auto_msg = pick(f"\nتم حساب المفتاح تلقائيًا عبر {matches[0]['provider']}.", f"\nAuto-computed key via {matches[0]['provider']}.")
            except ValueError:
                pass
        elif not is_live:
            sim_key = _sim_compute_test_key(seed)
            self.sec_key_input.setText(bytes_to_hex(sim_key))
            auto_msg = pick("\nتم تعبئة مفتاح المحاكي الاختباري تلقائيًا.", "\nSimulator test key auto-filled.")
        self.output.setPlainText(pick(
            f"تم استلام Seed من {tx_id} (Level 0x{level:02X}): {seed_hex}{auto_msg}",
            f"Received Seed from {tx_id} (Level 0x{level:02X}): {seed_hex}{auto_msg}",
        ))
        return seed

    def send_security_key(self) -> bool:
        try:
            key = hex_to_bytes(self.sec_key_input.text())
        except ValueError as exc:
            self.output.setPlainText(str(exc))
            return False
        tx_id, rx_id = self.read_did_ecu.currentData()
        level = int(self.sec_level_box.currentData() or 0x01)
        transport, _ = self._transport()
        try:
            with UdsClient(transport, trace_hook=self._append_trace) as client:
                client.target(tx_id, rx_id)
                client.diagnostic_session(0x03)
                client.security_access_key(level, key)
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("فشل التحقق من مفتاح 0x27:", "0x27 key verification failed:") + f" {exc}")
            return False
        self._render_trace()
        self.output.setPlainText(pick(
            f"تم قبول مفتاح 0x27 على {tx_id} (ملاحظة: يتم قفل الجلسة عند إغلاق الاتصال).",
            f"0x27 Key accepted on {tx_id} (note: session locks again on disconnect).",
        ))
        return True

    def _refresh_ports(self) -> None:
        previous = self.port_box.currentData()
        self.port_box.clear()
        self.port_box.addItem(pick("محاكي UDS (ISO-14229 اختباري آمن)", "UDS Simulator (Safe ISO-14229 Test ECU)"), "__sim__")
        for port in list_serial_ports():
            self.port_box.addItem(pick(f"منفذ {port} (غير متحقق)", f"{port} (unverified)"), port)

        if previous and previous != "__sim__":
            index = self.port_box.findData(previous)
            if index < 0:
                self.port_box.addItem(pick("منفذ مفصول: ", "Disconnected port: ") + previous, previous)
                index = self.port_box.count() - 1
            self.port_box.setCurrentIndex(index)

    def _read_operation(self, transport, operation):
        if transport is self._sim_transport:
            return operation()
        return run_reader(self, transport, operation)

    def _transport(self):
        target = self.port_box.currentData()
        if target == "__sim__":
            return self._sim_transport, False
        return Elm327Transport(str(target)), True

    def _append_trace(self, entry: dict) -> None:
        self._trace_entries.append(entry)

    def _render_trace(self) -> None:
        if not self._trace_entries:
            self.trace_view.setPlainText(pick("لا توجد رسائل UDS مسجلة بعد.", "No UDS frames recorded yet."))
            return
        lines = []
        for idx, e in enumerate(self._trace_entries[-80:], 1):
            state = "OK" if e["ok"] else f"ERR ({e['nrc'] or 'BUS'})"
            svc = e["service_ar"] if pick("ar", "en") == "ar" else e["service_en"]
            lines.append(f"[{idx:02d}] {e['tx_id']}->{e['rx_id']} | {e['sid']} {svc} | TX: {e['req_hex']} | RX: {e['resp_hex']} | {state}")
        self.trace_view.setPlainText("\n".join(lines))

    def _refresh_backups_view(self) -> None:
        snaps = list_backup_snapshots(self.backup_dir)
        if not snaps:
            self.backups_view.setPlainText(pick(
                "لا توجد نسخ احتياطية محفوظة بعد. يتم حفظ نسخة تلقائيًا قبل أي كتابة UDS.",
                "No saved ECU backups yet. A timestamped snapshot is saved automatically before any UDS write.",
            ))
            return
        lines = [pick(f"النسخ المحفوظة في {self.backup_dir}:", f"Saved backups in {self.backup_dir}:")]
        for s in snaps[:20]:
            lines.append(
                f"- {s['filename']} | {s['module_id']} DID {s['did']} | "
                f"{s['original_hex']} -> {s['requested_hex']} ({_origin_words(s['origin'])})"
            )
        self.backups_view.setPlainText("\n".join(lines))

    def _update_probe_pills(self, probe: dict | None) -> None:
        if not probe:
            return
        chip = probe.get("chip_family") or "Unknown"
        if probe.get("clone_suspect"):
            self.adapter_pill.set(pick(f"المحول: {chip} (مشتبه بمقلد)", f"Adapter: {chip} (clone warn)"), theme.WARNING, theme.WARNING_SOFT)
        elif probe.get("is_simulator"):
            self.adapter_pill.set(pick(f"المحول: {chip}", f"Adapter: {chip}"), theme.SYNTHETIC, theme.SYNTHETIC_SOFT)
        else:
            self.adapter_pill.set(pick(f"المحول: {chip}", f"Adapter: {chip}"), theme.OK, theme.OK_SOFT)

        v = probe.get("voltage_v")
        if v is None:
            self.voltage_pill.set(pick("البطارية: تعذرت القراءة", "Battery: unavailable"), theme.WARNING, theme.WARNING_SOFT)
        elif probe.get("voltage_ok"):
            self.voltage_pill.set(pick(f"البطارية: {v:.1f}V (مقروء)", f"Battery: {v:.1f}V (OK)"), theme.OK, theme.OK_SOFT)
        else:
            self.voltage_pill.set(pick(f"البطارية: {v:.1f}V (منخفض!)", f"Battery: {v:.1f}V (LOW!)"), theme.WARNING, theme.WARNING_SOFT)

        if probe.get("can_fd_supported"):
            self.canfd_pill.set(pick("الشبكة: CAN + CAN-FD", "Bus: CAN + CAN-FD"), theme.OK, theme.OK_SOFT)
        else:
            self.canfd_pill.set(pick("الشبكة: CAN-FD غير متحقق", "Bus: CAN FD unverified"), theme.ATTENTION, theme.ATTENTION_SOFT)

    def probe_connection(self) -> dict | None:
        transport, _ = self._transport()
        try:
            probe = self._read_operation(transport, lambda: probe_uds_adapter(transport))
        except (OSError, ValueError, UdsTransportError) as exc:
            self.output.setPlainText(pick("فشل فحص المحول:", "Adapter probe failed:") + f" {exc}")
            return None
        self._update_probe_pills(probe)
        lines = [
            f"Chip: {probe.get('chip_family')}",
            f"ATI: {probe.get('ati') or '—'} | STI: {probe.get('sti') or '—'}",
            f"Voltage (ATRV): {probe.get('voltage_v')}V (ok={probe.get('voltage_ok')})",
        ]
        for w in probe.get("warnings", []):
            lines.append(f"! {w}")
        self.output.setPlainText("\n".join(lines))
        return probe

    def _connection_changed(self) -> None:
        self._invalidate_prepared()
        self._link_generation += 1                                # REV-076: a first reading never crosses it
        self._learn_before, self._learn_change = None, None
        for control in (self.learn_after_btn, self.learn_save_btn):
            control.setEnabled(False)
        simulated = self.port_box.currentData() == "__sim__"
        for control in (self.prepare_btn, self.reset_check, self.req_seed_btn, self.send_key_btn, self.sec_key_input):
            control.setEnabled(simulated)
        self._last_inventory = None
        self._last_executed = None
        self._approval_candidates = []
        self.restore_btn.setEnabled(False)
        self.approve_btn.setEnabled(False)
        self.export_inventory_btn.setEnabled(False)
        self.cap_box.clear()
        self.ecu_table.setRowCount(0)
        self.sec_key_input.clear()
        self._trace_entries.clear()
        self._render_trace()
        self.output.setPlainText("" if simulated else pick(
            "اتصال بالعربية. افحص الوحدات الأول، والتعديل متاح بس للوظايف اللي انت اعتمدتها من حزمة موثقة.",
            "Car connection. Scan first; changes are offered only for pack functions you approved.",
        ))

    def _invalidate_prepared(self) -> None:
        self._prepared = None
        self.apply_btn.setEnabled(False)

    def _spec_changed(self) -> None:
        self._invalidate_prepared()
        self.opt_box.clear()
        spec = self.cap_box.currentData()
        if spec is not None:
            self.reset_check.setChecked(spec.reset_after_write)
            for opt in spec.options:
                self.opt_box.addItem(opt, opt)
            self._load_bytes_into_matrix(next(iter(spec.options.values()), b""), spec.bit_labels)

    def _option_changed(self) -> None:
        self._invalidate_prepared()
        spec = self.cap_box.currentData()
        opt = self.opt_box.currentData()
        if spec is not None and opt in spec.options:
            self._load_bytes_into_matrix(spec.options[opt], spec.bit_labels)

    def _load_bytes_into_matrix(self, data: bytes, bit_labels: dict | None = None) -> None:
        self._current_bytes = data
        self._syncing_bits = True
        try:
            self.hex_input.setText(bytes_to_hex(data))
            rows = byte_bit_matrix(data, bit_labels)
            self.bit_table.setRowCount(len(rows))
            legend_lines: list[str] = []
            for r_idx, row in enumerate(rows):
                for c_idx, txt in enumerate((f"Byte {row['byte']:02d}", row["hex"], row["binary"])):
                    it = QTableWidgetItem(txt)
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.bit_table.setItem(r_idx, c_idx, it)
                for b_pos, binfo in enumerate(row["bits"]):
                    cb_item = QTableWidgetItem()
                    cb_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                    cb_item.setCheckState(Qt.Checked if binfo["enabled"] else Qt.Unchecked)
                    tip = pick(binfo["label_ar"], binfo["label_en"])
                    if tip:
                        cb_item.setToolTip(tip)
                        legend_lines.append(f"Byte {row['byte']:02d} Bit {binfo['bit']}: {tip}")
                    self.bit_table.setItem(r_idx, 3 + b_pos, cb_item)
            self.bit_legend.setText(" | ".join(legend_lines) if legend_lines else pick(
                "اسمح بالضغط على البتات 7..0 لمعاينة تغير الـ Hex والباينري.",
                "Toggle Bit 7..0 checkboxes to inspect Hex/Binary changes.",
            ))
        finally:
            self._syncing_bits = False

    def _on_bit_item_changed(self, item: QTableWidgetItem) -> None:
        if self._syncing_bits or item.column() < 3:
            return
        byte_idx = item.row()
        bit_idx = 7 - (item.column() - 3)
        if not 0 <= byte_idx < len(self._current_bytes):
            return
        updated = toggle_bit(self._current_bytes, byte_idx, bit_idx, item.checkState() == Qt.Checked)
        spec = self.cap_box.currentData()
        labels = spec.bit_labels if spec else None
        self._load_bytes_into_matrix(updated, labels)
        self._invalidate_prepared()

    def _on_hex_edited(self, text: str) -> None:
        if self._syncing_bits:
            return
        try:
            parsed = hex_to_bytes(text)
        except ValueError:
            return
        spec = self.cap_box.currentData()
        labels = spec.bit_labels if spec else None
        self._syncing_bits = True
        try:
            self._current_bytes = parsed
            rows = byte_bit_matrix(parsed, labels)
            self.bit_table.setRowCount(len(rows))
            for r_idx, row in enumerate(rows):
                for c_idx, txt in enumerate((f"Byte {row['byte']:02d}", row["hex"], row["binary"])):
                    it = QTableWidgetItem(txt)
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.bit_table.setItem(r_idx, c_idx, it)
                for b_pos, binfo in enumerate(row["bits"]):
                    cb_item = QTableWidgetItem()
                    cb_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                    cb_item.setCheckState(Qt.Checked if binfo["enabled"] else Qt.Unchecked)
                    self.bit_table.setItem(r_idx, 3 + b_pos, cb_item)
        finally:
            self._syncing_bits = False
        self._invalidate_prepared()

    def _on_ecu_row_clicked(self, row: int, _col: int) -> None:
        if not self._last_inventory:
            return
        mods = self._last_inventory.get("modules", [])
        if 0 <= row < len(mods):
            mod_id = mods[row]["module_id"]
            for i in range(self.read_did_ecu.count()):
                if self.read_did_ecu.itemText(i).startswith(mod_id + " "):
                    self.read_did_ecu.setCurrentIndex(i)
                    break

    def read_live_did(self) -> bytes | None:
        raw_did = self.did_input.text().strip().upper().removeprefix("0X")
        try:
            did = int(raw_did, 16)
        except ValueError:
            self.output.setPlainText(pick("أدخل رقم DID صالح بالـ Hex (مثل DE00 أو F187).", "Enter a valid hex DID (e.g. DE00 or F187)."))
            return None
        tx_id, rx_id = self.read_did_ecu.currentData()
        transport, _ = self._transport()
        try:
            def read():
                with UdsClient(transport, trace_hook=self._append_trace) as client:
                    client.target(tx_id, rx_id)
                    return client.read_did(did)
            data = self._read_operation(transport, read)
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("فشلت قراءة DID:", "DID read failed:") + f" {exc}")
            return None
        self._render_trace()
        spec = self.cap_box.currentData()
        labels = spec.bit_labels if (spec and spec.identifier == did) else None
        self._load_bytes_into_matrix(data, labels)
        self.output.setPlainText(pick(
            f"قراءة 0x22 DID 0x{did:04X} من {tx_id}->{rx_id}: {bytes_to_hex(data)} (تم التحديث في مصفوفة Byte/Bit)",
            f"Read 0x22 DID 0x{did:04X} from {tx_id}->{rx_id}: {bytes_to_hex(data)} (loaded into Byte/Bit matrix)",
        ))
        return data

    def _populate_matched_specs(self, inv: dict) -> list[CapabilitySpec]:
        self.cap_box.clear()
        _, is_live = self._transport()
        if is_live:
            pool = live_capabilities(self._installed_specs, load_live_approvals(self.live_approvals_path))
        else:
            pool = [*DEMO_UDS_CAPABILITIES, *self._installed_specs]
        self._matched_specs = matching_capabilities(inv, pool, is_live_hardware=is_live)
        for spec in self._matched_specs:
            self.cap_box.addItem(pick(spec.title_ar, spec.title_en), spec)
        approved_ids = {spec.id for spec in self._matched_specs}
        self._approval_candidates = [
            spec for spec in matching_capabilities(inv, self._installed_specs, is_live_hardware=False)
            if is_live and spec.id not in approved_ids and approval_problem(spec) is None
        ]
        self.approve_btn.setEnabled(bool(self._approval_candidates))
        if is_live:
            self.prepare_btn.setEnabled(bool(self._matched_specs))
        return self._matched_specs

    def scan_ecus(self) -> dict | None:
        self._connection_changed()
        transport, is_live = self._transport()
        # On the car: the standard OBD addresses plus the module addresses installed packs document.
        targets = live_scan_targets(self._installed_specs) if is_live else DEFAULT_ECU_TARGETS
        try:
            inv = self._read_operation(transport, lambda: scan_modules_uds(
                transport,
                targets,
                mode="live_elm327" if is_live else "uds_simulator",
                trace_hook=self._append_trace,
            ))
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("تعذر فحص الوحدات:", "ECU scan failed:") + f" {exc}")
            return None
        self._last_inventory = inv
        self.export_inventory_btn.setEnabled(True)
        self._update_probe_pills(inv.get("probe"))
        self._render_trace()

        details = inv.get("module_details", {})
        mods = inv["modules"]
        self.ecu_table.setRowCount(len(mods))
        for r_idx, mod in enumerate(mods):
            md = details.get(mod["module_id"], {})
            dtc_cnt = md.get("dtc_count")
            vals = [
                f"{mod['module_id']} ({mod['name']})",
                mod.get("address") or "—",
                mod["status"],
                mod.get("part_number") or "—",
                mod.get("software_version") or "—",
                md.get("active_session") or "—",
                str(dtc_cnt) if dtc_cnt is not None else (
                    pick("تعذرت القراءة", "Read failed")
                    if md.get("dtc_status") == "failed"
                    else (pick("لم يُفحص", "Not checked") if mod["status"] == "ok" else "—")
                ),
            ]
            for c_idx, txt in enumerate(vals):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.ecu_table.setItem(r_idx, c_idx, it)

        lines = [pick(
            f"وضع الفحص: {inv['scan_mode']} · VIN: {inv.get('vin_masked') or 'غير متاح'}",
            f"Scan mode: {inv['scan_mode']} · VIN: {inv.get('vin_masked') or 'unavailable'}",
        )]
        for mod in mods:
            if mod["status"] != "no_reply":
                lines.append(
                    f"- {mod['module_id']} ({mod['address']}) · {mod['status']} · "
                    f"SW: {mod.get('software_version') or '—'} · PN: {mod.get('part_number') or '—'}"
                )
        self._populate_matched_specs(inv)
        if self._approval_candidates:
            lines.append(pick(
                f"\nفيه {len(self._approval_candidates)} وظيفة من الحزم المتثبتة مطابقة لوحدات عربيتك ومستنية اعتمادك "
                "(زرار «اعتماد وظيفة من الحزمة لعربيتي»).",
                f"\n{len(self._approval_candidates)} installed pack function(s) match your car's modules and await "
                "your approval (\"Approve a pack function for my car\").",
            ))
        if not self._matched_specs:
            lines.append(pick(
                "\nمفيش وظيفة معتمدة للوحدات دي. على العربية التعديل بيكون بس لوظيفة من حزمة موثقة انت اعتمدتها.",
                "\nNo approved function for these modules. On the car, changes come only from a documented pack "
                "function you approved.",
            ) if self._transport()[1] else pick(
                "\nلا يوجد تعديل معتمد لهذا الاتصال.",
                "\nNo approved change for this connection.",
            ))
        self.output.setPlainText("\n".join(lines))
        return inv

    def prepare_action(self) -> PreparedAction | None:
        spec = self.cap_box.currentData()
        opt = self.opt_box.currentData()
        if spec is None or opt is None:
            self.output.setPlainText(pick("افحص الوحدات واختر وظيفة مطابقة أولًا.", "Scan ECUs and choose a matched capability first."))
            return None
        custom_bytes = None
        if self._expert_mode and spec.bit_editable and spec.kind == "coding":
            preset = spec.options.get(str(opt))
            if self._current_bytes and self._current_bytes != preset:
                custom_bytes = self._current_bytes
        manual_key: bytes | None = None
        raw_sec_key = self.sec_key_input.text().strip()
        if raw_sec_key:
            try:
                manual_key = hex_to_bytes(raw_sec_key)
            except ValueError as exc:
                self.output.setPlainText(str(exc))
                return None
        transport, is_live = self._transport()
        try:
            prep = prepare_uds_action(
                transport,
                spec,
                str(opt),
                is_live_hardware=is_live,
                custom_bytes=custom_bytes,
                unlock_records=self._unlock_records,
                manual_security_key=manual_key,
                trace_hook=self._append_trace,
            )
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(str(exc))
            self._invalidate_prepared()
            return None
        self._render_trace()
        self._prepared = prep
        self.apply_btn.setEnabled(True)
        orig = bytes_to_hex(prep.original_bytes) if prep.original_bytes is not None else "n/a"
        req = bytes_to_hex(prep.payload_bytes) or prep.option_name
        diff_lines = []
        for ch in prep.byte_diff:
            bits = ", ".join(f"Bit {b['bit']}: {b['before']}->{b['after']}" for b in ch["changed_bits"])
            diff_lines.append(f"  Byte {ch['byte']:02d}: {ch['before_hex']} -> {ch['after_hex']} ({bits})")
        diff_txt = "\n".join(diff_lines) if diff_lines else pick("  لا يوجد فرق بايتات (أو روتين/مخرج).", "  No byte diff (or routine/actuator).")
        self.output.setPlainText(pick(
            f"معاينة {spec.id} ({spec.module_id})\nالقيمة الأصلية المحفوظة: {orig}\nالقيمة المطلوبة: {req}\nالفروقات:\n{diff_txt}\nالمصدر: {spec.source}",
            f"Preview {spec.id} ({spec.module_id})\nBacked up original: {orig}\nRequested: {req}\nDiff:\n{diff_txt}\nSource: {spec.source}",
        ))
        return prep

    def _ask_yes(self, title: str, text: str) -> bool:
        """Ask a yes/no question with No as the default; tests replace this method."""
        answer = QMessageBox.question(self, title, text, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def _ask_choice(self, title: str, items: list[str]) -> int | None:
        """Ask the user to pick one item; returns its index or None. Tests replace this method."""
        chosen, ok = QInputDialog.getItem(self, title, title, items, 0, False)
        return items.index(chosen) if ok and chosen in items else None

    def _live_write_text(self, prep: PreparedAction) -> str:
        spec = prep.spec
        orig = bytes_to_hex(prep.original_bytes) if prep.original_bytes is not None else "n/a"
        return pick(
            f"الأمر ده هيكتب في وحدة {spec.module_id} في عربيتك (برنامجها {spec.software_version}).\n"
            f"المعرّف: 0x{spec.identifier:04X}\nدلوقتي: {orig}\nهيبقى: {bytes_to_hex(prep.payload_bytes)}\n"
            f"المصدر: {spec.source}\n\nقبل الكتابة البرنامج هيتأكد إن الوحدة والقيمة هما نفسهم، "
            f"وهيحفظ نسخة احتياطية في {self.backup_dir}، وبعدها هيقرا القيمة تاني. "
            "لو حبيت ترجع، فيه زرار الاسترجاع.\n\nالعربية واقفة والبطارية كويسة؟ أكمّل؟",
            f"This will write to module {spec.module_id} in your car (software {spec.software_version}).\n"
            f"Identifier: 0x{spec.identifier:04X}\nNow: {orig}\nWill be: {bytes_to_hex(prep.payload_bytes)}\n"
            f"Source: {spec.source}\n\nBefore writing, the app checks the module and value are unchanged, saves a "
            f"backup in {self.backup_dir}, then reads the value back. Restore is available.\n\n"
            "Car parked and battery healthy? Continue?",
        )

    def confirm_action(self) -> dict | None:
        if self._prepared is None:
            return None
        transport, is_live = self._transport()
        if self._prepared.is_live_hardware and not self._ask_yes(
            pick("كتابة على العربية", "Write to the car"), self._live_write_text(self._prepared)
        ):
            self.output.setPlainText(pick("اتلغى. مفيش أمر اتبعت للعربية.", "Cancelled. Nothing was sent to the car."))
            return None
        try:
            res = execute_uds_action(
                transport,
                self._prepared,
                self._prepared.token,
                log_db=self.log_db,
                backup_dir=self.backup_dir,
                # On the car the approved pack decides the reset; the checkbox is for the simulator.
                perform_ecu_reset=None if is_live else self.reset_check.isChecked(),
                trace_hook=self._append_trace,
            )
        except WriteOutcomeError as exc:
            self._render_trace()
            self._refresh_backups_view()
            if exc.module_changed is not False:
                # The module may hold the new value: keep the restore path open.
                self._last_executed = self._prepared
                self.restore_btn.setEnabled(self._prepared.spec.restore_supported)
            self.output.setPlainText(pick("فشل تنفيذ UDS:", "UDS execution failed:") + f" {exc}")
            self._invalidate_prepared()
            return None
        except (OSError, ValueError, RuntimeError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("فشل تنفيذ UDS:", "UDS execution failed:") + f" {exc}")
            self._invalidate_prepared()
            return None
        self._render_trace()
        self._refresh_backups_view()
        self._last_executed = self._prepared
        self.apply_btn.setEnabled(False)
        self.restore_btn.setEnabled(self._prepared.spec.restore_supported)
        self._prepared = None
        if self.cap_box.currentData() is not None and self.cap_box.currentData().kind == "coding":
            try:
                self._load_bytes_into_matrix(hex_to_bytes(res["readback_hex"]), self.cap_box.currentData().bit_labels)
            except ValueError:
                pass
        if res["kind"] != "coding":
            self.output.setPlainText(pick("أقرّت الوحدة باستلام الأمر. لم تُقرأ الحالة بصورة مستقلة.",
                                          "Command acknowledged. State has not been independently read."))
            return res
        if not res["readback_ok"]:
            self.output.setPlainText(pick("لم تتطابق إعادة القراءة مع التغيير المطلوب.",
                                          "Readback differs from the requested change.")
                                     + f"  {res['after_hex']} / {res['readback_hex']}")
            return res
        where = _origin_words(res["origin"])
        reset = pick("اتعملت", "done") if res["ecu_reset_done"] else pick("ما اتعملتش", "not done")
        self.output.setPlainText(pick(
            f"تم التنفيذ ({where}): قبل={res['before_hex']} · بعد={res['after_hex']} · "
            f"إعادة القراءة={res['readback_hex']} (مطابقة) · "
            f"إعادة تشغيل الوحدة (0x11): {reset}\nالنسخة الاحتياطية: {res.get('backup_path') or '—'}\nالسلوك الفعلي: غير مُختبر",
            f"Executed ({where}): before={res['before_hex']} · after={res['after_hex']} · "
            f"readback={res['readback_hex']} (matches) · "
            f"module reset (0x11): {reset}\nBackup: {res.get('backup_path') or '—'}\nPhysical behavior: untested",
        ))
        return res

    def restore_action(self) -> dict | None:
        if self._last_executed is None:
            return None
        transport, _ = self._transport()
        try:
            res = restore_uds_action(
                transport,
                self._last_executed,
                log_db=self.log_db,
                trace_hook=self._append_trace,
            )
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self._render_trace()
            self.output.setPlainText(pick("فشل الاسترجاع:", "Restore failed:") + f" {exc}")
            return None
        self._render_trace()
        self.restore_btn.setEnabled(False)
        if res["write_status"] == "not_needed":
            self.output.setPlainText(pick(
                f"الوحدة أصلًا على القيمة الأصلية ({res['restored_hex']})، فمفيش أمر اتبعت.",
                f"The module already holds the original value ({res['restored_hex']}); nothing was sent.",
            ))
            return res
        if res["readback_ok"] is not True:
            self.output.setPlainText(pick("الاسترجاع غير مؤكد بإعادة قراءة مطابقة.",
                                          "Restoration has not been verified by a matching readback."))
            return res
        self.output.setPlainText(pick(
            f"تم استرجاع الأصل: {res['restored_hex']} (إعادة القراءة مطابقة)\nالسلوك الفعلي: غير مُختبر",
            f"Restored original: {res['restored_hex']} (readback matches)\nPhysical behavior: untested",
        ))
        return res

    def approve_for_car(self) -> dict | None:
        """The owner approves one installed pack function for this car, after reading its details."""
        candidates = list(self._approval_candidates)
        if not candidates:
            self.output.setPlainText(pick(
                "مفيش وظيفة من الحزم مطابقة ومستنية اعتماد. افحص الوحدات الأول.",
                "No matching pack function awaits approval. Scan the modules first.",
            ))
            return None
        titles = [f"{pick(s.title_ar, s.title_en)} · {s.module_id} · 0x{s.identifier:04X}" for s in candidates]
        index = 0 if len(candidates) == 1 else self._ask_choice(pick("اختار الوظيفة", "Choose the function"), titles)
        if index is None:
            return None
        spec = candidates[index]
        values = "\n".join(f"  {name}: {bytes_to_hex(value)}" for name, value in spec.options.items())
        text = pick(
            f"{spec.title_ar}\nالوحدة: {spec.module_id} (برنامج {spec.software_version})\n"
            f"المعرّف: 0x{spec.identifier:04X}\nالقيم:\n{values}\nالمصدر: {spec.source}\n"
            f"بصمة الحزمة: {spec.pack_sha256[:16]}\n\n"
            "بالاعتماد ده انت بتقول إن المصدر ده موثوق، وإن الإجراء معمول لوحدة عربيتك بالإصدار ده. "
            "بعده تقدر تعمل معاينة وتنفيذ على العربية، وكل تنفيذ ليه نسخة احتياطية واسترجاع. أعتمد؟",
            f"{spec.title_en}\nModule: {spec.module_id} (software {spec.software_version})\n"
            f"Identifier: 0x{spec.identifier:04X}\nValues:\n{values}\nSource: {spec.source}\n"
            f"Pack fingerprint: {spec.pack_sha256[:16]}\n\n"
            "Approving says you trust this source and that the procedure is for your module at this version. "
            "You can then preview and write on the car; every write has a backup and a restore. Approve?",
        )
        if not self._ask_yes(pick("اعتماد للعربية", "Approve for the car"), text):
            return None
        try:
            entry = approve_for_live(
                self.live_approvals_path, spec, approved_by="owner",
                evidence=f"approved in the coding page after reviewing the pack source: {spec.source}",
            )
        except (OSError, ValueError) as exc:
            self.output.setPlainText(pick("الاعتماد ما اتسجلش:", "Approval not saved:") + f" {exc}")
            return None
        if self._last_inventory is not None:
            self._populate_matched_specs(self._last_inventory)
        self.output.setPlainText(pick(
            f"اتعتمدت «{spec.title_ar}» لعربيتك. اختارها من القايمة واعمل معاينة.",
            f"Approved \"{spec.title_en}\" for your car. Choose it and preview.",
        ))
        return entry

    def _close_log(self, *_args) -> None:
        if self.log_db is not None:
            self.log_db.close()
            self.log_db = None

    def closeEvent(self, event) -> None:
        self._close_log()
        super().closeEvent(event)


class CodingPage(QWidget):
    """Unified, cleanly spaced Personal Coding & Companion Tools workspace."""

    def __init__(self, state):
        super().__init__()
        self.state = state
        self._companion_baseline: dict | None = None
        self._custom_tool_paths: dict[str, str] = self._load_saved_tool_paths()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(12)

        # Clean un-boxed title hierarchy matching the rest of AutoGuard
        eyebrow = QLabel(pick("التكويد والأدوات المتخصصة", "PERSONAL CODING & COMPANION TOOLS"))
        eyebrow.setObjectName("eyebrow")
        layout.addWidget(eyebrow)
        layout.addWidget(h1(pick("مركز تكويد السيارة", "Vehicle Coding Center")))
        layout.addWidget(muted(pick(
            "الإعدادات اللي تتغير من شاشة العربية نفسها · فحص قبل وبعد الأداة الخارجية · قراءة وحدات العربية (UDS)",
            "Settings you change from the car's own screen · checks before and after an external tool · "
            "reading the car's modules (UDS)",
        )))

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # ---- Tab 0: Two-column balanced workspace (My Vehicle + Companion Tools Hub) ----
        inventory = QWidget()
        self.tabs.addTab(inventory, pick("1. دليل عربيتي والأدوات المساعدة", "1. My car and external tools"))
        tab0_scroll = QScrollArea()
        tab0_scroll.setWidgetResizable(True)
        tab0_body = QWidget()
        cols = QHBoxLayout(tab0_body)
        cols.setContentsMargins(16, 16, 16, 16)
        cols.setSpacing(16)
        tab0_scroll.setWidget(tab0_body)
        t0_outer = QVBoxLayout(inventory)
        t0_outer.setContentsMargins(0, 0, 0, 0)
        t0_outer.addWidget(tab0_scroll)

        # Left Column: Vehicle Options & File Inspectors
        left_card = Card(margins=20)
        l_head = QHBoxLayout()
        l_head.setSpacing(12)
        l_head.addWidget(icons.tile("car", theme.TEXT, theme.PRIMARY_SOFT, size=42))
        l_titles = QVBoxLayout()
        l_titles.setSpacing(2)
        l_titles.addWidget(h2(pick("اعرف إيه يتعدّل في عربيتك", "Check Your Vehicle Options")))
        l_titles.addWidget(muted(pick(
            "شوف الميزات المجانية من شاشة العربية الأول قبل ما تحتاج لأي أداة خارجية.",
            "Check free owner-menu settings first before reaching for any external tool.",
        )))
        l_head.addLayout(l_titles, 1)
        left_card.lay.addLayout(l_head)
        left_card.lay.addWidget(hline())

        quick_row = QHBoxLayout()
        quick_row.addWidget(wrap(pick("اختيار سريع:", "Quick pick:"), bold=True))
        self.quick_pick = QComboBox()
        _no_overflow(self.quick_pick)
        self.quick_pick.addItem(pick("— اختر عربية موثقة أو اكتب بالأسفل —", "— Pick a documented vehicle —"), None)
        for make, model, year, market in _known_manual_vehicles():
            self.quick_pick.addItem(f"{make} {model} {year} ({market})", (make, model, year, market))
        self.quick_pick.currentIndexChanged.connect(self._apply_quick_pick)
        quick_row.addWidget(self.quick_pick, 1)
        left_card.lay.addLayout(quick_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.fields: dict[str, QLineEdit] = {}
        spec_fields = (
            ("make", pick("الماركة", "Make"), 0, 0),
            ("model", pick("الموديل", "Model"), 0, 2),
            ("year", pick("سنة الموديل", "Model year"), 1, 0),
            ("market", pick("سوق البيع", "Sales market"), 1, 2),
        )
        for key, label, r, c in spec_fields:
            grid.addWidget(QLabel(label), r, c)
            field = QLineEdit()
            if key == "market":
                field.setPlaceholderText(pick("مثال: Kuwait / UK / US", "e.g. Kuwait / UK / US"))
            grid.addWidget(field, r, c + 1)
            self.fields[key] = field
        left_card.lay.addLayout(grid)

        profile = state.vehicle_profile() or {}
        if not profile:
            active = state.repo.get_setting("active_vehicle_id")
            profile = next((v for v in state.repo.list_vehicles() if str(v["id"]) == str(active)), {})
        for key, field in self.fields.items():
            if profile.get(key):
                field.setText(str(profile[key]))

        self.search = button(pick("عرض الخيارات الموثقة", "Find documented options"), "primary", self.show_options)
        left_card.lay.addWidget(self.search)

        self.result = QTextBrowser()
        self.result.setOpenExternalLinks(True)
        self.result.setMinimumHeight(210)
        left_card.lay.addWidget(self.result, 1)
        for field in self.fields.values():
            field.textChanged.connect(self.result.clear)
            field.returnPressed.connect(self.show_options)
        self.fields["make"].textChanged.connect(self._sync_companion_from_make)

        left_card.lay.addWidget(hline())
        files_w = QWidget()
        files_w.setObjectName("cardRow")
        # T17: five buttons in one row pushed the first tab wider than a 1080 window; two per row fit.
        files_row = QGridLayout(files_w)
        files_row.setContentsMargins(0, 0, 0, 0)
        files_row.setSpacing(8)
        self.quick_files_btn = button(pick("ملفات جاهزة / المحفوظة", "Quick / Saved files"), "link", self._show_quick_files_menu)
        for i, b in enumerate((
            button(pick("قراءة OBD حية", "Live OBD"), "link", self.connect_reader),
            button(pick("فحص تسجيل CSV", "Inspect CSV"), "link", self.open_recording),
            button(pick("جرد وحدات JSON", "Inspect JSON"), "link", self.open_inventory),
            button(pick("ملف Ford .abt", "Inspect .abt"), "link", self.open_abt),
            self.quick_files_btn,
        )):
            files_row.addWidget(b, i // 2, i % 2)
        files_row.setColumnStretch(2, 1)
        left_card.lay.addWidget(files_w)
        cols.addWidget(left_card, 3)

        # Right Column: Companion Specialist Tools Supervisor
        right_col = QVBoxLayout()
        right_col.setSpacing(14)

        hero_comp = QFrame()
        hero_comp.setObjectName("connectPanel")
        hc_lay = QVBoxLayout(hero_comp)
        hc_lay.setContentsMargins(20, 18, 20, 18)
        hc_lay.setSpacing(10)

        hc_head = QHBoxLayout()
        hc_head.setSpacing(10)
        hc_head.addWidget(icons.tile("plug", theme.ON_CHROME, theme.CHROME_2, size=40))
        hc_titles = QVBoxLayout()
        hc_titles.setSpacing(2)
        hc_titles.addWidget(h2(pick("مساعد الأدوات المتخصصة", "External specialist tools")))
        hc_titles.addWidget(wrap(pick(
            "برامج خارجية زي FORScan وVCDS وBimmerCode وKDS. البرنامج بيفحص العربية قبلها وبعدها.",
            "Outside programs such as FORScan, VCDS, BimmerCode and KDS. AutoGuard checks the car before and after.",
        )))
        hc_head.addLayout(hc_titles, 1)
        hc_lay.addLayout(hc_head)

        self.companion_box = QComboBox()
        _no_overflow(self.companion_box)
        for tool in COMPANION_CATALOG:
            self.companion_box.addItem(f"{tool.tool_name} — {pick(tool.brand_label_ar, tool.brand_label_en)}", tool.id)
        self.companion_box.currentIndexChanged.connect(self._update_companion_details)
        hc_lay.addWidget(self.companion_box)

        self.companion_info = wrap("")
        hc_lay.addWidget(self.companion_info)

        comp_btns1 = QHBoxLayout()
        comp_btns1.setSpacing(8)
        self.companion_launch_btn = button(pick("تشغيل الأداة / فتح الموقع", "Launch tool / site"), "connectAction", self.launch_companion_tool)
        self.companion_browse_btn = button(pick("تحديد ملف الأداة...", "Locate .exe"), "onNavy", self._browse_companion_exe)
        comp_btns1.addWidget(self.companion_launch_btn, 1)
        comp_btns1.addWidget(self.companion_browse_btn)
        hc_lay.addLayout(comp_btns1)

        self.companion_preflight_btn = button(
            pick("1. فحص الأمان وتحرير منفذ COM قبل الفتح", "1. Check, then free the COM port"),
            "onNavy",
            self.companion_preflight,
        )
        hc_lay.addWidget(self.companion_preflight_btn)
        right_col.addWidget(hero_comp)

        audit_card = Card(margins=18)
        audit_card.lay.addWidget(h2(pick("2. المراجعة بعد التعديل بالأداة الخارجية", "2. Check after the change")))
        audit_card.lay.addWidget(muted(pick(
            "قارن ملفين .abt (قبل/بعد) لاكتشاف البتّات المتغيرة، أو افحص ظهور أي عطل جديد بعد التعديل.",
            "Compare Before vs After .abt files bit-by-bit, or audit ECUs for newly triggered DTCs.",
        )))
        audit_btns = QWidget()
        audit_btns.setObjectName("cardRow")
        ab_lay = QVBoxLayout(audit_btns)  # T17: side by side they made the first tab scroll sideways
        ab_lay.setContentsMargins(0, 2, 0, 2)
        ab_lay.setSpacing(8)
        self.companion_diff_btn = button(pick("مقارنة قبل/بعد (.abt)", "Diff .abt files"), "primary", self._pick_and_compare_abt)
        self.companion_post_dtc_btn = button(pick("فحص أعطال ما بعد التعديل", "Audit post-coding DTCs"), "", self.companion_post_audit)
        ab_lay.addWidget(self.companion_diff_btn)
        ab_lay.addWidget(self.companion_post_dtc_btn)
        audit_card.lay.addWidget(audit_btns)

        self.companion_output = QTextBrowser()
        self.companion_output.setMinimumHeight(130)
        audit_card.lay.addWidget(self.companion_output, 1)
        right_col.addWidget(audit_card, 1)

        cols.addLayout(right_col, 2)
        self.tab0_cols = cols
        self._tab0_stack = _StackWhenNarrow(cols, tab0_scroll.viewport())

        # ---- Tab 1: Offline Sandbox ----
        try:
            bench = BenchWidget()
        except (OSError, sqlite3.Error):
            bench = QLabel(pick("تعذر فتح قاعدة المحاكاة المحلية.", "Unable to open the local simulation database."))
        self.tabs.addTab(bench, pick("2. تدريب أوفلاين (محاكاة)", "2. Offline sandbox"))

        # ---- Tab 2: Live/Simulator UDS Pro ----
        try:
            self.uds_widget = UdsCodingWidget()
        except (OSError, sqlite3.Error):
            self.uds_widget = QLabel(pick("تعذر تهيئة سجل UDS.", "Unable to initialize the UDS log."))
        self.tabs.addTab(self.uds_widget, pick("3. فاحص الوحدات (UDS Pro)", "3. ECU scanner (UDS Pro)"))

        self._sync_companion_from_make()
        self._update_companion_details()

    def _load_saved_tool_paths(self) -> dict[str, str]:
        raw = self.state.repo.get_setting("companion_tool_paths")
        if not raw:
            return {}
        try:
            data = json.loads(raw)
            return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except (ValueError, TypeError):
            return {}

    def _save_tool_paths(self) -> None:
        self.state.repo.set_setting(
            "companion_tool_paths",
            json.dumps(self._custom_tool_paths, ensure_ascii=False),
        )

    def _current_companion_tool(self) -> CompanionTool:
        tid = self.companion_box.currentData()
        return next((t for t in COMPANION_CATALOG if t.id == tid), COMPANION_CATALOG[0])

    def _sync_companion_from_make(self) -> None:
        make_txt = self.fields["make"].text().strip()
        match = recommend_companion_tool(make_txt)
        if match is not None:
            idx = self.companion_box.findData(match.id)
            if idx >= 0:
                self.companion_box.setCurrentIndex(idx)

    def _update_companion_details(self) -> None:
        tool = self._current_companion_tool()
        installed = detect_installed_executable(tool, self._custom_tool_paths.get(tool.id))
        status = pick(f"مثبتة محليًا: {installed.name}", f"Installed locally: {installed.name}") if installed else pick(
            "غير مثبتة محليًا — يفتح الموقع الرسمي", "Not installed locally — opens official site"
        )
        self.companion_info.setText(pick(
            f"الكابل المطلوب: {tool.adapter_ar}\nتنبيه مهم: {tool.warning_ar}\nالحالة: {status}",
            f"Required adapter: {tool.adapter_en}\nWarning: {tool.warning_en}\nStatus: {status}",
        ))
        self.companion_launch_btn.setText(
            pick(f"تشغيل {tool.tool_name}", f"Launch {tool.tool_name}") if installed else
            pick(f"فتح موقع {tool.tool_name}", f"Open {tool.tool_name} site")
        )

    def _browse_companion_exe(self) -> None:
        tool = self._current_companion_tool()
        start_dir = str(smart_open_dir("companion_exe"))
        name, _ = QFileDialog.getOpenFileName(
            self,
            pick(f"حدد ملف تشغيل {tool.tool_name}", f"Select {tool.tool_name} executable"),
            start_dir,
            "Executable (*.exe);;All (*)",
        )
        if name:
            remember_dir("companion_exe", name)
            self._custom_tool_paths[tool.id] = name
            self._save_tool_paths()
            self._update_companion_details()

    def launch_companion_tool(self) -> str:
        tool = self._current_companion_tool()
        installed = detect_installed_executable(tool, self._custom_tool_paths.get(tool.id))
        if installed is not None and sys.platform == "win32":
            subprocess.Popen([str(installed)])
            self.companion_output.setPlainText(pick(
                f"تم تشغيل {tool.tool_name} من {installed}. استخدم زرار فحص الأعطال بعد ما تخلص شغلك.",
                f"Launched {tool.tool_name} from {installed}. Run Post-Coding DTC Audit once finished.",
            ))
            return str(installed)
        QDesktopServices.openUrl(QUrl(tool.url))
        self.companion_output.setPlainText(pick(
            f"تم فتح الصفحة الرسمية لـ {tool.tool_name}: {tool.url}",
            f"Opened official page for {tool.tool_name}: {tool.url}",
        ))
        return tool.url

    def companion_preflight(self) -> dict | None:
        transport, _ = self.uds_widget._transport()
        try:
            self._companion_baseline = None
            snap = self.uds_widget._read_operation(transport, lambda: run_preflight_and_release_port(transport))
            snap["port"] = self.uds_widget.port_box.currentData()
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self.companion_output.setPlainText(pick("فشل الفحص المبدئي:", "Pre-flight check failed:") + f" {exc}")
            return None
        self._companion_baseline = snap
        dtcs = snap["baseline_dtcs"]
        dtc_summary = ", ".join(f"{m}:{len(c)}" for m, c in dtcs.items()) or "—"
        self.companion_output.setPlainText(pick(
            f"جاهز لفتح الأداة الخارجية (منفذ COM محرر).\nالبطارية: {snap['voltage_v']}V (آمن={snap['voltage_ok']})\n"
            f"أعطال قبل التعديل: {dtc_summary}",
            f"Ready for external tool (COM port released).\nBattery: {snap['voltage_v']}V (ok={snap['voltage_ok']})\n"
            f"Baseline DTCs: {dtc_summary}",
        ))
        return snap

    def _pick_and_compare_abt(self) -> None:
        start_dir = str(smart_open_dir("abt"))
        before, _ = QFileDialog.getOpenFileName(self, pick("اختر ملف .abt الأصلي (قبل)", "Select BEFORE .abt file"), start_dir, "ABT (*.abt *.txt)")
        if not before:
            return
        remember_dir("abt", before)
        after_dir = str(smart_open_dir("abt"))
        after, _ = QFileDialog.getOpenFileName(self, pick("اختر ملف .abt المعدّل (بعد)", "Select AFTER .abt file"), after_dir, "ABT (*.abt *.txt)")
        if not after:
            return
        remember_dir("abt", after)
        self.companion_compare_abt(Path(before), Path(after))

    def companion_compare_abt(self, before_path: Path, after_path: Path) -> dict | None:
        tool = self._current_companion_tool()
        try:
            diff_res = compare_before_after_abt(
                before_path,
                after_path,
                tool_id=tool.id,
                log_db=getattr(self.uds_widget, "log_db", None),
            )
        except (OSError, ValueError) as exc:
            self.companion_output.setPlainText(pick("فشلت مقارنة الملفين:", "Before/After comparison failed:") + f" {exc}")
            return None
        if not diff_res["changed_blocks"]:
            self.companion_output.setPlainText(pick("لا توجد أي فروقات بين الملفين.", "No differences found between the two files."))
            return diff_res
        lines = [pick(
            f"مقارنة {tool.tool_name}: تغيّر {diff_res['changed_count']} سطر (Checksums OK={diff_res['after_checksums_ok']}):",
            f"{tool.tool_name} diff: {diff_res['changed_count']} block(s) changed (Checksums OK={diff_res['after_checksums_ok']}):",
        )]
        for blk in diff_res["changed_blocks"][:15]:
            bits = []
            for bd in blk.get("byte_diff", []):
                btxt = ", ".join(f"B{b['bit']}:{b['before']}->{b['after']}" for b in bd["changed_bits"])
                bits.append(f"Byte{bd['byte']:02d}({btxt})")
            lines.append(f"- {blk['address']}: {blk['before_hex']} -> {blk['after_hex']} [{'; '.join(bits)}]")
        self.companion_output.setPlainText("\n".join(lines))
        return diff_res

    def companion_post_audit(self) -> dict | None:
        if self._companion_baseline is None:
            self.companion_output.setPlainText(pick(
                "شغّل «1. فحص الأمان وتحرير منفذ COM» قبل التعديل أولًا للمقارنة.",
                "Run '1. Check, then free the COM port' before modifying to capture a baseline.",
            ))
            return None
        transport, _ = self.uds_widget._transport()
        try:
            if self._companion_baseline.get("port") != self.uds_widget.port_box.currentData():
                raise ValueError(pick("تغيّر الاتصال. أعد الفحص الأول.", "Connection changed. Repeat preflight."))
            audit = self.uds_widget._read_operation(transport, lambda: audit_post_change_dtcs(transport, self._companion_baseline))
        except (OSError, ValueError, UdsTransportError, UdsNegativeResponse) as exc:
            self.companion_output.setPlainText(pick("فشل فحص ما بعد التعديل:", "Post-coding DTC audit failed:") + f" {exc}")
            return None
        if audit["clean"]:
            self.companion_output.setPlainText(pick(
                "الفحص سليم: لم تظهر أي أعطال جديدة بعد التعديل بالأداة الخارجية.",
                "Clean audit: zero new DTCs appeared after running the external tool.",
            ))
        else:
            self.companion_output.setPlainText(pick(
                f"تنبيه بعد التعديل!\nأعطال جديدة: {audit['new_dtcs'] or 'لا يوجد'}\nوحدات تعذرت قراءتها: {audit['failed_dtc_reads'] or 'لا يوجد'}",
                f"Post-coding warning!\nNew DTCs: {audit['new_dtcs'] or 'none'}\nUnreadable ECUs: {audit['failed_dtc_reads'] or 'none'}",
            ))
        return audit

    def _apply_quick_pick(self) -> None:
        data = self.quick_pick.currentData()
        if not data:
            return
        make, model, year, market = data
        self.fields["make"].setText(make)
        self.fields["model"].setText(model)
        self.fields["year"].setText(str(year))
        self.fields["market"].setText(market)
        self.show_options()

    def _build_quick_files_menu(self) -> QMenu:
        menu = QMenu(self)
        packs_dir = getattr(self.uds_widget, "packs_dir", None)
        backups_dir = getattr(self.uds_widget, "backup_dir", None)
        found = discover_quick_files(packs_dir=packs_dir, backups_dir=backups_dir)

        user_files = found["user_files"]
        if user_files:
            header = menu.addAction(pick("ملفاتك المحفوظة والمصدّرة:", "Saved and exported files:"))
            header.setEnabled(False)
            for p in user_files:
                act = menu.addAction(f"{p.name}  ({p.parent.name})")
                suf = p.suffix.lower()
                if suf == ".json":
                    act.triggered.connect(lambda _=False, path=p: self.inspect_inventory_file(path))
                elif suf in {".abt", ".txt"}:
                    act.triggered.connect(lambda _=False, path=p: self.inspect_abt_file(path))
                elif suf == ".csv":
                    act.triggered.connect(lambda _=False, path=p: self.inspect_recording_file(path))
                else:
                    act.triggered.connect(lambda _=False, path=p: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))))
            menu.addSeparator()

        samples = [p for p in found["samples"] if p.suffix.lower() == ".csv"]
        if samples:
            header = menu.addAction(pick("تسجيلات نموذجية جاهزة (CSV):", "Bundled sample recordings (CSV):"))
            header.setEnabled(False)
            for p in samples:
                act = menu.addAction(p.name)
                act.triggered.connect(lambda _=False, path=p: self.inspect_recording_file(path))
            menu.addSeparator()

        exports = user_exports_dir()
        open_exp = menu.addAction(pick(f"فتح مجلد التصديرات ({exports.name})", f"Open exports folder ({exports.name})"))
        open_exp.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(exports))))
        b_dir = Path(backups_dir) if backups_dir else user_data_dir() / "ecu_backups"
        b_dir.mkdir(parents=True, exist_ok=True)
        open_bak = menu.addAction(pick("فتح مجلد النسخ الاحتياطية (ecu_backups)", "Open ECU backups folder"))
        open_bak.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(b_dir))))
        return menu

    def _show_quick_files_menu(self) -> None:
        menu = self._build_quick_files_menu()
        menu.exec(self.quick_files_btn.mapToGlobal(self.quick_files_btn.rect().bottomLeft()))

    def open_recording(self):
        start_dir = str(smart_open_dir("recording"))
        name, _ = QFileDialog.getOpenFileName(self, pick("افتح تسجيل OBD", "Open OBD recording"), start_dir, "CSV (*.csv)")
        if not name:
            return
        remember_dir("recording", name)
        self.inspect_recording_file(Path(name))

    def inspect_recording_file(self, path: Path) -> bool:
        try:
            data = read_recording(path)
        except (OSError, ValueError, csv.Error) as exc:
            self.result.setPlainText(pick("تعذر التحقق من التسجيل.", "Unable to verify the recording.") + " " + str(exc))
            return False
        signals = ", ".join(data["nonempty_signal_columns"]) or pick("لا توجد", "None")
        self.result.setPlainText(
            pick("تسجيل محفوظ", "Saved recording") + f" ({data['origin_as_recorded']})\n"
            + pick("الملف", "File") + f": {path.name}\n"
            + pick("عدد الصفوف", "Rows") + f": {data['rows']}\n" + pick("حقول بها قيم", "Populated fields") + ": " + signals)
        return True

    def open_inventory(self):
        start_dir = str(smart_open_dir("inventory"))
        name, _ = QFileDialog.getOpenFileName(self, pick("افتح جرد الوحدات", "Open module inventory"), start_dir, "JSON (*.json)")
        if name:
            remember_dir("inventory", name)
            self.inspect_inventory_file(Path(name))

    def inspect_inventory_file(self, path: Path) -> bool:
        try:
            inv = load_inventory(path)
        except (OSError, ValueError) as exc:
            self.result.setPlainText(pick("تعذر قبول ملف جرد الوحدات.", "Unable to accept module inventory.") + " " + str(exc))
            return False
        lines = [pick(f"تم فحص {inv['module_count']} وحدة (للقراءة فقط)",
                      f"Validated {inv['module_count']} module(s) (read-only)")]
        for mod in inv["modules"]:
            sw = mod.get("software_version") or pick("غير معروف", "unknown")
            addr = mod.get("address") or "—"
            lines.append(f"- {mod['module_id']} ({mod['name']}) · {addr} · {mod['status']} · SW: {sw}")
        self.result.setPlainText("\n".join(lines))
        return True

    def open_abt(self):
        start_dir = str(smart_open_dir("abt"))
        name, _ = QFileDialog.getOpenFileName(self, pick("افتح ملف Ford As-Built (.abt)", "Open Ford As-Built (.abt)"), start_dir, "ABT (*.abt *.txt)")
        if name:
            remember_dir("abt", name)
            self.inspect_abt_file(Path(name))

    def inspect_abt_file(self, path: Path) -> bool:
        try:
            parsed = parse_abt_file(path)
        except (OSError, ValueError) as exc:
            self.result.setPlainText(pick("تعذر قراءة ملف .abt:", "Unable to parse .abt file:") + " " + str(exc))
            return False
        lines = [pick(
            f"ملف As-Built ({parsed['file']}): {parsed['block_count']} سطر · سلامة المجموع الاختباري={parsed['all_checksums_ok']} (قراءة فقط)",
            f"As-Built file ({parsed['file']}): {parsed['block_count']} line(s) · all_checksums_ok={parsed['all_checksums_ok']} (read-only)",
        )]
        for blk in parsed["blocks"][:30]:
            status = "OK" if blk["checksum_ok"] else f"BAD CS (expected {blk['expected_checksum_hex']})"
            lines.append(f"- [{blk['section']}] {blk['address']}  {blk['data_hex']}  [CS {blk['checksum_hex']} · {status}]")
        self.result.setPlainText("\n".join(lines))
        return True

    def connect_reader(self):
        dialog = LiveDialog(self.state, self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)
        dialog.exec()

    def show_options(self):
        identity = {key: field.text().strip() for key, field in self.fields.items()}
        if not all(identity.values()) or not identity["year"].isdecimal():
            self.result.setPlainText(pick("أكمل بيانات السيارة وأدخل سنة صحيحة.", "Complete the vehicle details and enter a valid year."))
            return
        try:
            identity["year"] = int(identity["year"])
            entries = discover(identity)["manual_options_to_check"]
        except (OSError, ValueError) as exc:
            self.result.setPlainText(pick("تعذرت مطابقة الدليل.", "Unable to match the manual.") + " " + str(exc))
            return
        if not entries:
            self.result.setPlainText(pick("لم نجد دليلًا مطابقًا لهذه النسخة. دعم التعديل غير مؤكد.",
                                          "No matching reference for this variant. Customization support is unknown."))
            if (identity["make"].casefold() in {"kia", "كيا"} and
                    identity["market"].casefold() in {"kw", "kuwait", "الكويت", "كويتي"}):
                self.result.append('<a href="https://www.kia.com/kw/owners/manuals-guides.html">'
                                   + pick("أدلة المالك الرسمية لدى كيا الكويت", "Kia Kuwait owner's manuals") + "</a>")
            return
        blocks = []
        for entry in entries:
            title = pick(entry["title"], entry["manual_section"])
            action = pick(entry["owner_action"], entry["owner_action_en"])
            cat_key = entry.get("category", "")
            cat = _CATEGORY_LABELS.get(cat_key)
            if cat_key == "owner_menu":
                fg, bg = theme.OK, theme.OK_SOFT
            elif cat_key == "hardware_only":
                fg, bg = theme.ATTENTION, theme.ATTENTION_SOFT
            else:
                fg, bg = theme.SYNTHETIC, theme.SYNTHETIC_SOFT
            badge_html = (
                f'<div style="display:inline-block; background:{bg}; color:{fg}; '
                f'padding:2px 8px; border-radius:4px; font-weight:600; margin:4px 0;">{escape(pick(*cat))}</div>'
                if cat else ""
            )
            link = escape(entry["source"], quote=True)
            blocks.append(
                f"<b>{escape(title)}</b><br>{badge_html}<p>{escape(action)}</p>"
                f'<a href="{link}" style="color:{theme.LINK}; font-weight:600;">{escape(entry["manual_section"])}</a>'
            )
        self.result.setHtml("<hr>".join(blocks))
