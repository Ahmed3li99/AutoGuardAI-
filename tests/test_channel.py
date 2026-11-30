"""قناة التنسيق (tools/channel.py): الرسائل والملفات الممسوكة.

كل اختبار يعمل على ملف قناة اصطناعي في tmp_path، فلا يلمس tasks/channel.md.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

SKELETON = """# قناة اختبار

## الملفات الممسوكة الآن

| الكاتب | الملفات | المهمة | منذ |
| --- | --- | --- | --- |

## الرسائل
"""


def load_module():
    spec = importlib.util.spec_from_file_location(
        "autoguard_channel", ROOT / "tools" / "channel.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def channel(tmp_path, monkeypatch):
    module = load_module()
    path = tmp_path / "channel.md"
    path.write_text(SKELETON, encoding="utf-8")
    monkeypatch.setattr(module, "CHANNEL", path)
    monkeypatch.setattr(module, "LOCK", tmp_path / ".channel.lock")
    return module


def run(module, *argv):
    module.main(list(argv))


def test_a_clean_channel_reports_nothing_open(channel, capsys):
    run(channel)
    out = capsys.readouterr().out
    assert "لا ملفات ممسوكة." in out
    assert "لا رسائل مفتوحة." in out


def test_ids_are_issued_in_order_and_zero_padded(channel):
    run(channel, "send", "claude", "gemini", "طلب أول", "--body", "نص")
    run(channel, "send", "gemini", "claude", "تسليم", "--body", "نص")
    assert [key for key, _, _ in channel.messages(channel.read())] == ["MSG-001", "MSG-002"]


def test_the_inbox_shows_only_messages_addressed_to_that_agent(channel, capsys):
    run(channel, "send", "claude", "gemini", "إلى جيمناي", "--body", "نص")
    run(channel, "send", "claude", "codex", "إلى كودكس", "--body", "نص")
    capsys.readouterr()
    run(channel, "inbox", "gemini")
    out = capsys.readouterr().out
    assert "MSG-001" in out and "MSG-002" not in out


def test_a_reply_lands_in_its_own_message_not_the_next_one(channel):
    run(channel, "send", "claude", "gemini", "الأولى", "--body", "نص أول")
    run(channel, "send", "claude", "codex", "الثانية", "--body", "نص ثان")
    run(channel, "reply", "MSG-001", "gemini", "--body", "رد على الأولى")
    bodies = {key: body for key, _, body in channel.messages(channel.read())}
    assert "رد على الأولى" in bodies["MSG-001"]
    assert "رد على الأولى" not in bodies["MSG-002"]
    assert channel.status_of(bodies["MSG-002"]).startswith("مفتوحة")


def test_closing_keeps_the_old_status_and_drops_it_from_the_inbox(channel, capsys):
    run(channel, "send", "claude", "gemini", "طلب", "--body", "نص")
    run(channel, "close", "MSG-001", "claude")
    body = channel.messages(channel.read())[0][2]
    status = channel.status_of(body)
    assert status.startswith("مغلقة") and "أغلقها claude" in status and "كانت: مفتوحة" in status
    assert not channel.is_open(body)
    capsys.readouterr()
    run(channel, "inbox", "gemini")
    assert "لا رسائل مفتوحة" in capsys.readouterr().out


def test_closing_twice_is_refused(channel):
    run(channel, "send", "claude", "gemini", "طلب", "--body", "نص")
    run(channel, "close", "MSG-001", "claude")
    with pytest.raises(SystemExit):
        run(channel, "close", "MSG-001", "claude")


def test_an_unknown_message_id_is_refused_by_name(channel):
    for command in (("show", "MSG-404"),
                    ("reply", "MSG-404", "claude", "--body", "x"),
                    ("close", "MSG-404", "claude")):
        with pytest.raises(SystemExit) as stop:
            run(channel, *command)
        assert "MSG-404" in str(stop.value)


def test_a_claim_records_the_files_and_the_task(channel):
    run(channel, "claim", "claude", "--files", "a/one.py, b/two.py", "--task", "T19")
    rows = channel.claims(channel.read())
    assert len(rows) == 1
    assert rows[0][0] == "claude"
    assert rows[0][1] == ["a/one.py", "b/two.py"]
    assert rows[0][2] == "T19"


def test_a_claim_on_a_file_another_agent_holds_fails_and_names_the_holder(channel, capsys):
    run(channel, "claim", "claude", "--files", "a/one.py", "--task", "T19")
    capsys.readouterr()
    with pytest.raises(SystemExit) as stop:
        run(channel, "claim", "codex", "--files", "a/one.py, c/three.py", "--task", "مراجعة")
    assert stop.value.code == 1
    assert "a/one.py ممسوك من claude" in capsys.readouterr().out
    assert [row[0] for row in channel.claims(channel.read())] == ["claude"]


@pytest.mark.parametrize("second", ["./tasks/todo.md", "tasks\\todo.md", "tasks/../tasks/todo.md"])
def test_the_same_file_written_another_way_is_still_a_conflict(channel, capsys, second):
    """REV-038: مسارات مختلفة النص لملف واحد كانت تمر، فيبدأ كاتبان على الملف نفسه."""
    run(channel, "claim", "codex", "--files", "tasks/todo.md", "--task", "مراجعة")
    capsys.readouterr()
    with pytest.raises(SystemExit) as stop:
        run(channel, "claim", "gemini", "--files", second, "--task", "جمع")
    assert stop.value.code == 1
    assert "ممسوك من codex" in capsys.readouterr().out
    assert [row[0] for row in channel.claims(channel.read())] == ["codex"]


def test_an_absolute_path_under_the_root_is_the_same_file(channel, capsys):
    run(channel, "claim", "codex", "--files", "tasks/todo.md", "--task", "مراجعة")
    capsys.readouterr()
    with pytest.raises(SystemExit) as stop:
        run(channel, "claim", "gemini", "--files", str(ROOT / "tasks" / "todo.md"), "--task", "جمع")
    assert stop.value.code == 1


def test_a_case_only_difference_is_a_conflict_and_names_the_recorded_path(channel, capsys):
    """على ويندوز هما ملف واحد، والرفض هنا متحفظ عن قصد."""
    run(channel, "claim", "codex", "--files", "tasks/todo.md", "--task", "مراجعة")
    capsys.readouterr()
    with pytest.raises(SystemExit) as stop:
        run(channel, "claim", "gemini", "--files", "Tasks/Todo.md", "--task", "جمع")
    assert stop.value.code == 1
    out = capsys.readouterr().out
    assert "Tasks/Todo.md ممسوك من codex" in out and "مسجَّل باسم tasks/todo.md" in out


def test_a_claim_stores_the_normalised_path(channel):
    run(channel, "claim", "claude", "--files", "./tools\\channel.py, tools/channel.py", "--task", "T")
    assert channel.claims(channel.read())[0][1] == ["tools/channel.py"]


def test_the_same_agent_reclaiming_replaces_its_row(channel):
    run(channel, "claim", "claude", "--files", "a/one.py", "--task", "T19")
    run(channel, "claim", "claude", "--files", "b/two.py", "--task", "T20")
    rows = channel.claims(channel.read())
    assert len(rows) == 1
    assert rows[0][1] == ["b/two.py"] and rows[0][2] == "T20"


def test_release_removes_only_that_agents_row(channel):
    run(channel, "claim", "claude", "--files", "a/one.py", "--task", "T19")
    run(channel, "claim", "codex", "--files", "b/two.py", "--task", "مراجعة")
    run(channel, "release", "claude")
    assert [row[0] for row in channel.claims(channel.read())] == ["codex"]


def test_releasing_nothing_is_refused(channel):
    with pytest.raises(SystemExit):
        run(channel, "release", "gemini")


def test_claims_and_messages_do_not_disturb_each_other(channel):
    run(channel, "send", "claude", "gemini", "طلب", "--body", "نص")
    run(channel, "claim", "claude", "--files", "a/one.py", "--task", "T19")
    run(channel, "send", "claude", "codex", "مراجعة", "--body", "نص")
    assert len(channel.messages(channel.read())) == 2
    assert [row[0] for row in channel.claims(channel.read())] == ["claude"]


def test_every_write_leaves_no_lock_behind(channel):
    run(channel, "send", "claude", "gemini", "طلب", "--body", "نص")
    run(channel, "claim", "claude", "--files", "a/one.py", "--task", "T19")
    assert not channel.LOCK.exists()


def test_a_channel_missing_its_headings_is_refused(channel):
    channel.CHANNEL.write_text("# قناة بلا عناوين\n", encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        run(channel, "send", "claude", "gemini", "طلب", "--body", "نص")
    assert "ناقصة عنوانًا" in str(stop.value)


def test_a_missing_channel_file_is_refused_by_path(channel):
    channel.CHANNEL.unlink()
    with pytest.raises(SystemExit) as stop:
        run(channel)
    assert str(channel.CHANNEL) in str(stop.value)


def test_the_real_channel_carries_both_headings_and_parses(channel):
    """الملف الحقيقي في المشروع يُقرأ بالأداة كما هو، دون تعديله."""
    source = (ROOT / "tasks" / "channel.md").read_text(encoding="utf-8")
    assert channel.CLAIMS_HEADING in source and channel.MESSAGES_HEADING in source
    channel.sections(source)
    for _, _, body in channel.messages(source):
        assert channel.status_of(body) != "حالة غير مكتوبة"
