@AGENTS.md

استخدم قواعد المشروع المشتركة في AGENTS.md والخطة المشار إليها فيه. عند الاستلام اذكر المهمة والملفات التي تملك تعديلها ومعيار قبولها. اترك نتيجة المراجعة لصاحبها الفعلي.

استخدم صندوق التدقيق المختصر كما في AGENTS.md. عند استلام رقم محدد افتح البند مباشرة.

## قناة التنسيق

[tasks/channel.md](tasks/channel.md) هي قناة الاتصال مع كودكس وجيمناي. شغّل `py -3 tools/channel.py` في بداية كل مهمة وقبل الكتابة في أي ملف. امسك ملفاتك بـ`py -3 tools/channel.py claim claude --files "…" --task "…"` وسلّمها بـ`py -3 tools/channel.py release claude` عند انتهائك. محتاج داتا: `py -3 tools/channel.py send claude gemini "…" --body "…"`. خلصت شغلًا يحتاج مراجعة: نفس الأمر إلى `codex`. ومن يطلب يغلق رسالته بعد وصول ما طلبه. المسك لا يمنع كتابة غيرك تقنيًا، وغياب ملف من الجدول لا يعني أن أحدًا لا يكتب فيه، فافحص وقت آخر تعديل أيضًا.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. When the answer is under a Markdown heading, `graphify section "<heading>"` prints that section's text, so the .md need not be opened. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.

## Context Preservation Protocol

- Maintain a persistent PROJECT_STATE.md file.
- Update it after every significant change.
- Record current objectives, architecture, completed tasks, modified files, verified test results, unresolved bugs, rejected approaches, and exact next steps.
- Before compaction, preserve all critical decisions and unfinished work.
- After compaction or session restart, read PROJECT_STATE.md before making changes.
- Never repeat failed approaches without new evidence.
- Delegate verbose research and log analysis to subagents where available.
- Never mark untested work as completed.
- Preserve existing functionality and user constraints.
