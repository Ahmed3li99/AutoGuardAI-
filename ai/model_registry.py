"""Discovers which detectors are usable on this machine and why not."""
from __future__ import annotations

import logging
from pathlib import Path

from ai.normal_behavior import NormalBehaviorModel
from core.paths import MODELS_DIR

log = logging.getLogger(__name__)
NBM_DIR = MODELS_DIR / "normal_behavior"
NBM_DRIVETRAIN_DIR = MODELS_DIR / "normal_behavior_drivetrain"
FULL_INPUTS = ["rpm", "speed_kmh", "coolant_temp_c", "engine_load_pct", "throttle_pct",
               "manifold_pressure_kpa", "intake_air_temp_c", "control_module_voltage"]
FULL_MIN = 6      # at least 6 of the 8 inputs present -> full model


def choose_variant(signals: list[str] | None) -> str:
    if signals is None:
        return "full"
    present = sum(1 for c in FULL_INPUTS if c in signals)
    if present >= FULL_MIN or not {"rpm", "speed_kmh"} <= set(signals):
        return "full"
    return "drivetrain"


class ModelRegistry:
    """Loads the learned model used by the analysis. Isolation Forest and MOMENT were removed from the
    product on 2026-11-27 (docs/decisions/0001-remove-iforest-moment-AR.md); their code is in research/."""

    def __init__(self, nbm_dir: Path = NBM_DIR, vehicle_id: int | None = None,
                 nbm_drivetrain_dir: Path = NBM_DRIVETRAIN_DIR, powertrain: str = ""):
        self.nbm_dir = nbm_dir
        self.nbm_drivetrain_dir = nbm_drivetrain_dir
        self.vehicle_id = vehicle_id     # if this car has a personal model, it replaces the base one
        self.powertrain = powertrain     # "", "ice", "hybrid" or "ev" from the car profile
        self._nbm_cache: dict[str, NormalBehaviorModel | None] = {}
        self._nbm_status: dict[str, dict] = {}
        self.status: dict[str, dict] = {
            "rules": {"status": "ok", "version": "rules-v1", "kind": "heuristic_rule"}}

    def expected_vs_actual(self, signals: list[str] | None = None) -> NormalBehaviorModel | None:
        """The expected-vs-actual model that matches the available sensors:
        'full' (8 inputs) when >= FULL_MIN of them are present, otherwise the
        'drivetrain' variant (RPM + speed only). A personal model for this car is
        used when it was learned for the same variant."""
        variant = choose_variant(signals)
        if variant in self._nbm_cache:
            self.status["expected_vs_actual"] = self._nbm_status[variant]
            return self._nbm_cache[variant]
        model, st = None, {"kind": "ml_anomaly", "variant": variant}
        try:
            from ai.personal import has_personal_model, load_personal_model
            if has_personal_model(self.vehicle_id):
                pm = load_personal_model(self.vehicle_id)
                if pm.meta.get("variant", "full") == variant:
                    model, st["scope"] = pm, "vehicle"
            if model is None:
                model = NormalBehaviorModel.load(self.nbm_dir if variant == "full" else self.nbm_drivetrain_dir)
                st["scope"] = "base"
            st.update(status="ok", version=model.version, trained_on=model.meta.get("trained_on"),
                      warning=model.meta.get("load_warning"))
            if variant == "drivetrain":
                st["note_model"] = ("Only RPM/speed-type sensors available: using the drivetrain model "
                                    "(RPM and speed only).")
        except FileNotFoundError:
            st.update(status="unavailable", reason="Model file not found (run training script).")
        except Exception as e:
            log.exception("expected-vs-actual load failed")
            st.update(status="unavailable", reason=f"{type(e).__name__}: {e}")
        self._nbm_cache[variant], self._nbm_status[variant] = model, st
        self.status["expected_vs_actual"] = st
        return model

    def load_all(self) -> dict[str, dict]:
        self.expected_vs_actual()
        return self.status
