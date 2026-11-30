"""قناة التنسيق بين كلود وكودكس وجيمناي: الرسائل المفتوحة والملفات الممسوكة الآن.

المصدر هو tasks/channel.md. بلا وسائط يطبع كل رسالة مفتوحة وكل ملف ممسوك،
وهذا ما يُشغَّل في بداية كل مهمة قبل الكتابة في أي ملف.
"""
import argparse
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = ROOT / "tasks" / "channel.md"
LOCK = ROOT / "tasks" / ".channel.lock"
LOCK_STALE_S = 60

AGENTS = ("claude", "codex", "gemini", "owner")
CLAIMS_HEADING = "## الملفات الممسوكة الآن"
MESSAGES_HEADING = "## الرسائل"
CLAIMS_HEADER = "| الكاتب | الملفات | المهمة | منذ |\n| --- | --- | --- | --- |"
MESSAGE = re.compile(r"^### (MSG-\d+) · (.+)$", re.MULTILINE)
STATUS = re.compile(r"\*\*([^\n]+?)\*\*")
OPEN = "مفتوحة"
CLOSED = "مغلقة"


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def normalize(path):
    """هوية الملف بالنسبة لجذر المشروع (REV-038).

    `tasks/todo.md` و`./tasks/todo.md` و`tasks\\todo.md` والمسار المطلق تحت الجذر
    كلها ملف واحد، فلا يمسكه كاتبان لأن نصّه كُتب بشكل مختلف.
    """
    text = path.strip().replace("\\", "/")
    if not text:
        return ""
    candidate = Path(text)
    if candidate.is_absolute():
        try:
            text = candidate.resolve().relative_to(ROOT.resolve()).as_posix()
        except (ValueError, OSError):
            text = candidate.as_posix()
    parts = []
    for part in text.split("/"):
        if part in ("", "."):
            continue
        if part == ".." and parts and parts[-1] != "..":
            parts.pop()
            continue
        parts.append(part)
    return "/".join(parts)


def identity(path):
    """مفتاح المقارنة. ويندوز لا يفرّق بين حالتي الحرف، فاختلاف الحالة وحده تضارب (REV-038)."""
    return normalize(path).casefold()


class Lock:
    """ثلاثة عملاء يكتبون في ملف واحد، فكل كتابة تمر على قفل يُهمل بعد دقيقة."""

    def __enter__(self):
        for _ in range(120):
            if LOCK.exists() and time.time() - LOCK.stat().st_mtime > LOCK_STALE_S:
                LOCK.unlink(missing_ok=True)
            try:
                self.fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                time.sleep(0.25)
        raise SystemExit(f"القناة مقفولة: {LOCK} حديث. أعد المحاولة.")

    def __exit__(self, *_):
        os.close(self.fd)
        LOCK.unlink(missing_ok=True)


def read():
    if not CHANNEL.exists():
        raise SystemExit(f"لا توجد قناة في {CHANNEL}")
    return CHANNEL.read_text(encoding="utf-8")


def sections(source):
    """(ما قبل الملفات الممسوكة، نص الملفات الممسوكة، نص الرسائل)."""
    if CLAIMS_HEADING not in source or MESSAGES_HEADING not in source:
        raise SystemExit(f"القناة ناقصة عنوانًا: {CLAIMS_HEADING} أو {MESSAGES_HEADING}")
    start = source.index(CLAIMS_HEADING)
    split = source.index(MESSAGES_HEADING)
    return source[:start], source[start:split], source[split:]


def messages(source):
    """[(المعرّف، العنوان، النص)] بترتيب الملف."""
    text = sections(source)[2]
    found = list(MESSAGE.finditer(text))
    out = []
    for index, head in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        out.append((*head.groups(), text[head.end():end].strip()))
    return out


def status_of(body):
    found = STATUS.match(body)
    return found[1] if found else "حالة غير مكتوبة"


def is_open(body):
    return not status_of(body).startswith(CLOSED)


def recipient(body):
    """العميل المرسل إليه، من سطر الحالة، أو نص فارغ إن لم يُكتب."""
    for part in (piece.strip() for piece in status_of(body).split("·")):
        if part.startswith("إلى "):
            return part[len("إلى "):].strip()
    return ""


def claims(source):
    """[(الكاتب، [الملفات]، المهمة، منذ)]."""
    out = []
    for line in sections(source)[1].splitlines():
        line = line.strip()
        if not line.startswith("|") or line.startswith("| ---"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) == 4 and cells[0] in AGENTS:
            files = [normalize(path) for path in cells[1].split(",") if path.strip()]
            out.append((cells[0], [path for path in files if path], cells[2], cells[3]))
    return out


def render_claims(rows):
    lines = [CLAIMS_HEADING, "", CLAIMS_HEADER]
    for who, files, task, since in sorted(rows):
        lines.append(f"| {who} | {', '.join(files)} | {task} | {since} |")
    return "\n".join(lines) + "\n\n"


def save(before, claims_text, messages_text):
    CHANNEL.write_text(before + claims_text + messages_text, encoding="utf-8")


def next_id(source):
    used = [int(key.split("-")[1]) for key, _, _ in messages(source)]
    return f"MSG-{max(used, default=0) + 1:03d}"


def find(source, key):
    for found in messages(source):
        if found[0] == key:
            return found
    raise SystemExit(f"لا رسالة بالمعرّف {key}")


def cmd_list(_):
    source = read()
    rows = claims(source)
    print("الملفات الممسوكة الآن")
    if rows:
        for who, files, task, since in rows:
            print(f"  {who} | {', '.join(files)} | {task} | منذ {since}")
    else:
        print("  لا ملفات ممسوكة.")
    print()
    print("رسائل مفتوحة")
    found = [entry for entry in messages(source) if is_open(entry[2])]
    if not found:
        print("  لا رسائل مفتوحة.")
    for key, title, body in found:
        print(f"  {key} | {status_of(body)} | {title}")


