"""The ported 0x27 unlock algorithms (app/personal/security_providers.py) stay in the source tree but are left out
of the EXE (plan of 6 Dec 2026, phase 1). The coding page and executor must still work without them."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WITHOUT_UNLOCK = textwrap.dedent(r"""
    import sys
    import types

    class Block:                                       # what the EXE looks like: the module is not there
        def find_spec(self, name, path=None, target=None):
            if name == "app.personal.security_providers":
                raise ImportError("not packaged")
            return None

    sys.meta_path.insert(0, Block())
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    from app.pages import personal_coding
    from app.personal import coding_executor
    from app.personal.uds_client import _sim_compute_test_key
    from app.state import AppState
    from database.connection import connect
    from database.repositories import Repository

    assert personal_coding.UNLOCK_ALGORITHMS is False and coding_executor.SUPPORTED_PROVIDERS == ()
    page = personal_coding.CodingPage(AppState(Repository(connect(sys.argv[1]))))
    uds = page.uds_widget
    assert uds._unlock_records == [] and not uds.import_db_btn.isEnabled()
    assert uds.import_unlockecu_file(__import__("pathlib").Path(sys.argv[1])) is False

    ibu = next(i for i in range(uds.read_did_ecu.count()) if uds.read_did_ecu.itemText(i).startswith("IBU "))
    uds.read_did_ecu.setCurrentIndex(ibu)
    seed = uds.request_security_seed()                 # the simulator still fills its own test key
    assert seed and uds.sec_key_input.text().replace(" ", "").upper() == _sim_compute_test_key(seed).hex().upper()
    assert uds.send_security_key() is True

    named = types.SimpleNamespace(security_provider="XorAlgo", security_parameters={}, security_ecu_name="",
                                  module_id="IBU", security_level=1)
    try:
        coding_executor._resolve_security_solution(named, None, None)
        raise SystemExit("a pack naming a 0x27 provider was accepted without the algorithms")
    except ValueError:
        pass
    assert coding_executor._resolve_security_solution(named, None, b"\x01\x02")[0] == "ManualKey"
    assert coding_executor._resolve_security_solution(
        types.SimpleNamespace(**{**vars(named), "security_provider": None}), [{"x": 1}], None) == (None, {})
    assert "app.personal.security_providers" not in sys.modules
    print("OK")
""")


def test_the_coding_page_and_executor_work_without_the_unlock_algorithms(tmp_path):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "AUTOGUARD_HOME": str(tmp_path / "home"),
           "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}
    run = subprocess.run([sys.executable, "-c", WITHOUT_UNLOCK, str(tmp_path / "page.db")], cwd=ROOT, env=env,
                         capture_output=True, text=True, encoding="utf-8", timeout=240)
    assert run.returncode == 0 and run.stdout.strip().endswith("OK"), run.stdout[-2000:] + run.stderr[-4000:]


def test_the_exe_spec_leaves_the_unlock_algorithms_out():
    spec = (ROOT / "packaging" / "autoguard.spec").read_text(encoding="utf-8")
    excludes = spec[spec.index("excludes=["):spec.index("]", spec.index("excludes=["))]
    assert '"app.personal.security_providers"' in excludes
