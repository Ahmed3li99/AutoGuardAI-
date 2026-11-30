<div align="center">

<img src="app/assets/logo_256.png" width="112" alt="AutoGuard logo">

# AutoGuard AI

**Offline car-trip analysis that explains what it sees, and says what it does not know.**

تحليل رحلات العربية بدون إنترنت، بيشرح اللي شافه بالعربي، وبيقول بوضوح اللي مايعرفوش.

<p>
<img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white">
<img alt="PySide6" src="https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white">
<img alt="Windows" src="https://img.shields.io/badge/Windows-desktop-0078D4?logo=windows&logoColor=white">
<img alt="Offline" src="https://img.shields.io/badge/runs-100%25%20offline-2E7D32">
<img alt="Arabic and English" src="https://img.shields.io/badge/UI-%D8%B9%D8%B1%D8%A8%D9%8A%20%7C%20English-6A1B9A">
<img alt="Tests" src="https://img.shields.io/badge/tests-553%20passing-brightgreen">
<img alt="OBD-II read only" src="https://img.shields.io/badge/OBD--II-read%20only-B71C1C">
</p>

<a href="#-what-it-does">What it does</a> ·
<a href="#%EF%B8%8F-screens">Screens</a> ·
<a href="#-how-a-trip-is-checked">How it works</a> ·
<a href="#-status">Status</a> ·
<a href="#-run-it">Run it</a> ·
<a href="#-بالعربي">بالعربي</a>

<br><br>

<table>
<tr>
<td><img src="docs/ui/t17-results-2026-11-28/en-light_top.png" alt="Results screen, English, light mode"></td>
<td><img src="docs/ui/t17-trip-2026-11-28/ar-light_playing.png" alt="Trip replay screen, Arabic, light mode"></td>
</tr>
<tr>
<td align="center"><sub>Results: the verdict, then how far to trust it</sub></td>
<td align="center"><sub>Trip replay with live values and charts (Arabic)</sub></td>
</tr>
</table>

</div>

---

A Windows desktop app and Computer Science graduation project. It reads a car trip, either a **recorded
file** or **live from an ELM327 OBD-II adapter**, and explains in plain **Arabic or English** what
looks unusual, what is normal for the car, what it may mean and what to do. Everything runs on the
PC; no data leaves it.

> [!IMPORTANT]
> **Not a diagnostic or safety system.** A finding is evidence to check, not a confirmed fault, and the
> app never clears codes or writes to the car. Real-world fault-detection accuracy is **unknown**: no
> trustworthy fault labels exist yet, and the live connection has not been tested on a real car.

## ✨ What it does

<table>
<tr>
<td width="50%" valign="top">

**🔌 Reads the car, read-only**<br>
ELM327 adapter, auto-detected. Live values, stored and pending trouble codes, the MIL, VIN when
reported, and three distance counters (odometer, since codes cleared, with the MIL on), each with its
module and time.

</td>
<td width="50%" valign="top">

**🧭 Explains every finding**<br>
What happened · what is normal · what it may mean · what to do · how we know. Severity is written in
words next to its colour, never colour alone.

</td>
</tr>
<tr>
<td valign="top">

**🛡️ Honest about its limits**<br>
A missing reading stays *unknown*, never 0. A failed scan is not "no codes". Conflicting evidence is
shown, not hidden. Models that are not approved never shape the verdict.

</td>
<td valign="top">

**🚗 Learns your car**<br>
Mark normal trips of a car as references and the app learns that car's normal. A trip with a code,
a lit MIL or a confirmed warning can never become a reference.

</td>
</tr>
<tr>
<td valign="top">

**📄 Reports you can hand over**<br>
PDF in Arabic or English, plus CSV for the data, the findings, the codes and the one case result.

</td>
<td valign="top">

**🌗 Built for real use**<br>
Arabic right-to-left and English, light and dark, keyboard navigation, large text. Every screen was
checked against ten written criteria ([T17](tasks/T17-redesign-plan-AR.md)); two Report-screen items
are still open (see Status).

