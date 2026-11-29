"""Settings: vehicle profile, alert limits, models, adapter ports, privacy (Arabic / English)."""
from __future__ import annotations

from dataclasses import fields

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ai.rules_baseline import WHOLE_SECONDS_MIN, RuleConfig, rule_value_ok
from app.i18n import pick, tr
from app.state import AppState
from app.widgets.common import button, muted
from core.data_sources.base import DataSourceError
from core.data_sources.obd_optional import OBDDataSource
from database.connection import default_db_path

# Pairs of limits that must keep their order, with the message shown when they do not (T17, check 7).
LIMIT_ORDER = [
    ("coolant_attention_c", "coolant_warning_c",
     ("حد تحذير الحرارة لازم يكون أعلى من حد الملاحظة.", "The coolant warning limit must be above the observation limit.")),
    ("charging_low_warning_v", "charging_low_attention_v",
     ("حد تحذير فولت الشحن لازم يكون أقل من حد الملاحظة.",
      "The charging-voltage warning limit must be below the observation limit.")),
    ("charging_low_attention_v", "voltage_high_warning_v",
     ("حد الفولت العالي لازم يكون أعلى من حدود فولت الشحن.", "The high-voltage limit must be above the charging limits.")),
]


def _form(box: QGroupBox) -> QFormLayout:
    """A form whose long labels wrap above their field instead of widening the dialog (T17, check 8)."""
    f = QFormLayout(box)
    f.setRowWrapPolicy(QFormLayout.WrapLongRows)
    f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    return f


