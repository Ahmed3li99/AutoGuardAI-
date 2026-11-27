# خادم OBD للقراءة فقط

**الحالة: بانتظار المراجعة · 27 نوفمبر 2026 · الكاتب: Claude**

أداة تطوير لـ Claude Code. ليست جزءًا من التطبيق ولا تدخل في النسخة المجمّعة. سُجّلت وفق القاعدة 9 في `AGENTS.md`.

## المصدر

| الملف | الدور |
|---|---|
| `tools/obd_mcp/service.py` | منطق الجلسة. يغلّف `OBDDataSource` من `core/data_sources/obd_optional.py` بنفس نطاق القراءة |
| `tools/obd_mcp/server.py` | خادم stdio بمكتبة `mcp==2.3.0` وواجهة `MCPServer` |
| `.mcp.json` | تسجيل الخادم باسم `autoguard-obd` |
| `requirements-mcp.txt` | الاعتمادية الإضافية للتطوير فقط |
| `.agents/skills/autoguard-live-obd/SKILL.md` | خطوات التجربة الميدانية |
| `tests/test_obd_mcp.py` | الاختبارات |

## الصلاحيات

- مع السيارة: قراءة فقط. أوامر Mode 01 في `READ_ONLY_PIDS`، وSTATUS، وMode 03 و07 للأكواد، وMode 09 لـ VIN. لا مسار لمسح الأكواد أو أوامر خام.
- مع الجهاز: كتابة ملفي CSV وJSON في `user_data_dir()/live_recordings` فقط.
- مع الشبكة: لا شيء.

## ما يصل إلى المحادثة

- VIN: هل موجود، وطوله، وأول ثلاثة أحرف (كود المصنّع). الكامل في ملف JSON المحلي فقط.
- `obd_snapshot`: قيم قراءة واحدة بوحداتها، لمقارنتها بالتابلوه. هذا قرار واعٍ يحتاج موافقة صاحب المشروع، لأنه يرسل قيمًا حية إلى المحادثة.
- `obd_record`: مسار الملف وعدد الصفوف والمدة ونسبة تغطية كل إشارة ونتيجة فحص الأكواد. الصفوف لا تُنقل.

## التشغيل على ويندوز

```
.venv\Scripts\python.exe -m pip install -r requirements-mcp.txt
```

افتح Claude Code من جذر المشروع، ووافق على خادم `autoguard-obd` عند السؤال. يتشغل من `.venv/Scripts/python.exe` بمسار نسبي، لذلك يلزم أن يبدأ Claude Code من الجذر.

## الاختبار

```
QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_obd_mcp.py tests/test_obd_optional.py
```

النتيجة في بيئة Claude (Python 3.13، 27 نوفمبر): 10 ناجحة، و`ruff check` نظيف على الملفات الجديدة. وتشغيل كامل عبر عميل stdio بالمحاكي: الأدوات الست ردّت، و`obd_record` كتب ملفًا فتحه `RecordedFileSource`.

## لم يُتحقق

- التشغيل على ويندوز وPython 3.11 في `.venv`.
- وصلة حقيقية أو سيارة. الاختبارات تثبت مسار البرنامج بالمحاكي والبدائل فقط (القاعدة 8).
- المجموعة الكاملة من الاختبارات على الجهاز.
