# قرار 0004: حذف الموديلات القديمة وكودها

27 نوفمبر 2026 · الحالة: **منفّذ، بانتظار المراجعة المستقلة**

## القرار ومصدره

- **سؤال Claude Code لصاحب المشروع:** «أي الموديلات القديمة أحذف؟». عُرض معه جدول بكل موديل وحجمه وإمكانية استرجاعه، ونُبّه فيه إلى أن نسخة MOMENT المعدّلة ليس لها نسخة أخرى.
- **إجابة صاحب المشروع:** «All except current one».
- **ما يبقى:** موديل «المتوقع مقابل الفعلي» الحالي، أي `models/normal_behavior` و`models/normal_behavior_drivetrain`. حالته في سجل الاعتماد بحثية، ويخدم التفاصيل الفنية وميزة «اتعلّم عربيتك».
- **سبب الحذف:** هذه الموديلات خرجت من المنتج في [القرار 0001](0001-remove-iforest-moment-AR.md) و[القرار 0002](0002-move-research-extras-AR.md). لم يجتز أي منها [بروتوكول القبول](../foundation/04-ACCEPTANCE-AR.md). والموديلات ستُستبدل بمرشحين جدد يُقيَّمون بالبروتوكول المجمّد.

## ما حُذف

| المحذوف | الحجم | الاسترجاع |
|---|---|---|
| `models/iforest/` | 11 ميجا | من تاريخ Git |
| `models/moment-1-small/` | 145 ميجا | الوصف في تاريخ Git، والأوزان من مصدرها العلني بالبصمة المسجلة في `PROVENANCE.json` |
| `models/moment-1-small-carobd/` | 145 ميجا | **لا يمكن استرجاعه.** لم يكن في Git ولا له نسخة أخرى. نتائجه موثقة في `docs/MODEL_CARD.md` و`data/processed/moment_adaptation.json` |
| `models/advanced/` (graph وforecast) | 1 ميجا | من تاريخ Git |
| `models/normal_behavior_drivetrain_toyota_only/` | 2 ميجا | من تاريخ Git |
| كود البحث: `research/isolation_forest_baseline.py` و`moment_inference.py` و`graph_network.py` و`probabilistic.py` و`advanced_service.py` و`federation.py` و`federated_transport.py` و`telemetry_learning.py` و`research/ui/advanced_dialog.py` و`research/tools/*` | — | من تاريخ Git |
| التجارب الخاصة بها: `experiments/adapt_moment.py` و`moment_sanity_check.py` و`calibrate_thresholds.py` و`train_advanced.py` و`evaluate_advanced_generalization.py` | — | من تاريخ Git |
| تثبيت أدوات البحث: `tools/download_moment.py` و`requirements-research.txt` و`setup-research.ps1` و`tests/test_setup_scripts.py` | — | من تاريخ Git |
| اختباراتها: `tests/research/test_research_detectors.py` و`test_advanced_stress.py` و`test_federated_transport.py`، وأجزاء graph وforecast والتدريب الاتحادي ونافذة التحليل المتقدم من `test_advanced.py` | — | من تاريخ Git |

## ما بقي وعُدّل

- **`experiments/evaluate_anomalies.py`:** يقيّم القواعد والاتساق والموديل الحالي على رحلات Toyota، فبقي. حُذف منه Isolation Forest وMOMENT وقياس الذاكرة على GPU. تشغيله من جديد يكتب `evaluation_results.json` بلا الموديلين، والنتائج التاريخية موثقة في `docs/EVALUATION.md`.
- **`experiments/train_multicar_drivetrain.py`:** حُذف منه نسخ الموديل القديم إلى `normal_behavior_drivetrain_toyota_only` عند كل تدريب.
- **أدوات بحثية ليست موديلات بقيت في `research/`:** دمج الصوت والحركة `multimodal.py`، ومعمل السيناريوهات `scenarios.py` و`ui/lab_dialog.py`. و`ai/active_diagnosis.py` باقٍ أيضًا، وفك ارتباطه بمصدر OBD هو المهمة T9.
- **سجل الاعتماد `models/approvals.json`:** يبقى فيه Isolation Forest وMOMENT بحالة `disabled` كسجل تاريخي. وتبقى أسماؤهما في `ai/approvals.MODEL_DETECTORS` لتظل تنبيهاتهما في الجلسات القديمة خارج الحكم.
- **الحزم المثبتة في `.venv`** (torch وtransformers وmomentfm) لم تُلمس. لم يعد شيء في المشروع يحتاجها، وإزالتها قرار مستقل لصاحب المشروع.

## التحقق

مذكور في [قائمة المهام](../../tasks/todo.md) تحت هذا القرار.
