# توثيق مراجعة مجموعة اختبار الاستعجال المحجوزة (`urgency_holdout_v1`) — محجوب عن المطور

> **تنبيه عزل (`02-RULES-AR` / `MSG-028`):** يخص هذا الملف المراجع المستقل (`codex`) وصاحب المشروع فقط قبل وأثناء قفل/تقييم المجموعة المحجوزة، ويحظر إطلاع المطور (`claude`) عليه أو كشف نصوص الشكاوى وأحكامها الفردية.

## 1. البصمة والمصادر والتغطية
- **الملف المدقَّق (دون تعديل):** `data/eval/urgency_holdout_v1.json` (`31,448` بايت، `SHA-256: 9a106148ab22fcfeb352690c9c750b8cf8d69b5bc4010731c48d189e21366adc`).
- **التوزيع:** `45` حالة (`stop_now: 15`, `soon: 18`, `routine: 12`) عبر `12` نظامًا.
- **الروابط المستخدمة (`2` رابطان رسميان فقط — كلاهما `HTTP 200 OK` ومفحوصان نصيًا محليًا):**
  1. `https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB` (دليل المالك الرسمي لـ Kia Sportage 2021 QLS / الكويت D08، `774` صفحة).
  2. `https://www.gov.uk/guidance/the-highway-code/annex-6-vehicle-maintenance-safety-and-security` (الملحق 6 من قواعد المرور البريطانية `Open Government Licence v3.0`).
- **تحقق الاقتباس الآلي:** نجح التحقق من `45/45` موضعًا محددًا داخل الصفحات/الأقسام المذكورة.

## 2. جدول الصفحات/الأقسام والنطاق لكل معرّف (`45/45` — دون تضمين نصوص الشكاوى)