def cmd_inbox(args):
    source = read()
    found = [e for e in messages(source) if is_open(e[2]) and recipient(e[2]) == args.agent]
    if not found:
        print(f"لا رسائل مفتوحة إلى {args.agent}.")
    for key, title, body in found:
        print(f"{key} | {status_of(body)} | {title}")


def cmd_show(args):
    key, title, body = find(read(), args.message.upper())
    print(f"### {key} · {title}\n\n{body}")


def cmd_send(args):
    with Lock():
        source = read()
        key = next_id(source)
        before, claims_text, messages_text = sections(source)
        block = (f"### {key} · {args.subject}\n\n"
                 f"**{OPEN} · من {args.sender} · إلى {args.to} · {now()}**\n\n"
                 f"- {args.body}\n")
        save(before, claims_text, messages_text.rstrip("\n") + "\n\n" + block)
    print(f"{key} أُرسلت من {args.sender} إلى {args.to}")


def _append_inside_block(tail, line):
    """يضيف السطر في نهاية هذه الرسالة، قبل عنوان الرسالة التالية إن وُجد."""
    found = MESSAGE.search(tail)
    cut = found.start() if found else len(tail)
    return tail[:cut].rstrip("\n") + line + "\n\n" + tail[cut:].lstrip("\n")


def cmd_reply(args):
    key = args.message.upper()
    with Lock():
        source = read()
        _, title, _ = find(source, key)
        before, claims_text, messages_text = sections(source)
        head = f"### {key} · {title}"
        index = messages_text.index(head) + len(head)
        line = f"\n\n- **رد {args.sender} ({now()}):** {args.body}"
        save(before, claims_text,
             messages_text[:index] + _append_inside_block(messages_text[index:], line))
    print(f"رد {args.sender} أُضيف إلى {key}")


def cmd_close(args):
    key = args.message.upper()
    with Lock():
        source = read()
        _, title, body = find(source, key)
        if not is_open(body):
            raise SystemExit(f"{key} مغلقة أصلًا")
        before, claims_text, messages_text = sections(source)
        index = messages_text.index(f"### {key} · {title}")
        was = status_of(body)
        new = f"**{CLOSED} · أغلقها {args.by} · {now()} · كانت: {was}**"
        save(before, claims_text,
             messages_text[:index] + messages_text[index:].replace(f"**{was}**", new, 1))
    print(f"{key} أُغلقت بواسطة {args.by}")


def cmd_claim(args):
    wanted = sorted({normalize(path) for path in args.files.split(",") if normalize(path)})
    if not wanted:
        raise SystemExit("لا ملفات في --files")
    with Lock():
        source = read()
        rows = claims(source)
        taken = {identity(path): (path, who)
                 for who, files, _, _ in rows if who != args.by for path in files}
        clash = [(path, taken[identity(path)]) for path in wanted if identity(path) in taken]
        if clash:
            for path, (held, who) in clash:
                extra = "" if held == path else f" (مسجَّل باسم {held})"
                print(f"تضارب: {path} ممسوك من {who}{extra}")
            raise SystemExit(1)
        kept = [row for row in rows if row[0] != args.by]
        before, _, messages_text = sections(source)
        save(before, render_claims(kept + [(args.by, wanted, args.task, now())]), messages_text)
    print(f"{args.by} مسك {len(wanted)} ملف: {', '.join(wanted)}")


def cmd_release(args):
    with Lock():
        source = read()
        rows = claims(source)
        if not any(row[0] == args.by for row in rows):
            raise SystemExit(f"{args.by} لا يمسك ملفات")
        before, _, messages_text = sections(source)
        save(before, render_claims([row for row in rows if row[0] != args.by]), messages_text)
    print(f"{args.by} سلّم ملفاته")


def build_parser():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subs = parser.add_subparsers(dest="command")

    inbox = subs.add_parser("inbox", help="الرسائل المفتوحة إلى عميل")
    inbox.add_argument("agent", choices=AGENTS)
    inbox.set_defaults(func=cmd_inbox)

    show = subs.add_parser("show", help="نص رسالة واحدة")
    show.add_argument("message", help="مثل MSG-003")
    show.set_defaults(func=cmd_show)

    send = subs.add_parser("send", help="رسالة جديدة")
    send.add_argument("sender", choices=AGENTS)
    send.add_argument("to", choices=AGENTS)
    send.add_argument("subject")
    send.add_argument("--body", required=True)
    send.set_defaults(func=cmd_send)

    reply = subs.add_parser("reply", help="رد على رسالة")
    reply.add_argument("message")
    reply.add_argument("sender", choices=AGENTS)
    reply.add_argument("--body", required=True)
    reply.set_defaults(func=cmd_reply)

    close = subs.add_parser("close", help="إغلاق رسالة")
    close.add_argument("message")
    close.add_argument("by", choices=AGENTS)
    close.set_defaults(func=cmd_close)

    claim = subs.add_parser("claim", help="مسك ملفات قبل الكتابة فيها")
    claim.add_argument("by", choices=AGENTS)
    claim.add_argument("--files", required=True, help="مسارات مفصولة بفاصلة")
    claim.add_argument("--task", required=True)
    claim.set_defaults(func=cmd_claim)

    release = subs.add_parser("release", help="تسليم ما مسكته")
    release.add_argument("by", choices=AGENTS)
    release.set_defaults(func=cmd_release)

    parser.set_defaults(func=cmd_list)
    return parser


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
