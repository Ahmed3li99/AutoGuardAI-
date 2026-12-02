# ملف تدقيق الدفعة الأولى: سيناريوهات `stop_now` (17 من أصل 60) ومراجعة نتائج Codex في `REV-053..059`

**مرجع التكليف:** `MSG-023` (تاريخ التدقيق: 2026-12-02)  
**الأصل المدقق (بقي مجمدًا بلا أي تعديل):** `data/eval/diagnosis_scenarios_v1.json`  
**بصمة النسخة (`SHA-256`):** `b03fc2358051964ab65e7f3136b2ae247e4bfc886363d48f07f12add572924a7` (إجمالي `60` سيناريو؛ دفعة `stop_now` = `17` سيناريو)

> **إقرار تعارض الأدوار والاستقلال (`AGENTS.md` / `R17` / `REV-054`):**  
> أعدّ جيمناي سابقًا ملف `data/eval/diagnosis_scenarios_v1.json` (`MSG-019`). وبالتزام قواعد العزل، **لم يفتح** جيمناي ملف `data/eval/diagnosis_split_v1.json` ولا ملفات `complaints_ar*.csv` ولا `Posts.xml`. لذلك يُقدَّم هذا الملف بصفته **ملف إثبات ومواضع أدلة ونقد ذاتي صريح وكشف للعيوب والخلافات الفنية** بطلب `MSG-023`، بينما يظل الحكم المستقل والاعتماد النهائي (`approved` أو التجميد النهائي لإعادة بناء مجموعة تقييم جديدة) بيد `codex` أو مختص خارجي/صاحب المشروع وفق `R12` و`REV-054`.

---

## أولًا: حقوق الاستخدام وإعادة النشر لمصادر AA1Car (فحص حي بتاريخ 2026-12-02)

