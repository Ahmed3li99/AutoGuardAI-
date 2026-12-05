"""Model folders for the mechanic: the user's copy first, then models/ beside the code; and the copy script."""
import json
import sys
from pathlib import Path

from ai import model_paths


def _fill(root: Path, parts=None):
    for key, rel in model_paths.PARTS.items():
        if parts is not None and key not in parts:
            continue
        for name in model_paths.REQUIRED[key]:
            (root / rel / name).parent.mkdir(parents=True, exist_ok=True)
            (root / rel / name).write_bytes(b"x" * 10)


def test_user_copy_wins_only_when_complete(tmp_path, monkeypatch):
    user, repo = tmp_path / "user", tmp_path / "repo"
    monkeypatch.setattr(model_paths, "user_models_dir", lambda: user)
    monkeypatch.setattr(model_paths, "resource_root", lambda: repo)
    _fill(repo / "models")
    _fill(user, parts={"tfidf"})
    (user / "complaint_system_m3").mkdir(parents=True)
    (user / "complaint_system_m3" / "classifier.joblib").write_bytes(b"partial")      # incomplete part
    dirs = model_paths.model_dirs()
    assert dirs["tfidf"] == user / "complaint_system"
    assert dirs["m3"] == repo / "models" / "complaint_system_m3"
    assert model_paths.missing_files(dirs) == []


def test_missing_files_name_what_the_app_needs(tmp_path, monkeypatch):
    monkeypatch.setattr(model_paths, "user_models_dir", lambda: tmp_path / "u")
    monkeypatch.setattr(model_paths, "resource_root", lambda: tmp_path / "r")
    missing = [m.replace("\\", "/") for m in model_paths.missing_files()]
    assert any(m.endswith("bge-m3/onnx/model.onnx_data") for m in missing) and len(missing) == 7
    assert not any(m.endswith("pytorch_model.bin") for m in missing)   # the app runs BGE-M3 on ONNX


def test_install_copies_once_and_records_hashes(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments"))
    from install_models_for_app import install
    src, dst = tmp_path / "models", tmp_path / "user"
    _fill(src)
    (src / "embeddings" / "bge-m3" / "pytorch_model.bin").write_bytes(b"w" * 10)   # experiments only
    manifest = install(src, dst)
    assert len(manifest["files"]) == 7 and (dst / "INSTALLED.json").exists()
    assert not (dst / "embeddings" / "bge-m3" / "pytorch_model.bin").exists()
    assert (dst / "embeddings" / "bge-m3" / "onnx" / "model.onnx_data").exists()
    stamp = (dst / "complaint_system" / "model.joblib").stat().st_mtime_ns
    install(src, dst)                                                   # identical files are not copied again
    assert (dst / "complaint_system" / "model.joblib").stat().st_mtime_ns == stamp
    assert json.loads((dst / "INSTALLED.json").read_text())["files"]["complaint_system/model.joblib"]["bytes"] == 10


def test_a_models_folder_next_to_the_packaged_program_is_used_when_the_user_folder_is_empty(tmp_path, monkeypatch):
    """A portable copy: the program and its models folder copied to another computer, nothing installed there."""
    exe_dir = tmp_path / "AutoGuardAI"
    monkeypatch.setattr(model_paths, "user_models_dir", lambda: tmp_path / "user")
    monkeypatch.setattr(model_paths, "resource_root", lambda: exe_dir / "_internal")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "AutoGuardAI.exe"))
    assert model_paths.exe_models_dir() == exe_dir / "models"
    _fill(exe_dir / "models")
    dirs = model_paths.model_dirs()
    assert dirs["encoder"] == exe_dir / "models" / "embeddings" / "bge-m3" and model_paths.missing_files(dirs) == []
    _fill(tmp_path / "user", parts={"tfidf"})                          # the user's own copy still comes first
    assert model_paths.model_dirs()["tfidf"] == tmp_path / "user" / "complaint_system"


def test_with_no_copy_anywhere_the_missing_files_are_named_in_the_user_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(model_paths, "user_models_dir", lambda: tmp_path / "user")
    monkeypatch.setattr(model_paths, "resource_root", lambda: tmp_path / "code")
    missing = model_paths.missing_files()
    assert missing and all(m.startswith(str(tmp_path / "user")) for m in missing)


def test_the_program_in_the_projects_dist_folder_finds_the_projects_own_models(tmp_path, monkeypatch):
    """The owner's desktop shortcut runs <project>/dist/AutoGuardAI/AutoGuardAI.exe: <project>/models is used when the
    user's copy is incomplete (a missing-models report on 2026-12-03 could not be reproduced)."""
    project = tmp_path / "project"
    monkeypatch.setattr(model_paths, "user_models_dir", lambda: tmp_path / "user")       # empty
    monkeypatch.setattr(model_paths, "resource_root", lambda: project / "dist" / "AutoGuardAI" / "_internal")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(project / "dist" / "AutoGuardAI" / "AutoGuardAI.exe"))
    _fill(project / "models")
    assert project / "models" in model_paths.search_places()
    dirs = model_paths.model_dirs()
    assert dirs["m3"] == project / "models" / "complaint_system_m3" and model_paths.missing_files(dirs) == []


def test_a_failed_search_leaves_a_diagnosis_in_the_log_folder_and_next_to_the_program(tmp_path, monkeypatch):
    exe_dir = tmp_path / "AutoGuardAI"
    monkeypatch.setattr(model_paths, "user_models_dir", lambda: tmp_path / "user")
    monkeypatch.setattr(model_paths, "resource_root", lambda: exe_dir / "_internal")
    monkeypatch.setattr(model_paths, "user_data_dir", lambda: tmp_path / "data")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "AutoGuardAI.exe"))
    written = model_paths.write_diagnosis()
    assert written == [str(tmp_path / "data" / "logs" / "mechanic_missing.json"), str(exe_dir / "mechanic_missing.json")]
    report = json.loads((exe_dir / "mechanic_missing.json").read_text(encoding="utf-8"))
    assert report["frozen"] and report["missing"] and str(tmp_path / "user") in report["places"]
    assert set(report) >= {"time", "pid", "executable", "cwd", "LOCALAPPDATA", "AUTOGUARD_HOME", "chosen"}
