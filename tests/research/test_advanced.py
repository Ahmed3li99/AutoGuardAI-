"""Research extras that are not models: selective PID reading and audio/motion fusion.

Graph, forecast and federated-training tests were deleted with those models (docs/decisions/0004-...).
"""
import wave

import numpy as np
import pandas as pd
import pytest


def test_active_scheduler_fairness_and_evidence():
    from ai.active_diagnosis import ActiveScheduler
    scheduler = ActiveScheduler(max_queries=2, budget_s=.25)
    supported = ["rpm", "speed_kmh", "control_module_voltage", "coolant_temp_c", "engine_load_pct"]
    seen = set()
    for now in range(20):
        plan = scheduler.plan(supported, now)
        assert len(plan) <= 2 and sum(p["estimated_seconds"] for p in plan) <= .25
        for item in plan:
            seen.add(item["signal"]); scheduler.observe(item["signal"], None, now)
    assert seen == set(supported)
    scheduler = ActiveScheduler()
    for now in range(10): scheduler.observe("control_module_voltage", 10, now)
    assert scheduler.summary()["patterns"]["voltage_pattern"] > .5


def test_active_obd_only_supported_read_queries():
    from test_obd_optional import FakeConn, fake_obd, Q
    from core.data_sources.obd_optional import OBDDataSource, READ_ONLY_PIDS
    conn = FakeConn(set(READ_ONLY_PIDS), {"RPM": Q(1000, "rpm")})
    clock = iter([0., 1., 2.]).__next__
    source = OBDDataSource(enabled=True, active=True, obd_module=fake_obd([conn]), clock=clock)
    source.open(); reading = source.poll_once()
    assert reading.t_s == 1 and 1 <= len(conn.queries) <= 4
    assert set(conn.queries) <= set(READ_ONLY_PIDS)
    assert any("ACTIVE_SAMPLING" in n for n in source.read_session().meta.notes)
    source.close()


def test_multimodal_files_alignment_and_event(tmp_path):
    from research.multimodal import analyse_files, audio_features, export_event_clip
    from core.schema import NormalizedSession, SessionMetadata, DataOrigin, TimeBasis
    rate, seconds = 2000, 160
    t = np.arange(rate*seconds) / rate
    amplitude = np.where(t >= 130, .5, .05)
    mono = (32767*amplitude*np.sin(2*np.pi*100*t)).astype("<i2")
    wav = tmp_path / "sound.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(np.column_stack([mono, -mono]).astype("<i2").tobytes())
    assert audio_features(wav).audio_rms.iloc[0] > .03  # stereo must not cancel
    vt = np.arange(seconds*20) / 20
    vibration = tmp_path / "accel.csv"
    pd.DataFrame({"t_s": vt, "ax": .1*np.sin(2*np.pi*3*vt), "ay": np.zeros(len(vt)),
                  "az": np.full(len(vt), 9.81)}).to_csv(vibration, index=False)
    data = pd.DataFrame({"t_s": np.arange(seconds, dtype=float), "rpm": 1400., "engine_load_pct": 40.})
    session = NormalizedSession(data, SessionMetadata("test", DataOrigin.RECORDED, TimeBasis.RELATIVE_RECORDED))
    result = analyse_files(session, wav, vibration, reference_end=100)
    assert result["aligned_seconds"] == seconds
    assert not result["events"].empty and result["events"].t_s.min() >= 130
    clip=export_event_clip(wav,tmp_path/"event.wav",result["timeline"],135)
    with wave.open(clip["audio"], "rb") as w:
        assert w.getnframes()/w.getframerate() == 10
    readings=pd.read_csv(clip["readings"])
    assert readings.t_s.min()==130 and "rpm" in readings and readings.clip_time_s.min()==0
    with pytest.raises(ValueError, match="preserve"):
        export_event_clip(wav,wav,result["timeline"],135)
    with pytest.raises(ValueError, match="aligned"):
        analyse_files(session, wav, vibration, audio_offset=1000, reference_end=100)