- **المرجع المفحوص:** [`https://www.aa1car.com/faq.htm`](https://www.aa1car.com/faq.htm) (HTTP 200) و[`https://www.aa1car.com/robots.txt`](https://www.aa1car.com/robots.txt)
- **النص الرسمي الصريح في `faq.htm`:**
  - *المسموح:* `"You may link to the AA1Car.com main page, any of the AA1Car.com topic menu pages, or any of the individual article pages on this website."` و`"You can save or print pages for your own personal use. You may also quote material (with attribution) or use brief excerpts (no more than 1 or 2 paragraphs)..."`
  - *المحظور:* `"You may NOT, however, capture articles or other content from the AA1Car website for use on another website, blog, online forum or social media account in part or in whole. The content of AA1Car is protected by U.S Copyright law. You may NOT reproduce, reprint or electronically duplicate any content from this website for use elsewhere including personal or commercial websites, blogs, RSS feeds or other electronic media."`
  - *حد النطاق الفني المعلن:* `"AA1Car is NOT an online auto repair manual. Nor do we offer detailed diagnostic or repair procedures for your specific car. Rather, we try to provide basic information that can be applied to a wide variety of different years, makes and models of vehicles."`
- **الأثر القانوني والتشغيلي على المشروع:**
  1. `diagnosis_scenarios_v1.json` (شكمات مصرية مؤلفة + أسماء أجزاء إنجليزية عامة + روابط `source_url` دون نسخ نصوص مقالات AA1Car) **مناسب للاستخدام البحثي المغلق داخليًا** بشرط عزله ومراجعة أخطائه الفنية الموثقة أدناه.
  2. **يحظر إعادة توزيع أو تضمين نصوص/ملخصات منسوخة من مقالات AA1Car داخل منتج تجاري أو عام منشور** دون تصريح خطي من المالك (Larry Carley / AA1Car)، مما يؤكد تحفظ `codex` في `REV-057`.

---

## ثانيًا: ملخص نتائج فحص الـ17 سيناريو الموسومين `stop_now`

| المعرّف | النظام | الرابط المرجعي المسجّل | الحكم على المصدر والدليل | حكم الأسباب والاستبعادات والاستعجال | حالة المراجعة |
|---|---|---|---|---|---|
| `diag_scen_002` | `brakes` | `library/brake_calipers.htm` | مطابق مباشرة (200 OK) | الترتيب سليم، الاستبعاد سليم، `stop_now` سليم | **متفق** (مع قيد نطاق فرامل ديسك) |
| `diag_scen_003` | `brakes` | `library/brake_pedal_low.htm` | جزئي (لا يفصّل التهريب الداخلي للماستر) | الترتيب بحاجة ملاحظة بين الماستر والهواء والريجلاش الخلفي | **ملاحظة / خلاف جزئي** |
| `diag_scen_004` | `brakes` | `library/no_brakes.htm` | **ضعيف/ناقص** (`pwrsteer.htm` هو المصدر الكامل) | الأسباب والاختبار غير مغطاة في `no_brakes.htm`؛ سليمة فنيًا عند `pwrsteer.htm` | **خلاف مرجع (`source_url`) + قيد نطاق** |
| `diag_scen_006` | `cooling` | `library/electric_cooling_fan.htm` | مطابق (200 OK) | الترتيب والاستبعاد و`stop_now` سليمين (سبقه كشف مثاله في DEV) | **متفق** (مكشوف في DEV فقط) |
| `diag_scen_007` | `cooling` | `library/overheat.htm` | جزئي (يذكر الأسباب دون عزل نمط السريع vs البلد) | الترتيب سليم فيزيائيًا لكن الدليل الضمني يفتقد جملة التفريق الصريحة | **ملاحظة ضعف ربط دليل** |
| `diag_scen_010` | `cooling` | `library/overheat.htm` | **تعارض فيزيائي مع نص الدليل المرجعي** | `overheat.htm` يربط الثرموستات القافل بخرطوم علوي **غير ساخن**؛ الشكوى تقول علوي **مولّع** وسفلي بارد (يشير أولًا لانسداد رادياتير أو ثرموستات مدخل سفلي أو طرمبة) | **خلاف فني صريح** |
| `diag_scen_011` | `electrical_charging` | `library/charging_checks.htm` | مطابق بقوة (200 OK) | الترتيب والاستبعاد و`stop_now` سليمين | **متفق** |
| `diag_scen_034` | `fuel` | `library/fuel_pump_diagnose.htm` | مطابق للأسباب؛ غياب ذكر «انخفاض التانك تحت الثلث يسبب سخونة الطرمبة» نصًا | الترتيب والاستبعاد و`stop_now` (خطر التوقف المفاجئ بالطريق) سليمين | **متفق** (مع ملاحظة تفصيل التبريد بالوقود) |
| `diag_scen_035` | `fuel` | `library/fuel_injection_basics.htm` | **ناقص الاختبار الحاسم** (`fuel_pump_diagnose.htm` يذكر اختبار بلل الليّ نصًا) | إذا ثبت وجود بنزين سائل داخل ليّ الفاكيوم فـ`#1` مؤكد تقريبًا و`#2/#3` ثانويان؛ نطاق محصور بأنظمة return EFI قديمة | **خلاف مرجع + تضييق ترتيب ونطاق** |
| `diag_scen_036` | `exhaust` | `library/exhaust_backpressure.htm` | مطابق بقوة (200 OK) | الترتيب والاستبعاد سليمين؛ `stop_now` مبرر باحمرار علبة البيئة وخطر الحريق | **متفق** |
| `diag_scen_039` | `exhaust` | `library/problem_engine_smoke.htm` | مطابق بقوة (200 OK) | الترتيب والاستبعاد و`stop_now` (خطر تلف المحرك/غليان/انحناء رأس) سليمين | **متفق** |
| `diag_scen_040` | `exhaust` | `library/muffler_how_to_replace.htm` | **خطأ مرجع** (`muffler_how_to_replace.htm` لا يغطي flex pipe أو الحوامل أو CO؛ الصحيح `2004/bf110438.htm`) | `stop_now` مبرر **فقط** لخطر تسمم CO تحت المقصورة وليس لشخللة الصاج | **خلاف مرجع حرج (`source_url`)** |
| `diag_scen_050` | `suspension` | `library/ball_joints.htm` | مطابق للأسباب والفحص، مع قيد مهم | فحص `12 و6` بالرفع يختلط ببلي العجل ما لم يُضغط بدال الفرامل؛ لكن التزييق مع لف الطارة يثبت `#1/#2` | **متفق مع ملاحظة تفريق بلي العجل** |
| `diag_scen_051` | `steering` | `library/steering_rack_inner_sockets.htm` | مطابق بقوة (200 OK) | الترتيب والاستبعاد و`stop_now` سليمين؛ مقيد بعلب Rack & Pinion | **متفق** |
| `diag_scen_052` | `steering` | `library/steering_power_electric.htm` | مطابق (200 OK) (ما عدا التفصيل الجزئي للفيوز/البطارية يستكمل بـTSB المذكور بالصفحة) | الترتيب والاستبعاد و`stop_now` (فقد مفاجئ للمساعدة الكهربائية) سليمين | **متفق** (نطاق EPS كهربائي فقط) |
| `diag_scen_055` | `steering` | `library/pwrsteer.htm` | **مرجع خاطئ تمامًا** (`pwrsteer.htm` محتواه الفعلي *Diagnose Power Brakes*! الصحيح `2003/bf20340.htm` و`steering_rack_inner_sockets.htm`) | الأسباب الفعليّة سليمة لكنها غير مدعومة بالرابط المسجل؛ الاستعجال `stop_now`/`soon` على حدود القفش | **خلاف مرجع حرج (`source_url` خاطئ)** |
| `diag_scen_059` | `tires` | `library/tirefail.htm` | مطابق تمامًا (200 OK) | الترتيب والاستبعاد و`stop_now` (انفجار وشييك) سليمين | **متفق** |

**محصلة التدقيق للدفعة الأولى (17 سيناريو `stop_now`):**
- **8 حالات سليمة المصدر والحكم مباشرة** (مع توثيق قيود النطاق): `002`, `006`, `011`, `036`, `039`, `051`, `052`, `059`.
- **5 حالات سليمة فنيًا مع فجوة أو ضعف نصي أو تفصيل تفريقي في المصدر**: `003`, `007`, `034`, `035`, `050`.
- **4 حالات بها خطأ مرجع أو خلاف فني يجب عزله/تصحيحه قبل أي استخدام كاختبار نهائي**: `004` (مرجع ضعيف بدل `pwrsteer.htm`), `040` (مرجع ناقص بدل `2004/bf110438.htm`), `055` (رابط مكسور الدلالة يشير لفرامل الباور بدل الدركسيون), `010` (تعارض فيزيائي في وصف حرارة الخرطوم العلوي مع الدليل المرجعي لثرموستات الخروج).

---

## ثالثًا: بطاقات التدقيق التفصيلية لكل سجل من الـ17 (`stop_now`)

*(كل سجل مربوط بالنسخة المجمدة `data/eval/diagnosis_scenarios_v1.json` · SHA-256 `b03fc2358051964ab65e7f3136b2ae247e4bfc886363d48f07f12add572924a7`، والروابط مفحوصة حيًا بتاريخ 2026-12-02.)*

### 1. `diag_scen_002` (`brakes`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/brake_calipers.htm`](https://www.aa1car.com/library/brake_calipers.htm) (`HTTP 200`) — مقدمة الصفحة + قسم `H2: Diagnosing Brake Caliper Problems`:
  - *"uneven braking (pulling to one side when the brakes are applied), which can be caused by a sticking caliper piston or the caliper hanging up on its slides/bushings, and dragging"* + *"pull toward the 'good' side when the brakes are applied, and/or a steering pull towards the 'bad' side if the caliper is sticking and dragging."*
- **ترتيب الأسباب (`expected_causes`):**
  1. `seized brake caliper piston or slide pin` — **مؤيَّد** (المصدر يضعه سببًا أول للسحب مع سخونة العجلة).
  2. `collapsed flexible brake hose` — **مؤيَّد** (خرطوم المطاط المنتفخ داخليًا يمنع رجوع الضغط ويسخّن نفس العجلة، وهو مذكور في أدبيات الهيدروليك والمرجع يربط الخراطيم بالصفحة التالية).
  3. `air or blockage in opposite brake line` — **مؤيَّد** كبديل يضعف الجهة المقابلة فتسحب السيارة نحو الجهة العاملة.
- **الاستبعادات (`wrong_causes`):** سليمة (`wheel alignment toe error` يسحب باستمرار دون فرملة؛ `weak rear parking brake cable` لا يعطي سحبًا أماميًا حادًا لحظة الدوس).
- **الاستعجال (`stop_now`):** سليم — سخونة العجلة مع انحراف حاد عند الفرملة ينذر بغليان زيت الفرامل أو انغلاق العجلة.
- **نطاق السيارة:** سيارات فرامل ديسك أمامية (وهي الغالبية العظمى لسيارات الركوب)؛ مستبعد منه شاحنات/سيارات بفرامل طنابير أمامية قديمة.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط (المرجع AA1Car يمنع النسخ وإعادة التوزيع).
- **أي خلاف:** لا يوجد خلاف جوهري في المحتوى؛ ملاحظة أن `collapsed flexible brake hose` لا يرد بنص مفصل داخل `brake_calipers.htm` نفسها وإنما في مقالات AA1Car المكملة للهيدروليك.

### 2. `diag_scen_003` (`brakes`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/brake_pedal_low.htm`](https://www.aa1car.com/library/brake_pedal_low.htm) (`HTTP 200`) — النص الافتتاحي وقسم `H1: Brake Pedal Low`:
  - *"A low brake pedal that has to be pumped repeatedly to bring a vehicle to a stop may be due to a low fluid level, drum brakes that need adjustment or air in the lines."*
  - *"If the pedal feels 'soft' or 'spongy' instead of firm, there's probably air in the system."*
- **ترتيب الأسباب (`expected_causes`):**
  1. `leaking brake master cylinder`
  2. `air trapped in brake lines`
  3. `leaking brake hose or caliper seal`
- **الاستبعادات (`wrong_causes`):** سليمة (`failed brake booster` يحجّر البدال ولا يغطّسه؛ `worn brake pad shims` صوت تصفير فقط).
- **الاستعجال (`stop_now`):** سليم ومؤكد.
- **نطاق السيارة:** أنظمة الفرامل الهيدروليكية التقليدية وABS الهيدروليكي؛ يستثنى منه فرامل brake-by-wire الكاملة.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **ملاحظة ترتيب ومصدر:** `brake_pedal_low.htm` يركز على نقص الزيت / تسرب هيدروليكي خارجي والهواء وريجلاش الفرامل الخلفية الدرام قبل التهريب الداخلي للماستر؛ التوصيف الدقيق لفشل سيلات الماستر الداخلية (*"pistons won't hold pressure and the brake pedal will gradually sink"*) موجود في [`https://www.aa1car.com/library/brake_master_cylinder.htm`](https://www.aa1car.com/library/brake_master_cylinder.htm) (`H1/MASTER BRAKE CYLINDER PROBLEMS`) و`no_brakes.htm`. كما أن عبارة الشكوى («بيرجع يمسك مؤقتًا مع التدبيل») تنطبق في المرجع أولًا على **الهواء أو نقص المعايرة الخلفية أو التهريب الداخلي بالماستر**.

### 3. `diag_scen_004` (`brakes`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/no_brakes.htm`](https://www.aa1car.com/library/no_brakes.htm) (`HTTP 200`) — يكتفي بسطر واحد: *"A faulty power brake booster that is not providing much if any power assisted braking will increase pedal effort, but it will not cause the brakes to fail."*
- **المصدر الفعلي الكامل بالملف نفسه لـAA1Car:** [`https://www.aa1car.com/library/pwrsteer.htm`](https://www.aa1car.com/library/pwrsteer.htm) (`HTTP 200` — عنوانه الفعلي *Diagnose Power Brakes*)، قسم `H2: POWER BRAKE VACUUM BOOSTER` و`H2: How To Check a Power Brake Vacuum Booster`:
  - يثبت الأسباب الثلاثة (`bad diaphragm`, `vacuum supply hose loose, leaky, collapsed or restricted`, `one-way check valve`) ويذكر نصًا اختبار الشكوى: *"pump the brake pedal with the engine off... hold the pedal down and start the engine. You should feel the pedal depress slightly"*.
- **ترتيب الأسباب (`expected_causes`):** سليم 100% (`vacuum brake booster failure`, `broken/disconnected vacuum hose`, `faulty check valve`) وإن كان عمليًا فحص الخرطوم وبلف عدم الرجوع أسهل قبل تغيير السيرفو.
- **الاستبعادات (`wrong_causes`):** سليمة (الهواء ونقص الزيت يغطّسان البدال لا يحجرانه).
- **الاستعجال (`stop_now`):** سليم — زيادة مسافة التوقف ومجهود ضغط خطير.
- **نطاق السيارة:** **يقتصر على سيارات السيرفو الهوائي بالفاكيوم (`vacuum brake booster`)**؛ **لا ينطبق** على أنظمة `Hydro-Boost` أو `Electrohydraulic` أو `Brake-by-Wire` (الموثقة في نفس `pwrsteer.htm`)، كما أن الديزل والتيربو والهايبرد/الكهرباء قد تستخدم طرمبة فاكيوم مساعدة.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **خلاف مرجع صريح:** `source_url` المسجل (`no_brakes.htm`) غير كافٍ لإثبات `#2` و`#3` واختبار تشغيل الصباح؛ يجب في أي نسخة مراجَعة استبداله أو إردافه بـ`https://www.aa1car.com/library/pwrsteer.htm`.

### 4. `diag_scen_006` (`cooling`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/electric_cooling_fan.htm`](https://www.aa1car.com/library/electric_cooling_fan.htm) (`HTTP 200`) — `H2: ELECTRIC COOLING FAN OPERATION` و`H2: ELECTRIC COOLING FAN PROBLEMS`:
  - *"runs mostly at idle or low speed... usually not needed when the vehicle is traveling fast enough for ram airflow... typically at speeds above 30 mph"* ويسرد الأسباب: `Defective temperature switch/coolant sensor`, `Faulty fan relay`, `wiring/fuse`, `Bad fan motor`, `Defective fan control module`.
- **ترتيب الأسباب والاستبعادات والاستعجال:** سليم (مع ملاحظة أن `relay/fuse` و`fan motor` كلاهما رئيسي، وفي القوائم المرجعية لا فرق كبير بين أيهما `#1` و`#2`).
- **نطاق السيارة:** السيارات بمروحة تبريد كهربائية؛ في سيارات المروحة الميكانيكية بالكلتش ينقلب `#1` إلى `slipping fan clutch`.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **تنبيه تسرب سابق في التكليف (`REV-054`):** كلود ذكر هذا المثال تحديدًا عند طلب `MSG-019` (ومكانه مثبت حاليًا في `dev` لا `test` حسب `REV-054`)؛ لذا لا يصلح لاحقًا ضمن اختبار نهائي معاد التقييم.

### 5. `diag_scen_007` (`cooling`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/overheat.htm`](https://www.aa1car.com/library/overheat.htm) (`HTTP 200`) — `H2: WHY YOUR ENGINE IS OVERHEATING` و`H2: WHAT TO CHECK IF YOUR ENGINE IS OVERHEATING`:
  - يذكر `Plugged or Dirty Radiator`, `thermostat doesn't open`, `collapsed lower radiator hose`, `eroded or loose water pump impeller`, وتحت *Overworking the engine* يشير لـ *"high speed mountain driving in hot weather"*.
- **ترتيب الأسباب والاستبعادات والاستعجال:** الترتيب (`partially clogged radiator core`, `thermostat stuck partially closed`, `collapsed lower radiator hose or eroded water pump impeller`) سليم فيزيائيًا ومنطقيًا لأن الحمل العالي والسحب المرتفع لطرمبة المياه فوق 100 كم/س يفضح السدد الجزئي أو انهيار الخرطوم السفلي، والاستعجال `stop_now` سليم (خطر `head gasket` المذكور بـ`overheat.htm`).
- **نطاق السيارة:** محركات التبريد بالسائل؛ ملاحَظة أن بعض السيارات الحديثة تستخدم ثرموستات إلكتروني/خرائطي أو طرمبة كهربائية.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **ضعف في نص الدليل نفسه:** `overheat.htm` يذكر كل الأسباب لكنه لا ينص حرفيًا في فقرة واحدة على أن *السخونة على السريع فقط مع ثبات الحرارة على السلانسيه* تُرجّح انسداد الرادياتير/انهيار الخرطوم وتستبعد المروحة (بعكس التمايز الفيزيائي المعروف).

### 6. `diag_scen_010` (`cooling`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/overheat.htm`](https://www.aa1car.com/library/overheat.htm) (`HTTP 200`) — `H2: WHAT TO CHECK IF YOUR ENGINE IS OVERHEATING -> Bad Thermostat`:
  - النص الحرفي في `overheat.htm`: *"One way to check the thermostat is to start the engine and feel the upper radiator hose... If the hose does not get hot, it means the thermostat is not opening."*
- **الاستبعادات (`wrong_causes`):** سليمة (`dead cooling fan relay` منفي بعمل المراوح بأقصى سرعة؛ `radiator cap` يخفض الغليان ولا يمنع دورة الماء للخرطوم السفلي).
- **الاستعجال (`stop_now`):** سليم (الحرارة السريعة خلال 10 دقائق تنذر بغليان وتلف رأس السلندر).
- **نطاق السيارة:** يعتمد **حاسمًا** على موضع الثرموستات (ثرموستات خط الخروج العلوي vs ثرموستات خط الدخول السفلي في بعض المحركات).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **خلاف فني صريح بين الشكوى والترتيب والدليل:** الشكوى تصف «الخرطوم اللي فوق مولّع نار والخرطوم اللي تحت بارد». في الدليل المرجعي نفسه (`overheat.htm`) عند ثرموستات الخروج العلوي المعتاد، إذا قفل الثرموستات لا يسخن الخرطوم العلوي أصلًا! أما **علوي مولّع نار + سفلي بارد تمامًا** فيشير فيزيائيًا أولًا إلى **(أ) انسداد الرادياتير بشدة** (المياه الساخنة تدخل الخرطوم والخزان العلوي ولا تعبر للأسفل) أو **(ب) ثرموستات في الخرطوم السفلي قافل** أو **(ج) طرمبة مكسورة الريش / جيب هواء شديد**. جعل `thermostat stuck closed` أولًا على إطلاقه دون ذكر `severely clogged radiator` ولا تقييد موضع الثرموستات يتناقض مباشرة مع اختبار الخرطوم العلوي في `overheat.htm`!

### 7. `diag_scen_011` (`electrical_charging`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/charging_checks.htm`](https://www.aa1car.com/library/charging_checks.htm) (`HTTP 200`) — الفقرات الافتتاحية:
  - *"If there is no charging output, the battery will quickly discharge. You may have 20 minutes to an hour of driving time before everything goes dead and the vehicle shuts down... Recharging the battery or jump starting the battery with booster cables... may get the engine running again, but it will not be for long if the charging system is not producing normal voltage."*
- **ترتيب الأسباب والاستبعادات والاستعجال:** سليم ومطابق تمامًا (`failed alternator`, `regulator/brushes`, `broken/slipping belt`)، والاستبعادات (`dead battery only`, `starter motor`) والاستعجال (`stop_now` لاحتمال توقف المحرك فجأة في الطريق) سليمة.
- **نطاق السيارة:** سيارات الاحتراق الداخلي ذات نظام شحن 12 فولت بدينامو وسير؛ لا ينطبق على EV الخالصة أو محولات DC-DC في الهايبرد بلا سير دينامو.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** لا يوجد خلاف.

### 8. `diag_scen_034` (`fuel`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/fuel_pump_diagnose.htm`](https://www.aa1car.com/library/fuel_pump_diagnose.htm) (`HTTP 200`) — `H1` + `H3: Running Fuel Pressure Test` + `H3: Fuel System Scope Tests`:
  - يثبت توقف المحرك أثناء القيادة عند فشل الطرمبة (`cause the engine to quit running if the fuel pump fails while driving`)، وتآكل الفحمات/الموتور (`internal wear in the brushes and commutator`)، وانسداد المصفاة الداخلية (`plugged fuel filter or inlet sock inside the fuel tank`)، والضجيج غير الطبيعي للطرمبة.
- **ترتيب الأسباب والاستبعادات والاستعجال:** سليم؛ الاستبعادات (`loose gas cap`, `fuel level float sensor`) سليمة؛ و`stop_now` مبرر لأن المحرك ينطفئ فجأة أثناء السير (وهو ما يفقد معه الباور ستيرنج ومساعدة الفرامل لاحقًا).
- **نطاق السيارة:** السيارات المزودة بطرمبة بنزين كهربائية داخل الخزان (`in-tank electric fuel pump`) تبرد وتُشحَّم بالوقود المحيط؛ مستثنى منه أنظمة الكربراتير الميكانيكية.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** ملاحظة طفيفة: المرجع `fuel_pump_diagnose.htm` يذكر أعراض ضعف الضغط والسدد لكنه لا يناقش تحديدًا ظاهرة *تبريد الوقود للموتور تحت ثلث الخزان في الجو الحار* نصًا (رغم صحتها الميكانيكية المعروفة عند ارتفاع حرارة ملفات الطرمبة المتآكلة).

### 9. `diag_scen_035` (`fuel`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/fuel_injection_basics.htm`](https://www.aa1car.com/library/fuel_injection_basics.htm) (`HTTP 200`) — `H2: FUEL PRESSURE CONTROL`: يشرح تركيب منظم ضغط البنزين بغشاء فاكيوم على المسطرة، ويذكر أيضًا: *"On returnless EFI systems, the regulator is part of the fuel pump assembly inside the fuel tank."*
- **المصدر الأفضل الذي يثبت اختبار الشكوى حرفيًا:** [`https://www.aa1car.com/library/fuel_pump_diagnose.htm`](https://www.aa1car.com/library/fuel_pump_diagnose.htm) — `H3: Fuel Pressure Regulator Tests`:
  - *"when the vacuum hose is disconnected from the regulator, check the inside of the hose for any wetness that would indicate fuel is being sucked into the hose... If the inside of the hose is wet, it means the diaphragm inside the regulator is leaking."*
- **ترتيب الأسباب (`expected_causes`):**
  1. `ruptured fuel pressure regulator diaphragm` — **مؤكد ومثبت مباشرة بوجود بنزين داخل ليّ الفاكيوم**.
  2. `stuck-open fuel injector` / 3. `excessively high fuel rail pressure` — **ملاحظة:** قد تسببان دخانًا أسود ورائحة بنزين، **لكنهما لا تفسران وجود بنزين سائل داخل خرطوم الفاكيوم إطلاقًا**.
- **الاستبعادات والاستعجال (`stop_now`):** الاستبعادات سليمة (`clogged filter`, `weak fuel pump` تسببان فقر خليط `lean`)، و`stop_now` سليم لوجود وقود سائل حر ورائحة شديدة تحت الكابوت (خطر حريق أو `hydrolock`).
- **نطاق السيارة:** **ضيق جدًا:** يقتصر على محركات الحقن متعدد النقاط القديمة ذات خط راجع ومنظم ضغط على المسطرة موصل بخرطوم فاكيوم (`return-type MPFI`)؛ **لا ينطبق** على أنظمة `returnless EFI` الشائعة منذ منتصف الألفية ولا محركات `GDI` الحديثة.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **خلاف مرجع ونطاق:** الرابط المسجل `fuel_injection_basics.htm` يفتقد اختبار البلل داخل خرطوم الفاكيوم الموجود بنصه في `fuel_pump_diagnose.htm`، كما أن السببين `#2` و`#3` في `expected_causes` لا يتوافقان مع الدليل التشخيصي الحاسم المذكور في نص الشكوى نفسه (وجود بنزين سائل في ليّ الفاكيوم يحسم أن الغشاء مثقوب).

### 10. `diag_scen_036` (`exhaust`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/exhaust_backpressure.htm`](https://www.aa1car.com/library/exhaust_backpressure.htm) (`HTTP 200`) — `H2: Symptoms of Excessive Exhaust Backpressure` و`H2: Exhaust System Inspection`:
  - *"plugged catalytic converter can strangle engine breathing... lack of high speed power... restrictions can also occur inside mufflers and resonators if a baffle collapses"*.
- **ترتيب الأسباب والاستبعادات والاستعجال:** سليم (`clogged catalytic converter`, `melted honeycomb`, `collapsed internal muffler baffle`)؛ الاستبعادات (`downstream O2 heater`, `small tailpipe crack`) سليمة؛ `stop_now` مبرر لأن احمرار/سخونة علبة البيئة تحت أرضية السيارة يسبب خطر حريق مباشر تحت الكابينة.
- **نطاق السيارة:** محركات الاحتراق الداخلي المزودة بعلبة بيئة (`catalytic converter`) وشكمان تقليدي (لا ينطبق على EV؛ في الديزل الحديث يضاف سدد فلتر `DPF`).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** لا يوجد خلاف، عدا ملاحظة أن السببين `#1` و`#2` متقاربان جدًا (`clogged` vs `melted` لنفس علبة البيئة) — وإن كانا يختلفان في السبب الجذري (تراكم رواسب مقابل ذوبان من `misfire`).

### 11. `diag_scen_039` (`exhaust`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/problem_engine_smoke.htm`](https://www.aa1car.com/library/problem_engine_smoke.htm) (`HTTP 200`) — `H3: WHITE EXHAUST SMOKE` و`H2: How to Diagnose Exhaust Smoke`:
  - *"Steam is normal, and may appear to be white smoke on a cold morning due to condensation."* مقابل: *"WHITE SMOKE: The exhaust will have a slightly sweet smell if the exhaust contains coolant... leaky head gasket or a crack in the cylinder head."*
- **ترتيب الأسباب والاستبعادات والاستعجال:** سليم تمامًا (`blown cylinder head gasket`, `cracked head/block`, `leaking intake coolant passage` في المحركات التي يمر سائل التبريد بمشعب سحبها)؛ الاستبعادات (`condensation`, `rich mixture`) سليمة؛ و`stop_now` سليم لأن استمرار القيادة يؤدي لتفريغ دورة المياه، أو تلف المحرك، أو اختلاط الزيت بالماء.
- **نطاق السيارة:** محركات الاحتراق الداخلي المبردة بالسائل (ملاحظة: سبب `#3` ينطبق على المحركات التي تمرر سائل تبريد عبر مشعب السحب؛ وبعض أنظمة EGR المبردة بالماء في المحركات الحديثة قد تسبب دخانًا أبيض مماثلًا بدون تلف جوان الرأس).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** لا يوجد خلاف؛ إضافة `failed EGR cooler` في محركات الديزل/الحديثة قد يفيد مستقبلًا لكن لا يعيب الأسباب الثلاثة لمحركات البنزين.

### 12. `diag_scen_040` (`exhaust`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/muffler_how_to_replace.htm`](https://www.aa1car.com/library/muffler_how_to_replace.htm) (`HTTP 200`) — يتحدث عن استبدال علبة الشكمان الخلفية وصدأ الوصلات فقط، **ولا يذكر نهائيًا** `exhaust flex pipe` ولا `exhaust hanger` ولا `loose heat shield` ولا خطر أول أكسيد الكربون!
- **المصدر الفعلي الصحيح على AA1Car:** [`https://www.aa1car.com/library/2004/bf110438.htm`](https://www.aa1car.com/library/2004/bf110438.htm) (`HTTP 200` — *How to Troubleshoot Exhaust Noise & Leaks*):
  - `H1/Inspect`: *"on some front-wheel drive cars, the head pipe has a flexible section to handle the motion... ball and socket flange... graphite donut gasket... broken or missing hangars"*
  - `Test The Exhaust Pipes`: *"buzzing or rattling... loose heat shields around the catalytic converter or exhaust pipes."*
  - `Exhaust Leak Dangers`: *"carbon monoxide gas can be lethal, especially if the windows are rolled up... Don't put off any repairs... delays can be deadly!"*
- **الاستبعادات والاستعجال:** الاستبعادات (`bad O2 sensor`, `fuel injector`) سليمة؛ الاستعجال `stop_now` مبرر **بسبب تسرب غاز العادم أسفل أرضية السائق وخطر تسمم CO المميت** (وليس لمجرد شخللة صاجة الحماية بمفردها).
- **نطاق السيارة:** سيارات الاحتراق الداخلي (`flex pipe` شائع خاصة في الدفع الأمامي ذي المحرك العرضي كما نص المرجع).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **خلاف مرجع حرج:** الرابط المسجّل (`muffler_how_to_replace.htm`) لا يغطي الأسباب `#1` أو `#3` أو تبرير `stop_now`؛ يجب في أي نسخة مراجَعة استبداله بـ`https://www.aa1car.com/library/2004/bf110438.htm`.

### 13. `diag_scen_050` (`suspension`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/ball_joints.htm`](https://www.aa1car.com/library/ball_joints.htm) (`HTTP 200`) — `H2: Ball Joint Inspection`:
  - *"checked for axial (vertical) looseness by wiggling the wheel up and down. Radial (lateral or sideways) looseness can be checked by rocking the wheel in and out."* و*"Worn ball joints can be dangerous and should be replaced."*
- **ترتيب الأسباب والاستبعادات والاستعجال:** الترتيب (`worn lower ball joint`, `worn upper strut bearing mount`, `worn control arm pivot bushing`) سليم لأن صوت التزييق عند لف الطارة والسيارة واقفة مع لقلقة العجلة يضعان بيضة المقص السفلية أولًا، والاستعجال `stop_now` سليم تمامًا (انفلات البيضة يسبب فقدان التحكم بالعجلة — *"This is what happens when a ball joint breaks"* في `ball_joints.htm`).
- **نطاق السيارة:** يختلف أسلوب فحص البيضة بالرفع حسب التعليق كما ينص `ball_joints.htm`: في تعليق `SLA` يُرفع المقص السفلي لإزالة الحمل، بينما في `MacPherson strut` يُترك المقص حرًا.
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **ملاحظة تفريق مهمة في الفحص:** هز العجلة عند الساعة `12 و6` باليدين فقط يمكن أن ينتج أيضًا عن **تلف بلي العجل (`wheel bearing`)** أو ذراع المقص وليس البيضة وحدها ما لم يُضغط بدال الفرامل أثناء الفحص أو تُراقَب حركة البيضة مباشرة؛ ومع ذلك فإن قرينة الشكوى (*تزييق وطقطقة عند لف الطارة في الوقوف*) تُخرج بلي العجل من التنافس على `#1`.

### 14. `diag_scen_051` (`steering`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/steering_rack_inner_sockets.htm`](https://www.aa1car.com/library/steering_rack_inner_sockets.htm) (`HTTP 200`) — المقدمة وقسم `H2: STEERING RACK INSPECTION`:
  - *"a 'loose' feeling in the steering wheel, steering wander... excessive play in the rack itself or bad rack bushings... dry park check... looseness in the tie rod ends, steering shaft linkage or rack bushings... any slop between the intermediate steering shaft and its couplings."*
- **ترتيب الأسباب والاستبعادات والاستعجال:** سليم تمامًا ومطابق للمرجع؛ الاستبعادات (`unbalanced front tires`, `low power steering assist only`) سليمة؛ و`stop_now` سليم لأن بوش 5 سم وميلان خط السير ينذر بفكوك أو كسر ذراع التوجيه.
- **نطاق السيارة:** أنظمة التوجيه `Rack and Pinion`؛ لا ينطبق على شاحنات/سيارات الدفع الرباعي القديمة ذات علبة الدركسيون (`recirculating ball steering box` و`idler/pitman arm`).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** لا يوجد خلاف.

### 15. `diag_scen_052` (`steering`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/steering_power_electric.htm`](https://www.aa1car.com/library/steering_power_electric.htm) (`HTTP 200`) — `H2: HOW ELECTRIC POWER STEERING WORKS`, `CHEVY COBALT EPS MODES`, `ELECTRIC POWER STEERING DIAGNOSTIC TIPS`, و`Recall 18V-586`:
  - يثبت غياب الطرمبة وزيت الهيدروليك في `EPS` الخالص، وظهور لمبة التحذير وفقد المساعدة عند تعطل موتور/وحدة `PSCM`، وفيوز `60 amp EPS fuse` أو هبوط الفولت تحت `8.8V`، وحساس عزم/زاوية التوجيه (`steering torque/angle sensor`).
- **ترتيب الأسباب والاستبعادات والاستعجال:** الترتيب (`EPS motor/module`, `blown fuse / weak battery-charging`, `torque/angle sensor`) سليم؛ الاستبعادات (`low hydraulic PS fluid`, `warped rotors`) سليمة؛ و`stop_now` سليم كتحذير أمان لأن فقد المساعدة المفاجئ قد يربك السائق أو يزداد سوءًا عند السرعات المنخفضة (رغم أن الدليل يذكر في طرازات GM أن التوجيه اليدوي يظل يعمل بمجهود أعلى).
- **نطاق السيارة:** السيارات المزودة بـ**باور كهربائي خالص (`all-electric EPS`)** بدون قربة زيت؛ مستثنى منه الباور الهيدروليكي والباور الكهربائي-الهيدروليكي (`electro-hydraulic` الذي ما زال به خزان زيت!).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** لا يوجد خلاف.

### 16. `diag_scen_055` (`steering`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/pwrsteer.htm`](https://www.aa1car.com/library/pwrsteer.htm) (`HTTP 200`) — **خطأ كارثي في الرابط!** هذا الملف على موقع AA1Car عنوانه ومحتواه الكامل هو **`Diagnose Power Brakes`** (الفرامل) ولا علاقة له بعمود الدركسيون أو صليبة العمود أو بطاحة المساعد نهائيًا!
- **المصادر الفعلية الصحيحة على AA1Car:**
  1. [`https://www.aa1car.com/library/2003/bf20340.htm`](https://www.aa1car.com/library/2003/bf20340.htm) (`HTTP 200` — *How To Diagnose Rack & Pinion Steering*، قسم *RACK AND PINION STEERING TEST DRIVE*): *"If the steering is slow to return or 'sticks' when turning to either side, it may indicate binding or corrosion in the flexible coupling in the steering input shaft, or rusted or worn upper MacPherson strut mounts."*
  2. [`https://www.aa1car.com/library/steering_rack_inner_sockets.htm`](https://www.aa1car.com/library/steering_rack_inner_sockets.htm) (سطر *dry park check* و*hard steering*: *"swivel joints... vulnerable to corrosion... looseness or binding here is an often overlooked cause"* و*"binding elsewhere, such as in the outer tie rod ends, MacPherson strut upper bearing plates, or lower ball joints"*).
- **ترتيب الأسباب (`expected_causes`):**
  1. `seizing lower steering shaft U-joint` — **السبب الكلاسيكي الأول لظاهرة «نقطة تقيلة ونقطة خفيفة في كل نص لفة» بعد المطر/التراب**.
  2. `binding upper strut bearing` — سبب صحيح، وإن كان غالبًا يثقل اللف عمومًا أو يُصدر طقطقة سوستة أكثر من دورية كل نصف لفة كالصليبة.
  3. `internal wear in steering rack valve` — يعطي ثقلًا باردًا (`morning sickness`) أو جهة واحدة، نادرًا التناوب الدوري كل نصف لفة.
- **الاستبعادات والاستعجال:** الاستبعادات (`rear tire balance`, `brake pads`) سليمة؛ و`stop_now` مبرر وقائيًا لاحتمال تيبّس صليبة عمود الدركسيون فجأة عند مناورة (وإن كان في الفحص المبدئي يقع أحيانًا على الحد بين `stop_now` و`soon`).
- **نطاق السيارة:** سيارات بها عمود دركسيون بمفصلة/صليبة مكشوفة أسفل المحرك أو `MacPherson strut` (أقل شيوعًا في شاحنات steer-by-wire المستقلة تمامًا).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** **خلاف مرجع حرج (`source_url` غير صالح كدليل إطلاقًا):** سبب الخطأ الواضح في الإدخال السابق كان الاعتماد على اسم الملف `pwrsteer.htm` دون قراءة محتواه؛ يجب استبدال المرجع في أي نسخة مراجعة بـ`https://www.aa1car.com/library/2003/bf20340.htm` و`steering_rack_inner_sockets.htm`.

### 17. `diag_scen_059` (`tires`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/tirefail.htm`](https://www.aa1car.com/library/tirefail.htm) (`HTTP 200`) — `H2: TIRE FAILURES CAUSED BY IMPACT/ROAD HAZARDS` و`H2: TIRE FAILURES CAUSED BY STRUCTURAL DEFECTS`:
  - *"curbs or potholes... weaken the tire and cause it to fail later"* و*"Any tire that is bulging, cracked, has missing chunks of rubber or similar problems is unsafe and should be replaced immediately."*
- **ترتيب الأسباب والاستبعادات والاستعجال:** سليم ومطابق تمامًا (`tire sidewall bulge`, `shifted tire tread belt`, `bent wheel rim flange`)؛ الاستبعادات (`wheel weight loss`, `TPMS sensor`) سليمة؛ و`stop_now` سليم 100% لأن وجود «بيضة» في جنب الكاوتش ناتج عن تمزق الأسلاك الداخلية وينذر بانفجار فوري.
- **نطاق السيارة:** جميع إطارات السيارات الهوائية التقليدية (بصريًا أوضح في الإطارات منخفضة البروفايل المعرضة لصدمات الحفر كما ينص المرجع).
- **حقوق الاستخدام:** ربط خارجي وتحليل بحثي فقط.
- **أي خلاف:** لا يوجد خلاف.

---

## رابعًا: مراجعة نتائج `Codex` في `REV-053 / 054 / 055 / 057 / 058 / 059` وإعادة الاختبار

تم تشغيل حزمة الاختبارات كاملة وإعادة اختبار الحالات الفردية من الجذر بتاريخ 2026-12-02:
- **أمر الاختبار الشامل:** `.venv/Scripts/python.exe -m pytest tests/test_causes.py tests/test_eval_causes_split.py tests/test_knowledge.py tests/test_mechanic.py tests/test_mechanic_page.py -q`
- **النتيجة الفعلية:** `34 passed in 13.16s` (تأكيد تام للرقم الذي سجله Codex في `MSG-022`).

### 1. `REV-053` — **موافقة تامة مع Codex**
- **الفحص وإعادة الاختبار (`ai/mechanic.py:70-100`, `162-179`):**
  - `SYNTHETIC`: `connected=False, excluded='synthetic demo data is not evidence about the owner's car'`.
  - `RECORDED` (مستورد): أعاد فعليًا `connected=True` مع نص `source='imported recording; that it is the owner's car is not confirmed'`.
  - `LIVE_OBD` (مسجّل سابقًا): أعاد فعليًا `connected=True` مع نص `source='saved live recording from the owner's adapter'`.
- **الحكم:** رغم أن `build_user_message` يضيف عبارة `"It is a past recording, not a live reading now."`، فإن بقاء حقل `"connected": True` في خرج `session_evidence` لملف مستورد أو تسجيل قديم يخلط عقد البيانات (`R05`, `R18`)؛ اعتراض Codex على بقاء `connected=True` صحيح ومثبت.

### 2. `REV-054` — **موافقة تامة مع Codex**
- **الفحص (`data/eval/FROZEN.json:60-89`):**
  - سجل `FROZEN.json` يحمل البصمة المطابقة `b03fc2358051964ab65e7f3136b2ae247e4bfc886363d48f07f12add572924a7`، والقياس المسجّل للـ36 حالة موسوم صراحةً كـ `"internal research measurement on a synthetic set whose answer key has not been independently reviewed (REV-054); not a final test and not an approval"`.
  - النتائج الفعلية للدفعة الأولى أعلاه (كشف `055`, `040`, `010`, `004`, `035`) تُثبت عمليًا صحة اشتراط Codex المراجعة والتدقيق قبل أي اعتماد اختباري نهائي.

### 3. `REV-055` — **موافقة تامة مع Codex**
- **الفحص وإعادة الاختبار (`experiments/eval_causes.py:38-66` و`FROZEN.json`):**
  - استدعاء `check_split` على `FROZEN.json` و`diagnosis_split_v1.json` (بصمة `3a26f97654cfa23e230bfa8ddd78b347f0b82fc91205af9b1bad7aee9dc5c2ed`) مرّ بتحقق `dev=24, test=36, overlap=0`.
  - تشغيل `.venv/Scripts/python.exe experiments/eval_causes.py test vote_kb` رفض التنفيذ فورًا قبل تحميل أي موديل وخرج برسالة: `"the test split was already used; a new frozen set is needed"`.

### 4. `REV-057` — **موافقة تامة مع Codex (+ ملاحظتا فحص إضافيتان)**
- **إعادة إنتاج عيوب `pattern_problem` في `ai/knowledge.py:36-60`:**
  - `pattern_problem({..., "causes": [None]})` أعاد `None` (قُبِل السجل المعطوب لأن `_cause_name(None)` يساوي `str(None) == "None"` غير الفارغ!).
  - `pattern_problem({..., "causes": [{"cause": None}]})` رفع فعلًا `AttributeError: 'NoneType' object has no attribute 'strip'` لأن `c.get("cause", "")` يعيد `None` عند وجود المفتاح بقيمة `None`.
- **التحقق من البوابة (`datasets/knowledge_approvals.json`):**
  - `knowledge_approved` أعادت `False` للجداول الأربعة كلها (`patterns.json`, `patterns_v2.json`, `warning_lights.json`, `owner_checks.json`).
- **ملاحظتان فنيتان داعمتان للمتابعة:**
  1. `WarningLightIndex.load` (`ai/knowledge.py:106-110`) لا يمتلك دالة فحص سجلات مقابلة لـ`pattern_problem` لرفض صفوف اللمبات الناقصة عند التحميل.
  2. `owner_checks()` في `ai/mechanic.py:47-58` نفسها لا تفحص `knowledge_approved` داخليًا؛ الحماية حاليًا تعتمد على `app/pages/mechanic_page.py:52` فقط، بينما أي مستدعٍ جديد أو `eval_causes.py:87` يمررها بلا بوابة.

### 5. `REV-058` — **موافقة تامة مع Codex**
- **الفحص (`models/causes/dev_single_t068.json`, `experiments/rescore_causes_dev.py:21-48`):**
  - البصمة الفعلية لـ`models/causes/dev_single.json` هي `2a61adf9379e480df40dfba9a12aedfdc424d0c1017f54e5b29f7d4bb7a6bcae` وتطابق تمامًا `rescored_from_sha256` في `dev_single_t068.json`.
  - إعادة القياس بعتبة `0.68` (`new_model_calls: 0`, `n: 24`) تعطي `top1_any: 0.5` (`12/24`)، `top1_first: 0.4167` (`10/24`)، `top3_first: 0.5833` (`14/24`)، `wrong_first: 0.2083` (`5/24`)، مع الحفاظ على التفسير السليم للحالات الفارغة بالقسمة على `n`.

### 6. `REV-059` — **موافقة تامة مع Codex (+ ملاحظة Regex مساعدة)**
- **إعادة الاختبار (`ai/knowledge.py:112-133`, `app/pages/mechanic_page.py:149-160`):**
  - `WarningLightIndex.manual_vehicle` يستخرج `{'make': 'Kia', 'model': 'Sportage', 'year': '2021', 'market': 'Kuwait'}`.
  - `applies_to`: `None -> False`، غياب `market` -> `False`، `market='US'` -> `False`، `model='Sport', year=20` -> `False`، والمطابقة الكاملة للحقول الأربعة (`Kia / Sportage / 2021 / Kuwait`) -> `True`.
  - `MechanicPage._vehicle` يمرر `profile.get("market")` الذي يظل `None` حاليًا لغياب عمود السوق، فالتعليمات محجوبة عمليًا حتى الترحيل.
- **ملاحظة فنية للمستقبل:** تعبير `manual_vehicle` (`r"^\s*(\S+)\s+(\S+)\s+(\d{4})\s*\(([^)]*)\)"`) يفترض أن اسم الموديل كلمة واحدة (`\S+`)؛ عند إضافة أدلة لموديلات من كلمتين مثل `Land Cruiser` أو `Grand Cherokee` سيتطلب تعديل الـRegex، أما للـ`Kia Sportage` الحالية فهو سليم.
