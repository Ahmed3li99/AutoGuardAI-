# PyInstaller spec - onedir build.  Run from the project root:
#   .venv\Scripts\pyinstaller packaging\autoguard.spec --noconfirm
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "datasets" / "column_mappings"), "datasets/column_mappings"),
    (str(ROOT / "datasets" / "datasets_manifest.json"), "datasets"),
    (str(ROOT / "data" / "sample"), "data/sample"),
    (str(ROOT / "models" / "approvals.json"), "models"),   # approval gate; without it nothing is approved
    (str(ROOT / "models" / "normal_behavior"), "models/normal_behavior"),
    (str(ROOT / "models" / "normal_behavior_drivetrain"), "models/normal_behavior_drivetrain"),
    (str(ROOT / "app" / "assets"), "app/assets"),
    (str(ROOT / "app" / "personal" / "owner_options.json"), "app/personal"),
    # The mechanic's generic code definitions (OBDex, CC0) and the Egyptian street glossary its translation was
    # measured with: without them the EXE explains codes with no definition and translates with fewer terms.
    (str(ROOT / "data" / "raw" / "obdex" / "generic.min.json"), "data/raw/obdex"),
    (str(ROOT / "data" / "raw" / "glossary" / "egyptian_car_terms.csv"), "data/raw/glossary"),
    (str(ROOT / "ATTRIBUTION.md"), "."),
]
# pint ships its unit registry as a text file (needed by python-OBD); arabic_reshaper has a default config.
datas += collect_data_files("pyqtgraph") + collect_data_files("pint") + collect_data_files("arabic_reshaper")
# Isolation Forest and MOMENT are not packaged (docs/decisions/0001-remove-iforest-moment-AR.md).
hiddenimports = (collect_submodules("pyqtgraph") + collect_submodules("obd") + collect_submodules("bidi")
                 + collect_submodules("sklearn.ensemble._hist_gradient_boosting")
                 + ["sklearn.linear_model._huber", "serial.tools.list_ports"]
                 # The mechanic runs BGE-M3 on onnxruntime + tokenizers (ai/onnx_encoder.py), imported lazily;
                 # its weights stay in %LOCALAPPDATA%/AutoGuardAI/models (experiments/install_models_for_app.py).
                 + ["ai.onnx_encoder", "ai.ollama_server", "onnxruntime", "tokenizers"])

a = Analysis(
    [str(ROOT / "run.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
               "IPython", "jupyter", "pytest", "torch", "transformers", "sentence_transformers", "momentfm",
               "research",
               # Ported 0x27 unlock algorithms (UnlockECU, SA2): kept in the source tree, not shipped (plan of
               # 6 Dec 2026, phase 1). The coding page and executor run without them; a key can be typed by hand.
               "app.personal.security_providers"],
    noarchive=False,
)
# Qt uses Windows' unversioned ICU API. A third-party Poppler directory on PATH
# can make dependency discovery collect its incompatible version-suffixed ICU.
# Let Windows resolve its own icuuc.dll instead of shadowing it in _internal.
a.binaries = [entry for entry in a.binaries if Path(entry[0]).name.lower() != "icuuc.dll"]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="AutoGuardAI", console=False,
          icon=str(ROOT / "app" / "assets" / "app.ico"),
          upx=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="AutoGuardAI")