| المعرّف | النظام | الحكم (`urgency`) | الموضع بالمرجع | نطاق المركبة والتجهيز | حالة الإسناد وملاحظات المراجعة |
|---|---|---|---|---|---|
| `uh_001` | `brakes` | `stop_now` | Kia 4-94 (PDF p.188) | عموم السيارات الهيدروليك (سبورتاج QLS) | **مؤيد مباشر**: Parking Brake & Brake Fluid Warning Light: عند بقاء اللمبة مع تحرير فرامل اليد = نقص السائل؛ التوقف الآمن وفحص التسريب أو السحب. |
| `uh_002` | `brakes` | `stop_now` | Kia 4-95..4-96 (PDF pp.189-190) | تجهيز ABS + EBD | **مؤيد مباشر**: EBD Warning: تزامن ABS+Brake = خلل نظام الفرامل وتوقف محتمل لعداد السرعة + تجنب السرعة والفرملة المفاجئة. |
| `uh_003` | `brakes` | `stop_now` | Kia 4-94 (PDF p.188) | عموم السيارات ثنائية القطر | **مؤيد مباشر**: Dual-diagonal braking system: مشوار أطول وجهد أكبر ومسافة توقف أطول عند فشل إحدى الدائرتين + السحب إن لم تعمل جيدًا. |
| `uh_004` | `brakes` | `stop_now` | Kia 6-90 (PDF p.427) | تجهيز DBC (if equipped) | **مؤيد مباشر (مشروط بـ DBC)**: WARNING: DBC red indicator light = سخونة زائدة أو عطل؛ يُتوقف للتبريد والفحص بأقرب وقت. |
| `uh_005` | `engine` | `stop_now` | Kia 4-98 (PDF p.192) | عموم المحركات | **مؤيد مباشر**: Engine Oil Pressure CAUTION: استمرار إضاءتها أثناء التشغيل = تلف جسيم للمحرك، التوقف فورًا بمكان آمن وفحص الزيت. |
| `uh_006` | `cooling` | `stop_now` | Kia 7-8 (PDF p.560) | تجهيز بمروحة تبريد كهربائية | **مؤيد مباشر**: IF THE ENGINE OVERHEATS (خطوة 3): وجود بخار = إيقاف المحرك فورًا؛ وعدم دوران المروحة = turn the engine off. |
| `uh_007` | `cooling` | `stop_now` | Kia 7-8 (PDF p.560) | عموم المحركات المبردة بسائل | **مؤيد مباشر**: IF THE ENGINE OVERHEATS (خطوة 5 + CAUTION): تسريب سائل تبريد = stop the engine immediately واتصل بالورشة. |
| `uh_008` | `steering` | `stop_now` | Kia 4-98 & 7-8 (PDF pp.192, 560) | محرك بسير مجموعات مشترك للدينامو/طلمبة المياه | **مؤيد مباشر (مشروط بتصميم السير)**: 4-98 فحص سير الدينامو عند لمبة الشحن، و7-8 إيقاف المحرك فورًا عند تلف سير طلمبة المياه/السخونة. |
| `uh_009` | `electrical_charging` | `stop_now` | Kia 4-92 (PDF p.186) | تجهيز 48V MHEV فقط (if equipped؛ نادر بالكويت البنزين) | **مؤيد مباشر (مشروط بـ 48V)**: Check 48V system LCD: Refrain from driving when the warning message is displayed. |
| `uh_010` | `electrical_charging` | `stop_now` | Highway Code Annex 6 (Other problems + Fire) | عموم السيارات | **مؤيد مباشر**: Annex 6: unusual smells such as electrical fault; investigate immediately. Do not risk a fire + إخلاء عند الحريق/الدخان. |
| `uh_011` | `fuel` | `stop_now` | Highway Code Annex 6 (Other problems + Petrol/Fuel leaks) | عموم سيارات الاحتراق | **مؤيد مباشر**: Annex 6: smells of petrol... investigate immediately. Do not risk a fire + Double-check for fuel leaks. |
| `uh_012` | `tires` | `stop_now` | Highway Code Annex 6 (Tyres: flat tyre) | عموم السيارات (لا run-flat) | **مؤيد مباشر (مع ملاحظة run-flat)**: Annex 6: If you have a flat tyre, stop as soon as it is safe to do so. |
| `uh_013` | `exhaust` | `stop_now` | Kia 6-5 (PDF p.342) | سيارات هاتشباك/SUV بباب خلفي + احتراق | **مؤيد مباشر (مشروط بالباب الخلفي/الاحتراق)**: WARNING ENGINE EXHAUST: افتح النوافذ فورًا؛ غاز CO قاتل عديم اللون والرائحة؛ خطورة دخول العادم. |
| `uh_014` | `transmission` | `stop_now` | Kia 6-45 (PDF p.382) | ناقل DCT جاف فقط (if equipped)؛ لا ينطبق على مانيوال أو AT تقليدي بلا تحذير حرارة كلاتش | **مؤيد مباشر (مشروط بـ DCT)**: Transmission overheated: clutch disabled until cooled; pull over to safe location and shift to P until cooled. |
| `uh_015` | `tires` | `stop_now` | Highway Code Annex 6 (Tyres: tyre bursts) | عموم السيارات | **مؤيد مباشر**: Annex 6: If a tyre bursts while you are driving, try to keep control... Grip the steering wheel firmly and allow the vehicle to roll to a stop. |
| `uh_016` | `brakes` | `soon` | Kia 6-64 (PDF p.401) [الـJSON يحمل Annex 6] | عموم فرامل القرص بمؤشر تآكل (if equipped) | **محسوم بإسناد مباشر مُعزّز**: إثبات نصي مباشر في Kia 6-64 (ص.401): high-pitched warning sound عند تآكل التيل + CAUTION: Do not continue to drive with worn brake pads (تُحدّث الإحالة من Annex 6 إلى Kia 6-64). |
| `uh_017` | `brakes` | `soon` | Kia 4-95 (PDF p.189) | تجهيز ABS | **مؤيد مباشر**: ABS Warning Light: الفرامل العادية تعمل دون ABS؛ افحص السيارة لدى ورشة متخصصة. |
| `uh_018` | `steering` | `soon` | Kia 4-96 (PDF p.190) | تجهيز EPS (if equipped) | **مؤيد مباشر (مشروط بـ EPS)**: EPS Warning Light: عطل التوجيه الكهربائي؛ افحص لدى ورشة as soon as possible. |
| `uh_019` | `steering` | `soon` | Highway Code Annex 6 (Other problems: pulls to one side when braking) | عموم السيارات | **غير محسوم (توصية بعزل قبل التجميد)**: Annex 6 يربط السحب بحالة الفرملة تحديدًا (pulls to one side when braking)، بينما السحب الخفيف أثناء السير المستقيم بدون فرملة إسناده غير مباشر بالمرجعين. |
| `uh_020` | `engine` | `soon` | Kia 4-97 (PDF p.191) | عموم سيارات الاحتراق OBD | **مؤيد مباشر**: MIL steady: عطل نظام الانبعاثات يضر باقتصاد الوقود والقيادة والحفاز؛ افحص لدى ورشة. |
| `uh_021` | `engine` | `soon` | Kia 8-126 (PDF p.718) [الـJSON يحمل Annex 6] | سيارات مزودة بحفاز (if equipped) | **محسوم بإسناد مباشر مُعزّز**: إثبات نصي مباشر في Kia 8-126 (ص.718): Do not operate the vehicle when there are signs of engine malfunction, such as misfire or a noticeable loss of performance (تُحدّث الإحالة من Annex 6 إلى Kia 8-126). |
| `uh_022` | `exhaust` | `soon` | Kia 4-104 (PDF p.198) | محرك بنزين بمرشح GPF (if equipped) | **مؤيد مباشر (مشروط بـ GPF)**: GPF Warning Light: استمرار الوميض بعد التنظيف عالي السرعة يستلزم فحص الورشة لتجنب تلف الفلتر. |
| `uh_023` | `exhaust` | `soon` | Kia 6-5 (PDF p.342) | عموم سيارات الاحتراق | **مؤيد مباشر**: Kia 6-5: If you hear a change in the sound of the exhaust... have the system checked by a professional workshop. |
| `uh_024` | `cooling` | `soon` | Highway Code Annex 6 (Fluid levels weekly) | عموم السيارات | **مؤيد**: Annex 6: Check the fluid levels in your vehicle at least weekly (نقص بطيء متكرر دون غليان يستدعي فحص التسريب). |
| `uh_025` | `electrical_charging` | `soon` | Kia 4-106 (PDF p.200) | عموم السيارات | **مؤيد مباشر**: Turn Signal Indicator: blinks more rapidly = malfunction with the turn signal system -> inspect soon. |
| `uh_026` | `electrical_charging` | `soon` | Kia 4-93 (PDF p.187) | تجهيز SRS Airbags | **مؤيد مباشر**: Air bag Warning Light: تضيء ~6ث عند ON وتنطفئ؛ استمرارها = عطل SRS وفحص الورشة. |
| `uh_027` | `ignition_starting` | `soon` | Highway Code Annex 6 (Before winter: battery) — بلا نص تدوير بطيء | عموم السيارات | **غير محسوم (توصية بعزل قبل التجميد)**: Annex 6 وKia 8-57 (ص.649) يغطيان صيانة البطارية عمومًا دون نص صريح يربط ثقل التدوير الصباحي بحكم محدد. |
| `uh_028` | `ignition_starting` | `soon` | Kia 4-106 (PDF p.200) | تجهيز Smart Key (if equipped) | **مؤيد مباشر (مشروط بالبصمة)**: Immobilizer (With Smart Key): بطارية الريموت ضعيفة أو عطل تعرّف -> التشغيل بلمس الزر بالريموت ثم فحص الورشة. |
| `uh_029` | `transmission` | `soon` | Kia 6-45 (p.382) vs 6-40 (p.377) و6-30 (p.367) و8-16 (p.608) | تعارض قيد نوع الفتيس (AT تقليدي vs DCT جاف) | **غير محسوم (توصية بعزل قبل التجميد)**: الشكوى تتحدث عن أوتوماتيك تقليدي بينما المرجع 6-45 يخص سخونة DCT؛ كما يثبت 6-40 (ص.377) أن الإحساس/الاهتزاز الخفيف عند الانطلاق/الغيار طبيعي في DCT (routine)، و6-30 (ص.367) يثبت خشونة الغيارات الأولى بعد فصل البطارية طبيعية، و8-16 (ص.608) ينص على ATF (No check, No service required). يلزم عزل الحالة لعدم حسْم قيد نوع الفتيس. |
| `uh_030` | `suspension` | `soon` | Highway Code Annex 6 (shock absorbers + uneven tyre wear) | عموم السيارات | **مؤيد مباشر**: Annex 6: continues to bounce after pushing down... shock absorbers worn + uneven tyre wear... corrected ASAP. |
| `uh_031` | `suspension` | `soon` | Kia 8-16/8-20 (pp.608, 612) — فحص دوري لا تشخيص صوت | دفع أمامي/كلي بعكوس CV | **غير محسوم (توصية بعزل قبل التجميد)**: 8-16/8-20 يذكران فقط جدولة فحص drive shaft and boots دوريًا، ولا يثبتان طقطقة اليوتيرن نصًا داخل الرابطين. |
| `uh_032` | `tires` | `soon` | Kia 4-100 & 7-12 (PDF pp.194, 564) | تجهيز Direct TPMS (if equipped) | **مؤيد مباشر (مشروط بـ TPMS)**: TPMS malfunction indicator: blinks ~1 minute (70s) then stays illuminated = system fault -> workshop ASAP. |
| `uh_033` | `fuel` | `soon` | Kia 4-99 (PDF p.193) | عموم محركات الاحتراق | **مؤيد مباشر**: Low Fuel Level Warning Light: Add fuel as soon as possible + CAUTION misfire/catalyst damage below E. |
| `uh_034` | `ac_heating` | `routine` | Kia 7-8 (PDF p.560) | سيارات بمكيف هواء | **مؤيد مباشر**: Kia 7-8: If the air conditioning had been in use, it is normal for cold water to be draining from it when you stop. |
| `uh_035` | `brakes` | `routine` | Kia 6-75..6-76 (PDF pp.412-413) | تجهيز AUTO HOLD + EPB (if equipped) | **مؤيد مباشر (مشروط بـ AUTO HOLD)**: 6-75..6-76: التوقف >10 دقائق يحوّل Auto Hold تلقائيًا إلى EPB مع إضاءة لمبة الفرامل وصوت تحذير؛ سلوك طبيعي يُفك بدوس الفرامل وزر EPB. |
| `uh_036` | `brakes` | `routine` | Kia 6-86 (PDF p.423) | تجهيز ESS + LVA (if equipped) | **مؤيد مباشر (مشروط بـ ESS/LVA)**: 6-86: ESS يشغّل الفلاشر تلقائيًا بعد فرملة >55 كم/س، وLVA يُشعر بنبضة بدال وصوت موتور طبيعي لزيادة المؤازرة. |
| `uh_037` | `cooling` | `routine` | Kia 4-91 & 4-101 (PDF pp.185, 195) | تجهيز Icy Road Warning (if equipped) | **مؤيد مباشر (مشروط بالميزة)**: 4-91 / 4-101: تحت ~4°م تومض 5 مرات وتنبه للسائق دون أن تكون عطلًا. |
| `uh_038` | `ignition_starting` | `routine` | Kia 4-105 (PDF p.199) & 6-21 (p.358) | تجهيز ISG Idle Stop & Go (MT/AT/DCT حسب 6-21) | **مؤيد مباشر (مشروط بـ ISG)**: 4-105 NOTICE: عند إعادة التشغيل التلقائي لـ ISG قد تومض لمبات ABS/ESC/EPS/الفرامل لثوانٍ لانخفاض الجهد اللحظي ولا يعني عطلًا؛ و6-21 يفصل شروط MT/AT/DCT. |
| `uh_039` | `steering` | `routine` | Kia 6-83 (PDF p.420) | تجهيز VSM / ESC (if equipped) | **مؤيد مباشر (مشروط بـ VSM/ESC)**: 6-83 VSM operation: على الطرق الزلقة يومض ESC وقد تتدخل عجلة القيادة بلطف للمحافظة على الثبات. |
| `uh_040` | `tires` | `routine` | Kia 7-11 (PDF p.563) | تجهيز TPMS + استبن بدون حساس (if equipped) | **مؤيد مباشر (مشروط بـ TPMS)**: 7-11: بقاء لمبة TPMS مضاءة بعد تركيب الاستبن متوقع لعدم وجود حساس ضغط على عجلة الاستبن. |
| `uh_041` | `suspension` | `routine` | Kia 6-85 (PDF p.422) | تجهيز HAC Hill-start Assist (if equipped؛ غير نشط في P/N) | **مؤيد مباشر (مشروط بـ HAC)**: 6-85: HAC يمسك الفرامل تلقائيًا 1~2 ثانية على المنحدر لمنع الرجوع للخلف حتى الضغط على الوقود. |
| `uh_042` | `electrical_charging` | `routine` | Kia 4-114 (PDF p.208) | تجهيز Reverse Parking Distance Warning (if equipped) | **مؤيد مباشر (مشروط بإنذار الركن)**: 4-114: المطر الغزير والطين والماء على الجزء الخلفي يسبب إنذارًا مؤقتًا يزول بتنظيفه. |
| `uh_043` | `transmission` | `routine` | Kia 4-110 (PDF p.204) & 6-62 (PDF p.399) | قيد فتيس: ناقل أوتوماتيك / DCT مزود بـ DRIVE MODE (لا مانيوال) | **مؤيد مباشر (مشروط بنوع الفتيس/النظام)**: 6-62 (ص.399): اختيار SPORT يثبت الغيار والـRPM وتُؤخّر النقلات للأعلى (Up-shifting is delayed) وهو سلوك طبيعي لا عطل قير. |
| `uh_044` | `exhaust` | `routine` | Highway Code Annex 6 (Exhaust emissions) — بلا نص تكثف صباحي | عموم سيارات الاحتراق | **غير محسوم (توصية بعزل قبل التجميد)**: لا يرد نص صريح لبخار التكثف الصباحي العابر في Kia PDF أو Annex 6 (وMOT Sec 8 يتعامل فقط مع البخار/الدخان الكثيف المعوِّق للرؤية كعطل). |
| `uh_045` | `ac_heating` | `routine` | Kia 4-90 (PDF p.184) | تجهيز Low Washer Fluid (if equipped) | **مؤيد مباشر (مشروط بتنبيه المساحات)**: 4-90: Low Washer Fluid reminder تعني فقط تعبئة خزان سائل غسيل الزجاج روتينيًا. |