def _label(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    return lab


RULE_LABELS = {
    "coolant_attention_c": ("حرارة المحرك — حد الملاحظة (°م)", "Coolant — observation limit (°C)"),
    "coolant_warning_c": ("حرارة المحرك — حد التحذير (°م)", "Coolant — warning limit (°C)"),
    "coolant_min_duration_s": ("أقل مدة لتنبيه الحرارة (ثانية)", "Coolant alert minimum duration (s)"),
    "running_rpm": ("المحرك يعتبر شغال فوق (لفة/دقيقة)", "Engine counts as running above (rpm)"),
    "charging_low_attention_v": ("فولت الشحن — حد الملاحظة (فولت)", "Charging voltage — observation limit (V)"),
    "charging_low_warning_v": ("فولت الشحن — حد التحذير (فولت)", "Charging voltage — warning limit (V)"),
    "voltage_high_warning_v": ("فولت عالي — حد التحذير (فولت)", "High voltage — warning limit (V)"),
    "voltage_min_duration_s": ("أقل مدة لتنبيه الفولت (ثانية)", "Voltage alert minimum duration (s)"),
    "rpm_high_attention": ("لفات عالية — حد الملاحظة", "High RPM — observation limit"),
    "rpm_min_duration_s": ("أقل مدة لتنبيه اللفات (ثانية)", "RPM alert minimum duration (s)"),
    "stuck_window_s": ("مدة «القراءة الواقفة» (ثانية)", "Frozen-reading window (s)"),
    "stuck_speed_change_kmh": ("تغيّر السرعة المطلوب لاكتشاف القراءة الواقفة (كم/س)",
                               "Speed change needed to detect a frozen reading (km/h)"),
}


class SettingsPage(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setSpacing(12)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        # ---- appearance (T16) -----------------------------------------
        abox = QGroupBox(pick("المظهر", "Appearance"))
        al = _form(abox)
        self.appearance = QComboBox()
        for ar, en, key in (("يتبع النظام", "Follow the system", "system"), ("فاتح", "Light", "light"),
                            ("داكن", "Dark", "dark")):
            self.appearance.addItem(pick(ar, en), key)
        self.appearance.setCurrentIndex(self.appearance.findData(state.appearance))
        self.appearance.currentIndexChanged.connect(
            lambda _i: state.set_appearance(self.appearance.currentData()))
        al.addRow(_label(pick("الوضع", "Mode")), self.appearance)
        lay.addWidget(abox)

        # ---- vehicle profile ------------------------------------------
        vbox = QGroupBox(pick("بيانات العربية", "Vehicle profile"))
        vf = _form(vbox)
        vf.addRow(muted(pick("بتكتبها إنت، وبتتحفظ مع الرحلات الجديدة.", "Entered by you, attached to new trips.")))
        self.v_name, self.v_make, self.v_model, self.v_fuel = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.v_year = QSpinBox()
        self.v_year.setRange(0, 2100)
        self.v_year.setSpecialValueText(pick("مش معروف", "unknown"))
        self.v_notes = QLineEdit()
        for lab, w in ((pick("الاسم", "Name"), self.v_name), (pick("الماركة", "Make"), self.v_make),
                       (pick("الموديل", "Model"), self.v_model), (pick("سنة الصنع", "Year"), self.v_year),
                       (pick("نوع الوقود", "Fuel"), self.v_fuel), (pick("ملاحظات", "Notes"), self.v_notes)):
            vf.addRow(_label(lab), w)
        self.profile_status = muted("")
        vf.addRow(self._save_row(button(pick("احفظ", "Save profile"), "primary", self.save_profile),
                                 self.profile_status))
        lay.addWidget(vbox)

        # ---- rules -----------------------------------------------------
        rbox = QGroupBox(pick("حدود التنبيه", "Alert limits"))
        rf = _form(rbox)
        rf.addRow(muted(pick("قيم تقريبية، عدّلها حسب عربيتك. دي مش مواصفات المصنع.",
                             "Heuristics: adjust them to your car. They are not manufacturer limits.")))
        self.rule_w: dict[str, QDoubleSpinBox] = {}
        cfg = state.rule_config()
        for f in fields(RuleConfig):
            w = QDoubleSpinBox()
            w.setRange(-1000, 100000)
            w.setDecimals(1)
            if f.name in WHOLE_SECONDS_MIN:              # whole seconds the analysis can run (REV-030)
                w.setDecimals(0)
                w.setMinimum(WHOLE_SECONDS_MIN[f.name])
            w.setValue(getattr(cfg, f.name))
            self.rule_w[f.name] = w
            rf.addRow(_label(pick(*RULE_LABELS.get(f.name, (f.name, f.name)))), w)
        self.rules_status = muted("")
        rf.addRow(self._save_row(button(pick("احفظ الحدود", "Save limits"), "primary", self.save_rules),
                                 button(pick("رجّع الافتراضي", "Reset defaults"), "", self.reset_rules)))
        rf.addRow(self.rules_status)
        lay.addWidget(rbox)


        # ---- hardware --------------------------------------------------
        hbox = QGroupBox(pick("محوّل OBD-II", "OBD-II adapter"))
        hl = QVBoxLayout(hbox)
        hl.addWidget(muted(pick(
            "الاتصال بيكون من «فتح الاتصال» في الشاشة الرئيسية. الزرار ده بس بيعرض منافذ الـ COM الموجودة "
            "لو حبيت تتأكد إن ويندوز شايف المحوّل. الاتصال قراءة بس — البرنامج عمره ما بيمسح أكواد الأعطال ولا "
            "بيغيّر حاجة في العربية. لسه ماتجربش على عربية حقيقية.",
            "Connect from “Open connection” on the Home screen. This button only lists COM ports so you can "
            "check that Windows sees the adapter. The connection is read-only — the app never clears trouble "
            "codes or changes anything in the car. Not yet tested on a real car.")))
        self.h_status = QLabel("")
        self.h_status.setWordWrap(True)
        hl.addWidget(self._save_row(button(pick("اعرض المنافذ", "List serial ports"), "", self.scan_ports)))
        hl.addWidget(self.h_status)
        lay.addWidget(hbox)

        # ---- privacy -----------------------------------------------------
        pbox = QGroupBox(pick("الخصوصية", "Privacy"))
        pl = QVBoxLayout(pbox)
        pl.addWidget(muted(pick(
            "البرنامج مابيتصلش بالنت خالص: مفيش تتبّع، ولا سحابة، ولا رفع داتا. كل الرحلات محفوظة على جهازك هنا:",
            "The app never connects to the internet: no tracking, no cloud, no uploads. Trips are stored only here:")))
        # Read-only field: the whole path can be read and copied, and a long path never widens the page.
        self.db_path = QLineEdit(str(default_db_path()))
        self.db_path.setReadOnly(True)
        self.db_path.setLayoutDirection(Qt.LeftToRight)
        self.db_path.setCursorPosition(0)
        pl.addWidget(self.db_path)
        pl.addWidget(muted(pick("تقدر تمسح السجل من الشاشة الرئيسية.", "Delete history from the Home screen.")))
        lay.addWidget(pbox)
        lay.addStretch()
        self._load_profile()

    @staticmethod
    def _save_row(*widgets) -> QWidget:
        row = QWidget()
        row.setObjectName("cardRow")                     # transparent: no grey strip inside the group
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        for w in widgets:
            lay.addWidget(w)
        lay.addStretch()
        return row

    # ---- actions ------------------------------------------------------
    def _load_profile(self) -> None:
        # The current car: the one Save writes to and new trips attach to. It used to load the car of the open
        # trip, so saving could overwrite a different car (T17).
        active = self.state.repo.get_setting("active_vehicle_id")
        p = next((v for v in self.state.repo.list_vehicles() if v["id"] == active), None)
        if p:
            self.v_name.setText(p["name"] or "")
            self.v_make.setText(p["make"] or "")
            self.v_model.setText(p["model"] or "")
            self.v_year.setValue(p["year"] or 0)
            self.v_fuel.setText(p["fuel"] or "")
            self.v_notes.setText(p["notes"] or "")

    def save_profile(self) -> None:
        cur = self.state.repo.get_setting("active_vehicle_id")
        vid = self.state.repo.save_vehicle(self.v_name.text() or pick("عربيتي", "My car"), self.v_make.text(),
                                           self.v_model.text(), self.v_year.value() or None, self.v_fuel.text(),
                                           self.v_notes.text(), vehicle_id=cur)
        self.state.repo.set_setting("active_vehicle_id", vid)
        self.profile_status.setText(pick("اتحفظت بيانات العربية.", "Vehicle profile saved."))

    def save_rules(self) -> None:
        values = {k: w.value() for k, w in self.rule_w.items()}
        problems = [pick(*msg) for low, high, msg in LIMIT_ORDER if not values[low] < values[high]]
        problems += [pick(f"«{pick(*RULE_LABELS[k])}» مينفعش تكون سالبة.", f"“{pick(*RULE_LABELS[k])}” cannot be negative.")
                     for k, v in values.items() if v < 0 and k in RULE_LABELS]
        problems += [pick(f"«{pick(*RULE_LABELS[k])}» لازم تكون ثواني كاملة، {WHOLE_SECONDS_MIN[k]} أو أكتر.",
                          f"“{pick(*RULE_LABELS[k])}” must be whole seconds, {WHOLE_SECONDS_MIN[k]} or more.")
                     for k, v in values.items() if v >= 0 and not rule_value_ok(k, v)]
        if problems:                                     # contradictory limits would give wrong alerts
            self.rules_status.setText(tr("not_saved_prefix") + " ".join(problems))
            return
        self.state.repo.set_setting("rule_config", values)
        self.rules_status.setText(pick("اتحفظت الحدود. حلّل الرحلة تاني عشان تتطبق.",
                                       "Limits saved. Analyse the trip again to apply them."))

    def reset_rules(self) -> None:
        d = RuleConfig()
        for k, w in self.rule_w.items():
            w.setValue(getattr(d, k))
        self.save_rules()

    def scan_ports(self) -> None:
        try:
            ports = OBDDataSource(enabled=True).list_ports()
            self.h_status.setText(pick("المنافذ: ", "Ports: ") + (", ".join(ports) or pick("مفيش", "none")))
        except DataSourceError as e:
            self.h_status.setText(str(e))
