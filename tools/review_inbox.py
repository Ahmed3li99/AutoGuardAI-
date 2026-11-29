"""Show active review handoffs, or the evidence for one review, from tasks/reviews.md."""
import argparse
import re
import sys
from pathlib import Path

REGISTER = Path(__file__).resolve().parents[1] / "tasks" / "reviews.md"
HEADING = re.compile(r"^### (REV-\d+) · (.+)$", re.MULTILINE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", nargs="?", help="e.g. REV-028")
    selected = parser.parse_args().review
    source = REGISTER.read_text(encoding="utf-8")
    headings = list(HEADING.finditer(source))
    if not headings:
        parser.error("No review headings found in the register")
    sys.stdout.reconfigure(encoding="utf-8")
    for index, heading in enumerate(headings):
        key, title = heading.groups()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(source)
        body = source[heading.end():end].strip()
        if selected:
            if key == selected.upper():
                print(heading.group(), body, sep="\n\n")
                return
            continue
        status = re.match(r"\*\*([^\n]+?)\*\*", body)
        label = status[1] if status else "حالة تحتاج مراجعة"
        if not label.startswith("مغلقة"):
            print(f"{key} | {label} | {title}")
    if selected:
        parser.error(f"Unknown review: {selected}")


if __name__ == "__main__":
    main()