## 3. التحقق من قيد نوع الفتيس والإسناد المباشر وتوصية العزل قبل التجميد
### أ) حالات الإسناد العام التي حُسمت بإسناد نصي مباشر (`2` حالة)
- **`uh_016` (`soon`):** حُسمت بنص صريح في `Kia 6-64 (p.401)` حول صوت مؤشر التآكل عالي النبرة والتحذير من عدم مواصلة القيادة على تيل متآكل (ويُلزم تحديث رابط الحالة في الملف لاحقًا من `Annex 6` إلى `Kia PDF` إن أُعيد البناء).
- **`uh_021` (`soon`):** حُسمت بنص صريح في `Kia 8-126 (p.718)` حول عدم تشغيل/مواصلة القيادة عند علامات اختلال المحرك كالتقطيع أو فقدان الأداء حمايةً للحفاز (تُحدّث الإحالة من `Annex 6` إلى `Kia PDF`).

### ب) التحقق من قيد نوع الفتيس (`uh_014`, `uh_029`, `uh_043`)
- **`uh_014` (`stop_now` — حسم داخل قيد `DCT`):** مؤيدة صراحةً بـ `Kia 6-45 (p.382)` (`Transmission Hot! Park with engine on`) وتنطبق على سيارات **القير ثنائي القابض `DCT` `(if equipped)`** فقط لا القير اليدوي أو الأوتوماتيك التقليدي غير المزود بالرسالة.
- **`uh_043` (`routine` — حسم داخل قيد `AT / DCT Drive Mode`):** معززة بنص `Kia 6-62 (p.399)` (`Up-shifting is delayed`, `maintains the gear and RPM`) مع `4-110 (p.204)`، وتنطبق على سيارات **الأوتوماتيك/DCT المزودة بـ `DRIVE MODE`** لا القير اليدوي.
- **`uh_029` (`soon` — غير محسوم لتعارض نوع الفتيس -> توصية بعزل قبل التجميد):** تصف أوتوماتيك تقليدي بينما استشهدت بـ `6-45` (`DCT Overheat`)؛ وفي المقابل يقرّر `6-40 (p.377)` أن الإحساس بالانطلاق والغيار في **DCT الجاف** قد يكون طبيعيًا (`routine`)، و`6-30 (p.367)` أن أولى النقلات بعد فصل البطارية طبيعية (`routine`)، و`8-16 (p.608)` أن زيت الأوتوماتيك `No check, No service required`. يجب عزل `uh_029` قبل التجميد.

### ج) توصية صريحة بعزل غير المحسوم قبل التجميد (`5` حالات من أصل `45`)
- تبقى **`40` حالة محسومة بالكامل** بالإسناد المباشر وضمن نطاق التجهيز/الفتيس الموثق (`15 stop_now`, `14 soon`, `11 routine`).
- **يُوصى بعزل الحالات الـ`5` التالية قبل تجميد `urgency_holdout_v1.json` في `FROZEN.json`:**
  1. `uh_029` (تعارض نوع الفتيس `AT vs DCT` المبيّن أعلاه).
  2. `uh_019` (`Annex 6` يقيد السحب بحالة الفرملة `when braking` بينما السياقة المستقيمة غير مذكورة نصًا؛ إسناد غير مباشر).
  3. `uh_027` (لا يوجد نص صريح يربط ثقل تدوير الصباح البارد بالبطارية في `Annex 6` أو `Kia PDF 8-57`).
  4. `uh_031` (`Kia 8-16/8-20` يغطي فحص الكاوتشات دوريًا دون تشخيص صوت الطقطقة في اليوتيرن).
  5. `uh_044` (لا يرد توثيق لبخار التكثف الصباحي العابر في `Kia PDF` أو `Annex 6`).
