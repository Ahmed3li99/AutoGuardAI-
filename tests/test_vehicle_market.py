"""The car's market (REV-059/060): migration v5, saving it without losing it, the cars dialog, and the mechanic."""
from app.state import AppState
from database.connection import connect
from database.repositories import Repository


def _repo(tmp_path):
    return Repository(connect(tmp_path / "m.sqlite3"))


def test_migration_adds_the_market_column(tmp_path):
    repo = _repo(tmp_path)
    cols = {r[1] for r in repo.conn.execute("PRAGMA table_info(vehicles)")}
    assert "market" in cols
    assert max(r[0] for r in repo.conn.execute("SELECT version FROM schema_version")) >= 5


def test_market_is_saved_and_kept_when_a_caller_does_not_pass_it(tmp_path):
    repo = _repo(tmp_path)
    vid = repo.save_vehicle("عربيتي", "Kia", "Sportage", 2021, market="Kuwait")
    assert repo.vehicle_market(vid) == "Kuwait"
    repo.save_vehicle("عربيتي 2", "Kia", "Sportage", 2021, vehicle_id=vid)        # settings screen: no market
    assert repo.vehicle_market(vid) == "Kuwait"
    repo.set_vehicle_market(vid, "")
    assert repo.vehicle_market(vid) == "" and repo.vehicle_market(None) == ""
    assert next(v for v in repo.list_vehicles() if v["id"] == vid)["market"] is None


def test_cars_dialog_shows_and_saves_the_market(tmp_path, qtbot):
    from app.pages.cars_dialog import CarsDialog
    state = AppState(_repo(tmp_path))
    vid = state.repo.save_vehicle("عربيتي", "Kia", "Sportage", 2021, market="Egypt")
    state.repo.set_setting("active_vehicle_id", vid)
    dialog = CarsDialog(state)
    qtbot.addWidget(dialog)
    assert dialog.market.currentData() == "Egypt"
    dialog.market.setCurrentIndex(dialog.market.findData("Kuwait"))
    assert state.repo.vehicle_market(vid) == "Kuwait"
    dialog.close()


def test_mechanic_reads_the_market_of_the_active_car(tmp_path, qtbot):
    from ai.knowledge import same_vehicle
    from app.pages.mechanic_page import MechanicPage
    state = AppState(_repo(tmp_path))
    vid = state.repo.save_vehicle("عربيتي", "Kia", "Sportage", 2021, market="Kuwait")
    state.repo.set_setting("active_vehicle_id", vid)
    page = MechanicPage(state, ask=lambda *a, **k: None)
    qtbot.addWidget(page)
    vehicle = page._vehicle()
    assert vehicle == {"make": "Kia", "model": "Sportage", "year": 2021, "market": "Kuwait"}
    assert same_vehicle("Kia Sportage 2021 (QLS / Kuwait D08)", vehicle)
