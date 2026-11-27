# قرار 0001: إخراج Isolation Forest وMOMENT من المنتج

27 نوفمبر 2026 · المهمة T3 في [قائمة المهام](../../tasks/todo.md) · الحالة: **منفّذ، بانتظار المراجعة المستقلة**

## السبب

- لم يجتز أي من الموديلين بوابة 90% في [بروتوكول القبول](../foundation/04-ACCEPTANCE-AR.md).
- Isolation Forest أضعف من القواعد في مقارنة الأعطال المحقونة (EVALUATION §A).
- MOMENT في الاستخدام المباشر لم يتفوق على المتوسط، والنسخة المعدّلة قللت الاكتشاف (MODEL_CARD).
- قرار الجرد ([REBUILD_INVENTORY_AR](../REBUILD_INVENTORY_AR.md)) نصّ على إخراجهما من التحميل والتجميع.
- منذ T1 لم يعد لهما أثر على الحكم ([سجل الاعتماد](../../models/approvals.json)). بقاؤهما يكلّف زمن تحليل وحجم تجميع واعتماديات ثقيلة: PyTorch وtransformers وmomentfm.

## حصر المستهلكين قبل الإزالة (R16)

| المستهلك | الموضع | القرار |
|---|---|---|
| التحميل | `ai/model_registry.py` (`iforest()` و`moment()` ومعاملات `iforest_dir` و`moment_dir` و`enable_moment` و`moment_device`) | حُذفت. يبقى Expected vs Actual وحده |
| التحليل | حلقة الموديلات في `ai/pipeline.py` | تمر على Expected vs Actual فقط |
| الإعدادات | خانة MOMENT وجهاز التشغيل في `app/pages/settings_page.py`، وقراءتهما في `app/state.py` | حُذفتا. المفاتيح القديمة في قاعدة المستخدم تبقى ولا تُقرأ |
| الاختبار الذاتي | `app/main.py` | يستخدم المسجّل بلا معاملات MOMENT |
| معمل السيناريوهات | `ai/scenarios.py` و`app/pages/lab_dialog.py` | أُزيل الموديلان من قائمة الكواشف |
| النصوص | `app/i18n.py` (`how_if` و`how_moment` ونص الموديلات التجريبية) | حُذف الشرح، وتحدّث نص الموديلات |
| التجميع | `packaging/autoguard.spec` (مجلدا الأوزان، وhiddenimports لـ momentfm وtransformers وsklearn `_iforest`) | حُذفت |
| الاعتماديات | `requirements.txt` (transformers وhuggingface_hub وsafetensors) و`setup.ps1` (torch وmomentfm وتنزيل الأوزان) | نُقلت إلى `requirements-research.txt` و`setup-research.ps1` |
| الكود البحثي | `ai/isolation_forest_baseline.py` و`ai/moment_inference.py` | نُقلا إلى حزمة `research/` بلا تغيير في المحتوى |
| التجارب والأدوات | `experiments/evaluate_anomalies.py` و`calibrate_thresholds.py` و`tools/download_moment.py` | تحدّثت الاستيرادات إلى `research.*` |
| الاختبارات | اختبارات الموديلين في `tests/test_ai.py`، واستدعاءات `ModelRegistry(enable_moment=False)` في 9 ملفات اختبار | نُقلت إلى `tests/research/`، وتحدّثت الاستدعاءات |
| الجلسات المحفوظة | تشغيلات قديمة فيها تنبيهات `model:isolation_forest` و`model:moment` | تُقرأ كما هي. `ai/approvals.MODEL_DETECTORS` يحتفظ بالاسمين لتبقى تنبيهاتهما خارج الحكم. أسماء العرض في `ai/explain.py` باقية للتفاصيل الفنية |
| سجل الاعتماد | `models/approvals.json` | حالة الموديلين `disabled` مع السبب والتاريخ |

## ما لم يُحذف (قابلية الاستعادة)

- **ملفات الأوزان باقية على القرص كما هي ولم تُلمس.**
  - `models/iforest/` متتبّع في Git.
  - `models/moment-1-small/` يُعاد تنزيله ببصمة ثابتة عبر `tools/download_moment.py`.
  - **`models/moment-1-small-carobd/` غير موجود في Git ولا نسخة له إلا على هذا الجهاز.**
  - قرار أرشفة هذه الملفات أو حذفها لصاحب المشروع.
- الكود البحثي باقٍ في `research/`، والتجارب والنتائج المنشورة في `docs/EVALUATION.md` و`docs/MODEL_CARD.md` كما هي.

## التحقق

- `QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` ← 214 ناجحة (27 نوفمبر)، منها اختبار يثبت أن استيراد التطبيق لا يحمّل torch ولا research.
- `AUTOGUARD_HOME=<مؤقت> QT_QPA_PLATFORM=offscreen .venv/Scripts/python.exe run.py --selftest <مجلد مؤقت>` ← `ok: true`، والفحوص rules وconsistency وexpected_vs_actual، والتنبيهات المحفوظة = المعاد فتحها، وتقريرا PDF عربي وإنجليزي، وCSV.
- لم يُتحقق: بناء النسخة المجمّعة الجديدة وتشغيلها (T18).
