# قرار 0002: نقل الإضافات البحثية خارج المنتج الأساسي

27 نوفمبر 2026 · المهمة T4 في [قائمة المهام](../../tasks/todo.md) · الحالة: **منفّذ، بانتظار المراجعة المستقلة**

## السبب

[الجرد](../REBUILD_INVENTORY_AR.md) قرر إخراج التحليل الشبكي والتنبؤ ودمج الصوت والحركة والتدريب الاتحادي ومعمل السيناريوهات من المنتج الأساسي. السبب نطاق المنتج: صاحب العربية يحتاج القراءة والأدلة والأكواد والخطوة التالية. هذه الأدوات:

- نتائجها منفصلة عن الحكم ([ADVANCED_ANALYSIS](../ADVANCED_ANALYSIS.md)).
- لم يجتز أي منها [بروتوكول القبول](../foundation/04-ACCEPTANCE-AR.md).
- معمل السيناريوهات يحقن أعطالًا صناعية، ومكانه أدوات التقييم (الخطة §4 والجرد).

## حصر المستهلكين قبل النقل (R16)

| المكوّن | المستهلكون في المنتج | القرار |
|---|---|---|
| `ai/advanced_service`، `graph_network`، `probabilistic`، `multimodal`، `federation`، `federated_transport`، `telemetry_learning` | `app/pages/advanced_dialog.py` فقط | نُقلت إلى `research/` بلا تغيير منطقي، وتحدّثت استيراداتها البينية |
| `ai/scenarios.py` (معمل السيناريوهات وwhat-if) | `app/pages/lab_dialog.py` و`run.py --selftest` | نُقل إلى `research/`. حُذف جزء المعمل وwhat-if من الاختبار الذاتي، وبقي تكييف «اتعلّم عربيتك» |
| `app/pages/advanced_dialog.py` و`lab_dialog.py` | زرّا «التحليل المتقدم» و«معمل السيناريوهات» في شاشة النتائج و`app/main_window.py` | نُقلا إلى `research/ui/`. حُذف الزرّان والدالتان `open_lab` و`open_advanced` |
| أوزان `models/advanced/` | التجميع (`packaging/autoguard.spec`) | لم تعد تُجمّع. الملفات باقية ومتتبعة في Git |
| `tools/advanced_walkthrough.py`، `verify_advanced_bundle.py`، `federated_exchange.py` | لا شيء في التطبيق | نُقلت إلى `research/tools/` وصُحّح مسار الجذر |
| `experiments/train_advanced.py`، `evaluate_advanced_generalization.py` | لا شيء في التطبيق | تحدّثت الاستيرادات إلى `research.*` |
| الاختبارات | `tests/test_advanced.py`، `test_advanced_stress.py`، `test_federated_transport.py`، `test_scenarios.py`، واختبارا المعمل في `test_advanced_regressions.py` | نُقلت إلى `tests/research/`. بقية `test_advanced_regressions.py` اختبارات منتج وبقيت مكانها |

## ما بقي في المنتج عمدًا

- **`core/analytics/injection.py`:** يستخدمه العرض التجريبي في الرئيسية (`core/data_sources/synthetic_demo.py`) واختبارات المنتج.
- **`ai/active_diagnosis.py` (`ActiveScheduler`):** يستورده `OBDDataSource` عند الإنشاء. فك هذا الارتباط هو المهمة T9. بعد حذف نافذة التحليل المتقدم لم يعد في الواجهة ما يفعّل القراءة الانتقائية، فالمسار `active=True` صار بلا مستدعٍ في التطبيق حتى تُنفّذ T9.
  - **تصحيح (T9، 27 نوفمبر):** الجملة السابقة غير دقيقة. نافذة القراءة المباشرة `app/pages/live_dialog.py` كانت ما زالت فيها خانة «الفحص النشط» تفعّل المسار. في T9 حُذفت الخانة ومعامل `active` من `OBDDataSource`، ونُقل الملف إلى `research/active_diagnosis.py` بتاريخه في Git. التسجيلات القديمة التي تحمل علامة `ACTIVE_SAMPLING` تبقى مستثناة من فحص انقطاع القراءة في `ai/pipeline.py`.
- **«اتعلّم عربيتك» (`ai/personal.py`):** يخص Expected vs Actual وليس من قائمة الجرد.

## التحقق

- `QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` ← 214 ناجحة (27 نوفمبر)، منها 35 في `tests/research`.
- `run.py --selftest` ← `ok: true`، بلا مفاتيح المعمل وwhat-if.
- صورة شاشة النتائج (عربي، عرض تجريبي) لا تُظهر إلا «تفاصيل فنية للمتخصصين».
- `tests/test_ui_smoke.py::test_results_page_with_a_trip_builds_without_research_buttons` يثبت غياب الزرّين والدالتين.
- لم يُتحقق: بناء النسخة المجمّعة (T18).