</td>
</tr>
</table>

## 🖥️ Screens

<table>
<tr>
<td><img src="docs/ui/t17-home-2026-11-28/en-dark_history.png" alt="Home screen, dark mode"></td>
<td><img src="docs/ui/t17-results-2026-11-28/ar-dark_top.png" alt="Results screen, Arabic, dark mode"></td>
</tr>
<tr>
<td align="center"><sub><b>Home</b>: connect, open a file or a sample, past trips</sub></td>
<td align="center"><sub><b>Results</b> in Arabic, dark mode</sub></td>
</tr>
<tr>
<td><img src="docs/ui/t17-live-2026-11-29/en-light_connected.png" alt="Live connection dialog"></td>
<td><img src="docs/ui/t8b-counters-2026-11-29/en-dark_counters.png" alt="Live connection with distance counters"></td>
</tr>
<tr>
<td align="center"><sub><b>Live connection</b> (simulated adapter)</sub></td>
<td align="center"><sub>Each distance counter by name; unknown stays unknown</sub></td>
</tr>
<tr>
<td><img src="docs/ui/t17-cars-2026-11-29/ar-dark_with-trips.png" alt="My cars dialog, Arabic, dark mode"></td>
<td><img src="docs/ui/t17-tech-2026-11-29/en-dark_evidence.png" alt="Technical details with alert evidence"></td>
</tr>
<tr>
<td align="center"><sub><b>My cars</b>: reference trips and learning</sub></td>
<td align="center"><sub><b>Technical details</b> for specialists</sub></td>
</tr>
</table>

<details>
<summary><b>More screenshots</b> (every screen, both languages, light and dark)</summary>

All captures live in [`docs/ui/`](docs/ui/), one folder per screen. The screen inventory and the
problems each redesign fixed are in [`docs/ui/SCREENS_INVENTORY_AR.md`](docs/ui/SCREENS_INVENTORY_AR.md)
and [`tasks/T17-redesign-plan-AR.md`](tasks/T17-redesign-plan-AR.md).

<p align="center"><img src="docs/ui/t17-report-2026-11-28/ar-light_session.png" width="70%" alt="Report screen, Arabic"></p>

</details>

## 🔍 How a trip is checked

```mermaid
flowchart LR
    A["🔌 OBD-II adapter<br/>(read only)"] --> N
    B["📁 CSV · XLSX · JSON"] --> N
    N["Normalize<br/>units · time · mapping"] --> Q["Quality report<br/>gaps · missing · impossible values"]
    Q --> R["Limit rules"]
    Q --> C["Sensor consistency"]
    Q --> M["Expected vs actual<br/><i>research only</i>"]
    A --> S["Code scan · MIL<br/>distance counters"]
    R --> V["One case result<br/>completeness · quality · severity · cause"]
    C --> V
    S --> V
    M -. technical details only .-> T["Specialist view"]
    V --> O["Screen · PDF · CSV"]
```

| Check | Role | In the verdict? |
|---|---|---|
| **Limit rules**: coolant, charging voltage, RPM, frozen reading | Clear, configurable thresholds | ✅ Yes |
| **Sensor consistency**: jumps, spikes, dropouts, a stuck reading | Doubts the sensor before blaming the car | ✅ Yes |
| **Code scan**: stored and pending codes, the MIL | Kept with its time and source | ✅ Yes |
| **Expected vs actual** model | Learns what each reading should be on normal trips | 🔬 Research only, until it passes the frozen evaluation protocol (> 90 %) |

## 📊 Status

| Area | State |
|---|---|
| File import, mapping editor, unit conversion, quality report | ✅ Done and tested |
| Replay, findings, explanations (AR/EN), history, PDF and CSV | ✅ Done and tested |
| One case result with conflicting evidence shown | ✅ Done and tested |
| All ten screens redesigned (RTL/LTR, light/dark, keyboard, large text) | ✅ Done and tested, except two open Report-screen items: a very long save path widens the page ([REV-026](tasks/reviews.md)), and the reason the trouble-code button is disabled shows only in a tooltip, out of keyboard reach ([REV-027](tasks/reviews.md)) |
| Distance counters, oil readings left unknown without a maker reference | ✅ Simulated adapter |
| Live OBD-II on a real car | ⏳ Needs a field test ([T19](tasks/todo.md)) |
| Manufacturer-specific code meanings | ⏳ Needs a licensed reference ([T14](tasks/todo.md)) |
| Expected-range model approval | 🔬 Protocol drafted, [awaiting freeze](docs/evaluation/protocol-expected-range-v1.md) |
| Vehicle health %, named fault classification | ❌ Intentionally not computed: no ground truth |

**Tests:** 553 passing on Windows with exit code 0
(`$env:QT_QPA_PLATFORM="offscreen"; .venv\Scripts\python -m pytest -q`). The packaged EXE passes its
own offline self-test.

## 🚀 Run it

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1   # creates .venv and installs dependencies (internet once)
.venv\Scripts\python run.py                          # start the app
```

<details>
<summary>Build the Windows app and check it offline</summary>

```powershell
.venv\Scripts\python -m PyInstaller packaging\autoguard.spec --noconfirm --clean
dist\AutoGuardAI\AutoGuardAI.exe --selftest <empty-folder>   # writes selftest.json, two PDFs and a CSV
```

</details>

## 🗂️ Project layout

```text
app/         PySide6 interface: pages, dialogs, i18n (AR/EN), light/dark theme, icons, fonts
ai/          rules, sensor consistency, expected vs actual, approval gate, case result, explanations
core/        schema, mapping, data sources (files, OBD-II, simulated adapter), quality, coverage
database/    SQLite migrations and repositories
reporting/   PDF (Arabic and English) and CSV export
evaluation/  frozen-protocol tools: split independence, locks, metrics
experiments/ data audit, training, calibration, comparisons
research/    work kept outside the app (not packaged)
tests/       pytest + pytest-qt
docs/ · tasks/   decisions, data catalog, evaluation protocol, screen captures, task list and review log
```

## 📚 Data

carOBD Toyota Etios 2014 (129 trips, 41.7 h) is used for training, calibration and the demo samples.
VED (Apache 2.0) and APMonitor Ford and Chrysler logs are used only to check other cars. Licenses and
attribution: [ATTRIBUTION.md](ATTRIBUTION.md). Evidence for each dataset:
[DATASET_AUDIT](docs/DATASET_AUDIT.md) and [DATA_CATALOG](docs/DATA_CATALOG_AR.md).

## 🇪🇬 بالعربي

**AutoGuard AI** مشروع تخرج: برنامج ويندوز بيقرا رحلة العربية من ملف أو من محوّل OBD-II، ويشرح
بالعربي اللي شافه:
- إيه اللي حصل.
- إيه الطبيعي للعربية.
- ممكن يكون معناه إيه.
- تعمل إيه.

كل حاجة بتشتغل على الجهاز من غير إنترنت.

- **مش جهاز تشخيص:** الملاحظة دليل تتأكد منه، مش عطل مؤكد. والبرنامج عمره ما بيمسح أكواد أو بيكتب في العربية.
- **صريح في حدوده:** القراءة الناقصة «غير معروف»، مش صفر. والفحص اللي فشل مش «مفيش أكواد».
- **الحالة:** البرنامج شغال ومتجرب، ونجح فيه 553 اختبار. فاضل تجربة على عربية حقيقية، واعتماد الموديل بعد تجميد بروتوكول التقييم.

شرح المشروع للمناقشة: [docs/PROJECT_EXPLAINED_AR.md](docs/PROJECT_EXPLAINED_AR.md) ·
خطة المشروع: [docs/foundation/01-PROJECT-PLAN-AR.md](docs/foundation/01-PROJECT-PLAN-AR.md)

---

<div align="center"><sub>Computer Science graduation project · Arabic and English · offline by design</sub></div>
