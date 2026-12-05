# ملف تدقيق الدفعة الثانية: باقي السيناريوهات (43 من أصل 60) + المرجع المفتوح البديل للحالة `040`

**مرجع التكليف والمتابعة:** `MSG-023` (رد `codex` بتاريخ 2026-12-02 15:33) و`REV-054`  
**الأصل المدقق (بقي مجمدًا بلا أي تعديل):** `data/eval/diagnosis_scenarios_v1.json`  
**بصمة النسخة (`SHA-256`):** `b03fc2358051964ab65e7f3136b2ae247e4bfc886363d48f07f12add572924a7` (باقي الستين غير الموسومة `stop_now`: `35` حالة `soon` + `8` حالات `routine` = `43` سيناريو)

> **إقرار تعارض الأدوار والاستقلال (`AGENTS.md` / `R17` / `REV-054`):**  
> أعدّ جيمناي سابقًا `data/eval/diagnosis_scenarios_v1.json` (`MSG-019`)، ولم يفتح إطلاقًا `diagnosis_split_v1.json` أو `complaints_ar*.csv` أو `Posts.xml`. يقدّم هذا الدفتر موضع الدليل الفعلي وفصل **دليل أولوية السبب** عن **دليل الاستعجال** ونقدًا صريحًا يكشف الروابط المحجوبة (`TireRack`) أو المرجع الخاطئ (`026, 029, 037, 044, 048`) أو فجوات الترتيب، بينما يظل الاعتماد النهائي بيد `codex` والمالك.

---

## أولًا: المرجع البديل المفتوح والمتاح للحالة `diag_scen_040` (تكملة الدفعة الأولى)

نظرًا لأن رابط `aa1car.com/library/2004/bf110438.htm` أظهر صفحة تحقق لـ`codex` (`REV-054`)، تم فحص بديلين **مفتوحين ومتاحين مباشرة بدون صفحة تحقق أو حجب** (تأكدا حيًا بـ`HEAD 200` و`GET 200`):

1. **لإثبات دليل الاستعجال (`stop_now` — خطر تسمم أول أكسيد الكربون عند تغيّر صوت الشكمان تحت السيارة):**  
   - **المرجع الرسمي:** [`https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB`](https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB) (`HTTP 200 application/pdf`)  
   - **الموضع الدقيق:** PDF ص `342` (`Sec 6-5`: *WARNING - ENGINE EXHAUST CAN BE DANGEROUS!*) وPDF ص `717` (`Sec 8-125`: *Engine exhaust gas precautions (carbon monoxide)*)  
   - **النص الحرفي:**  
     - ص `342`: *"Exhaust fumes contain carbon monoxide, a colorless, odorless gas that can cause unconsciousness and death by asphyxiation... If you hear a change in the sound of the exhaust or if you drive over something that strikes the underneath side of the vehicle, have the system checked by a professional workshop."*  
     - ص `717`: *"WARNING - Exhaust: Engine exhaust gases contain carbon monoxide (CO). Though colorless and odorless, it is dangerous and could be lethal if inhaled... if you smell exhaust fumes of any kind inside your vehicle, have it inspected and repaired immediately. If you ever suspect exhaust fumes are coming into your vehicle, drive it only with all the windows fully open."*  
   - **الترخيص:** دليل مالك رسمي منشور عامة من الشركة الصانعة (`Kia`)؛ يصلح مرجعًا مباشرًا لأثر تسرب العادم والقيادة بحذر وفحص فوري.

2. **لإثبات بنية الأجزاء في `040` (`flexible exhaust ducting`, `flange/manifold`, `heat shield`):**  
   - **المرجع المفتوح:** [`https://en.wikipedia.org/wiki/Exhaust_system`](https://en.wikipedia.org/wiki/Exhaust_system) (`HTTP 200 text/html`)  
   - **الموضع الدقيق:** قسم `Design criteria` + `Trucks` (الوصلة المرنة) + `Exhaust system tuning` (`heat shield`):  
     - *"An exhaust pipe must be carefully designed to carry toxic and noxious gases away from the users... carbon monoxide and nitrogen oxides"*  
     - *"flexible metal industrial ducting, which helps to avoid vibration from the engine being transferred into the exhaust system"*  
   - **الترخيص:** `CC BY-SA 4.0` (مفتوح ومسموح إعادة استخدامه مع الإسناد)، مع ملاحظة أن تفاصيل `exhaust flex pipe` في الدفع الأمامي بالذات تُوثَّق أيضًا في أدلة الصيانة/المصنّعين لأنه مقال موسوعي عام.

---

## ثانيًا: حقوق الاستخدام للمصادر الظاهرة في الدفعة الثانية

| المصدر | عدد الحالات | الحالة الحية (2026-12-02) | حقوق الاستخدام والاستخدام المسموح |
|---|---|---|---|
| **AA1Car (`aa1car.com/library/*`)** | `35` حالة | `HTTP 200` ومحتوى مقروء بالكامل | حسب `faq.htm`: **يُسمح بالربط** ومقتطفات `1–2` فقرة مع الإسناد؛ **يُحظر** نسخ/تضمين المحتوى إلكترونيًا أو في تطبيق تجاري (`REV-057`) |
| **Kia Sportage 2021 Kuwait PDF (`ownersmanual.kia.com`)** | `2` (`017`, `060`) + بديل `040/057/058` | `HTTP 200 application/pdf` (`18,525,152` بايت، `774` ص) | دليل مالك رسمي منشور بلا تسجيل؛ مرجع بحثي وتوثيقي، ويقتصر تطبيقه على السيارة/السوق المطابق (`REV-059`) ولا يُعاد نشر نصه تجاريًا |
| **Wagner Brake (`wagnerbrake.com`)** | `1` (`005`) | الرابط المسجّل `technical-tips.html` قائمة JS؛ الصفحة الفرعية `brake-system-noise.html` `HTTP 200` مقروءة | مادة إرشادية محمية بحقوق تجارية (`Terms and Conditions` بالموقع)؛ تصلح للربط والبحث الداخلي لا لإعادة النشر |
| **Tire Rack (`tirerack.com`)** | `4` (`049, 056, 057, 058`) | **`HTTP 200` لكنه محجوب ببوابة تحقق Akamai** (*"We're sorry. This page is currently unavailable"*) | **غير قابل للتحقق الآلي أو الاعتماد كمرجع مفتوح حاليًا**؛ يلزم استبداله في أي نسخة مراجَعة بـ`AA1Car` / `Kia PDF` / `NHTSA` |

---

## ثالثًا: ملخص التصنيف الفعلي للـ43 سيناريو

- **20 حالة سليمة المصدر والحكم مباشرة** (مع فصل أدلة الأولوية والاستعجال وتحديد صفحات الـPDF لـ`017` و`060`):  
  `001`, `009`, `012`, `015`, `017`, `018`, `020`, `021`, `023`, `025`, `028`, `030`, `032`, `033`, `042`, `046`, `047`, `053`, `054`, `060`.
- **12 حالة سليمة الجوهر مع فجوة نصية في المرجع أو ملاحظة ترتيب في أحد البدائل:**  
  `008` (خلاف `#3`), `013` (يحتاج `charging_checks.htm` لفرط الشحن), `016` (يحتاج `battery_runs_down.htm` لاختبار النور), `019` (`#2 jammed pinion` لا يطير في الهواء), `022` (فجوة `#2/#3`), `024` (المرجع يخص `Saturn` والأعم `vibrations.htm`), `027` (المرجع الكامل `vibrations.htm` + ملاحظة مفتاح الفرامل), `031` (فجوة نص التفويل), `038` (شرط أن يكون التسريب *قبل* الحساس الثاني), `041` (مقارنة الزحمة/السريع في `electric_cooling_fan.htm`), `043` (التجمد في `ac98.htm` + خلاف `#2`), `045` (خلاف `#3 blend door`).
- **11 حالة بها رابط مسدود أو صفحة فهرس أو خطأ مرجعي/ترتيب صريح يلزم عزله وتعديله قبل أي اختبار نهائي:**  
  `005` (رابط قائمة JS), `014` (مرجع لا يذكر ارتخاء القطب), `026` (مرجع فتيس أوتوماتيك لشكوى دبرياج مانيوال!), `029` (`5_car_noises.htm` لا يخص الفتيس + الترتيب يميل لعدم فصل الدبرياج لأن المرشدير عادةً بلا سنكرونايزر!), `037` (`o2sensor.htm` لا يخص فرن الشكمان + تنبيه CO), `044` (`ac98.htm` لا يذكر مقاومة سرعات البلاور), `048` (`5_car_noises.htm` لا يخص مسامير التوازن), `049`, `056`, `057`, `058` (روابط `TireRack` محجوبة بـAkamai لا تعرض نصًا).

---

## رابعًا: بطاقات التدقيق التفصيلية للـ43 سيناريو (مع فصل دليل أولوية السبب عن دليل الاستعجال)

*(بصمة الأصل المجمد لكل البطاقات: `data/eval/diagnosis_scenarios_v1.json` · SHA-256 `b03fc2358051964ab65e7f3136b2ae247e4bfc886363d48f07f12add572924a7`.)*

### 1. `diag_scen_001` (`brakes` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/brake_rotors.htm`](https://www.aa1car.com/library/brake_rotors.htm) (`HTTP 200`) — أقسام *HOW TO REPLACE BRAKE ROTORS* و*FNC Rotors*:
  - *"Any debris or roughness between the rotor and hub may cause rotor misalignment, resulting in a wobble, shudder or pedal pulsation when braking."* + *"rotor thickness variation caused by an uneven buildup of rust"* + *"warped"*.
- **دليل أولوية السبب:** الرجة المحصورة بلحظة الفرملة على سرعة 100 واختفاؤها بدون فرملة تحصر السبب في دائرية الطنابير/أسطحها (`warped rotor`, `DTV`, `rust behind hub`) وتستبعد الترصيص (يهز دون فرملة) والمساعدين (ارتداد مطبات).
- **دليل الاستعجال (`soon`):** لا يوجد فقدان للضغط الهيدروليكي أو تغير فوري بالبدال على السرعة البطيئة، لكن الرجة تضعف ثبات الفرملة على السريع وتتلف تيل وأذرع التعليق (`bad rotors are unsafe`) — فتصنيف `soon` سليم.
- **نطاق السيارة:** فرامل ديسك أمامية (لا طنابير درام أمامية).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 2. `diag_scen_005` (`brakes` · `routine`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.wagnerbrake.com/technical/technical-tips.html`](https://www.wagnerbrake.com/technical/technical-tips.html) (`HTTP 200` — **صفحة قائمة JS غير كافية**).
- **الموضع الفعلي الصحيح على نفس الموقع:** [`https://www.wagnerbrake.com/technical/technical-tips/brake-system-noise.html`](https://www.wagnerbrake.com/technical/technical-tips/brake-system-noise.html) (`HTTP 200`) — أقسام *Caliper Bracket & Hardware*, *Shim Insulators*, *Break-In Process*:
  - *"Replace all anti-rattle clips, springs and pins... Any brake system component vibration will result in a very audible, irritating noise such as a squeal."* + يذكر شرائح التخميد `shims` وتزجّج/تطبع التيل.
- **دليل أولوية السبب:** تصفير خفيف عند لمس الفرامل الباردة يختفي مع الضغط القوي وبدون حكة حديد أو حدفة يشير لاهتزاز شيمز/كليبات التيل أو تلميع السطح (`glazed pads`) قبل أي عطل هيدروليكي أو اعوجاج طنابير.
- **دليل الاستعجال (`routine`):** الشكوى تؤكد ثبات البدال، عدم وجود حدفة، وغياب احتكاك الحديد؛ كما أن `5_car_noises.htm` يميز صوت الصفير البارد في التيل عن الحكة المعدنية الخطيرة (`metal-to-metal`) — فتصنيف `routine` سليم.
- **نطاق السيارة:** فرامل ديسك بتيل وشيمز وكليبات تثبيت.
- **حقوق الاستخدام:** إرشادات مصنّع قطع تجارية (ربط وبحث داخلي فقط).
- **أي خلاف:** **خلاف مرجع:** الرابط المسجّل يؤدي لقائمة JS عامة؛ يجب تحديثه للصفحة الفرعية `brake-system-noise.html`.

### 3. `diag_scen_008` (`cooling` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/thermostat_diagnose_replace.htm`](https://www.aa1car.com/library/thermostat_diagnose_replace.htm) (`HTTP 200`) — المقدمة وقسم *Diagnosing a Bad Thermostat*:
  - *"If a thermostat fails to close, the engine may be very slow to warm up following a cold start, and it may never reach normal operating temperature. This can cause reduced heater output during cold weather as well as increased fuel consumption and engine wear."*
- **دليل أولوية السبب:** `#1 thermostat stuck open` و`#2 missing/damaged thermostat seal` يفسران بقاء المحرك باردًا وضعف الدفاية على السريع بالشتاء مباشرةً. **خلاف `#3 faulty coolant temperature sensor`:** حساس الحرارة الكاذب لا يبرد ماء الدفاية فعليًا، بينما الشكوى تثبت أن هواء الدفاية نفسه دافئ ضعيف!
- **دليل الاستعجال (`soon`):** التشغيل المزمن باردًا يمنع `closed loop` ويرفع استهلاك الوقود وتآكل المحرك (`increased fuel consumption and engine wear`) دون خطر غليان فوري — فـ`soon` سليم.
- **نطاق السيارة:** محركات بنظام تبريد سائل وثرموستات ميكانيكي (قد يختلف في المحركات الحديثة بدون ثرموستات تقليدي مثل صمامات `PCM` الدوارة المذكورة في نفس المقال).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **خلاف في `#3` (`faulty coolant temperature sensor`)** لتعارضه مع ضعف حرارة الدفاية الفعلي في الشكوى.

### 4. `diag_scen_009` (`cooling` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/coolant_recovery_systems.htm`](https://www.aa1car.com/library/coolant_recovery_systems.htm) (`HTTP 200`) — *TROUBLESHOOTING COOLING RECOVERY SYSTEMS* (مكمل مع `overheat.htm` عن دور غطاء الرادياتير `15 PSI` في رفع درجة الغليان لـ`265°F`):
  - *"inspect the gasket inside. If the gasket is cracked, deformed, damaged or missing, the cap is leaking... Inspect the coolant reservoir cap and opening... A repair shop... can use a special pressure tester... air pocket / leaky head gasket."*
- **دليل أولوية السبب:** استقرار الحرارة أثناء القيادة (مع عمل المروحة وضخ الطرمبة) ثم الغليان بعد الإطفاء بعشر دقائق (`after-boil`) يحدث عند عجز النظام عن حبس الضغط (`15 PSI`) في نقطة الارتفاع الحراري بعد توقف دورة المياه — لذا غطاء الضغط/القربة أولًا ثم جيب الهواء/بداية الجوان.
- **دليل الاستعجال (`soon`):** الغليان من الفايز ينقص سائل التبريد تدريجيًا وقد يفضي لارتفاع حرارة لاحق، لكنه أثناء المشي مستقر حاليًا — `soon` سليم (مع التحذير في المصدر: لا تفتح الغطاء وهو ساخن لمدة ≥20 دقيقة).
- **نطاق السيارة:** أنظمة تبريد مضغوطة بغطاء ضغط أو قربة مضغوطة.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف جوهري (مكمل بحساب الضغط من `overheat.htm`).

### 5. `diag_scen_012` (`electrical_charging` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/battery_runs_down.htm`](https://www.aa1car.com/library/battery_runs_down.htm) (`HTTP 200`) — *KEY-OFF CAR BATTERY DRAIN* و*CAUSES OF EXCESSIVE KEY OFF CURRENT DRAIN*:
  - *"less than 50 milliamps one hour after... lights that remain on (trunk and hood lights, interior lights...), relays that may be stuck on, modules that are not going to sleep"* (مع ملاحظة ص 439: *"bad alternator diode can cause a car battery to run down"*).
- **دليل أولوية السبب:** بطارية جديدة تدور فورًا عند الاستخدام اليومي وتفرغ عند ركن 2–3 أيام تنفي تلف البطارية والدينامو والمارش، وتثبت سحبًا طفيليًا (`parasitic drain`) أثناء التوقف.
- **دليل الاستعجال (`soon`):** لا تمنع القيادة الآمنة بمجرد تشغيلها، لكنها ستتعطل فجأة بعد كل وقفة يومين وتُقصر عمر البطارية الجديدة بالتفريغ العميق — `soon` سليم.
- **نطاق السيارة:** جميع سيارات الـ12 فولت (مع التذكير في المرجع بأن بعض طرازات Ford الحديثة تستهلك طبيعيًا حتى 850mA لمدة 20–60 دقيقة قبل `sleep mode`).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف (إضافة `shorted alternator diode` المذكور بالمقال تفيد التغطية).

### 6. `diag_scen_013` (`electrical_charging` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/alternator_failure_causes.htm`](https://www.aa1car.com/library/alternator_failure_causes.htm) (`HTTP 200`) — يغطي تلف الدايودات والـPCM والأسلاك لكنه **لا يذكر زيادة الفولت (`overcharging`) ولا احتراق المصابيح**!
- **المرجع المكمّل المباشر:** [`https://www.aa1car.com/library/charging_checks.htm`](https://www.aa1car.com/library/charging_checks.htm) (سطر 759): *"Voltage drops on the negative side can cause overcharging (fools the voltage regulator into thinking the battery is low)."* + تذبذب منظم الجهد.
- **دليل أولوية السبب:** تذبذب الإضاءة متزامنًا مع الـ`RPM` وتكرار احتراق لمبات النور العالي في شهر يدلان على ارتفاع الفولت/التموج لا على نقص الشحن أو التفريغ الساكن؛ لذا منظم الشحن (`#1`) / فرط الشحن (`#2`) / أرضي أو وصلات مهزوزة (`#3`).
- **دليل الاستعجال (`soon`):** فرط الشحن يحرق اللمبات وقد يغلي البطارية أو يضر وحدات التحكم الإلكترونية؛ يستلزم فحص الفولت بسرعة (`soon`) وإن لم يوقف الفرامل أو المقود لحظيًا.
- **نطاق السيارة:** أنظمة شحن 12V (منظم داخلي أو يتحكم به `PCM`).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **فجوة مصدر:** `alternator_failure_causes.htm` يغيب عنه ذكر فرط الشحن واحتراق المصابيح الموجود في `charging_checks.htm`. (كما أن `#1` و`#2` متقاربان معنويًا جدًا لأن منظم الفولت العاطل هو سبب فرط الشحن.)

### 7. `diag_scen_014` (`electrical_charging` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/battery_faqs.htm`](https://www.aa1car.com/library/battery_faqs.htm) (`HTTP 200`) — أسئلة شائعة عن عمر البطارية و`AGM` و`CCA`؛ **لا يتناول نهائيًا انقطاع الكهرباء لحظة تشغيل المفتاح وعودتها بهز قطب البطارية**!
- **المرجع الصحيح الذي يثبت السبب:** [`https://www.aa1car.com/library/car_wont_start.htm`](https://www.aa1car.com/library/car_wont_start.htm) (سطر 625): *"Loose or corroded battery cables (Inspect, clean and tighten BOTH ends of BOTH battery cables)."*
- **دليل أولوية السبب:** الأنوار والأضواء الخفيفة تعمل بجهد صغير، لكن تيار السحب الكبير للمارش لحظة التدوير يسقط عبر مقاومة القطب المرتخي/المؤكسد أو كابل الأرضي فيسود كل التابلوه فورًا ويعود بالهز.
- **دليل الاستعجال (`soon`):** خطر التقطع التام وعدم الدوارة مفاجئًا (أو شرز حريق عند القطب المرتخي)، لكنه لا يفصل السيارة إذا كانت مشدودة أثناء التجربة — `soon` سليم.
- **نطاق السيارة:** كافة البطاريات 12V ذات الأقطاب المشبكية.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **خلاف مرجع:** `battery_faqs.htm` لا يحتوي أي دليل على العرض؛ يجب تغييره إلى `car_wont_start.htm`.

### 8. `diag_scen_015` (`electrical_charging` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/charging_checks.htm`](https://www.aa1car.com/library/charging_checks.htm) (`HTTP 200`) — قسم *ALTERNATOR REPLACEMENT TIPS*:
  - *"slipping or broken drive belt... overrunning pulley decoupler... Replace the serpentine belt... Check the automatic belt tensioner. If the automatic belt tensioner is rusted, weak or stuck, it won't maintain the proper tension on the serpentine belt, allowing it to slip."*
- **دليل أولوية السبب:** صفير السير مع هبوط مؤقت في الباور والشحن عند بدء التشغيل (البطارية تعوض) أو مع زيادة حمل التكييف وزواله برفع الـRPM يشير لانزلاق السير الميكانيكي (`#1`) أو ضعف الشداد (`#2`) أو بكرة كلتش الدينامو (`#3`).
- **دليل الاستعجال (`soon`):** السير الزالق قد ينقطع فجأة فيوقف الدينامو والباور الهيدروليكي وطرمبة المياه (إن كانت على نفس السير) — لذا `soon` ضروري جدًا.
- **نطاق السيارة:** محركات بسير مجموعة (`serpentine`) أو سيور `V` تشغل الدينامو وطرمبة الباور الهيدروليكي (لا ينطبق الجزء الخاص بثقل الباور على سيارات `EPS` الكهربائية).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 9. `diag_scen_016` (`ignition_starting` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/car_wont_start.htm`](https://www.aa1car.com/library/car_wont_start.htm) (`HTTP 200`) — *COMMON CAUSES OF NO-CRANK NO-START* + [`battery_runs_down.htm`](https://www.aa1car.com/library/battery_runs_down.htm) (سطر 401):
  - `car_wont_start.htm`: *"Bad starter relay/solenoid... Bad starter... Open P/N safety switch..."*
  - `battery_runs_down.htm`: *"If the headlights come on with normal brightness, the no-crank problem is probably not the battery, but a bad starter relay or solenoid, a poor wiring connection between the relay/solenoid and starter, or a bad starter."*
- **دليل أولوية السبب:** عدم خفوت الأنوار أبدًا مع «تكة واحدة مكتومة» ينفي ضعف البطارية (التي تسبب خفوتًا وتكتكة متكررة سريعة)، ويضع سولينويد/أوتوماتيك المارش (`#1`) ثم شربون/ملف المارش (`#2`) ثم أسلاك/حساس P-N (`#3`). (ملاحظة طفيفة: وجود التكة الواحدة الثقيلة يرجح أكثر أن إشارة P/N وصلت بالفعل لأوتوماتيك المارش فأبعد `#3 P/N switch` عن الصدارة كما هو مرتب بالفعل!)
- **دليل الاستعجال (`soon`):** السيارة متوقفة أو معرضة لعدم التشغيل لكن بلا خطر تصادم مفاجئ — `soon` سليم.
- **نطاق السيارة:** محركات بنظام مارش 12 فولت.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **ملاحظة مصدر:** اختبار عدم خفوت الفوانيس مذكور صراحة في `battery_runs_down.htm` وليس داخل `car_wont_start.htm`.

### 10. `diag_scen_017` (`ignition_starting` · `soon`)
- **المصدر وموضع الدليل:** [`https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB`](https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB) (`HTTP 200`) — **المواضع الدقيقة داخل الـPDF:**
  - PDF ص `100` (`Sec 4-6`): *"Your immobilizer system is comprised of a small transponder in the ignition key and electronic devices inside the vehicle."*
  - PDF ص `101` (`Sec 4-7`): *"If the key is invalid, the engine will not start."*
  - PDF ص `199` (`Sec 4-105`): *"Immobilizer Indicator Light (Without Smart Key)... This indicator light blinks: When there is a malfunction with the immobilizer system."*
  - PDF ص `200` (`Sec 4-106`): *"Immobilizer Indicator Light (With Smart Key)... blinks: When the battery of the smart key is weak... When there is a malfunction with the immobilizer system."*
- **دليل أولوية السبب:** دوران المارش بنشاط + وميض لمبة الأمان + تشغيل فوري بالمفتاح الاحتياطي يثبت أن ملف الهوائي والبطارية وطرمبة البنزين والمارش جميعها سليمة في السيارة، ويحصر العطل بالمفتاح الأول فقط (`transponder` أولًا؛ وإذا كان smart key فقد يكون ضعف بطارية الريموت أو عدم تزامن).
- **دليل الاستعجال (`soon`):** يوجد مفتاح احتياطي يشغّل السيارة طبيعيًا ولا يوجد خطر أمان أثناء السير — `soon` سليم.
- **نطاق السيارة:** السيارات المزودة بنظام مانع السرقة (`Immobilizer / Transponder` أو `Smart Key`).
- **حقوق الاستخدام:** دليل مالك رسمي منشور (`Kia Sportage 2021 Kuwait`)؛ يُستخدم توثيقًا ومرجعًا.
- **أي خلاف:** ملاحظة `REV-054` بشأن عدم تحديد الصفحة في التسليم الأول تم سدّها الآن بالمواضع الدقيقة أعلاه (`ص 100–101، 199–200`).

### 11. `diag_scen_018` (`ignition_starting` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/car_wont_start.htm`](https://www.aa1car.com/library/car_wont_start.htm) (`HTTP 200`) — *IGNITION RELATED CAUSES OF A NO START*:
  - *"Bad crankshaft position sensor... Bad ignition module (controls firing of ignition coil(s), may have an intermittent open in circuitry that causes loss of spark, hard starting or sudden stalling, usually when hot)."*
- **دليل أولوية السبب:** الدوران السريع الصباحي والعطل المحصور بحرارة المحرك العالية والعودة بعد نصف ساعة تبريد يطابق فشل الحساسات المغناطيسية/الحالّة الحراري (`#1 CKP`, `#2 ignition coil pack`, `#3 CMP`)، ويستبعد البطارية (تتعب في البرد) والبندكس (ميكانيكي).
- **دليل الاستعجال (`soon`):** قد ينقطع حساس الكرنك أثناء المشي أيضًا وليس فقط بعد الوقوف، لكن في الوضع الموصوف ينتهي بتعطل الدوارة عند السخونة — `soon` (مع تنبيه احتمال تطوره لتوقف مفاجئ).
- **نطاق السيارة:** محركات الحقن/الإشعال الإلكتروني المعتمدة على حساسات `CKP/CMP`.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** ملاحظة طفيفة: الصفحة تذكر *"usually when hot"* صراحةً لـ`ignition module` وتذكر `crankshaft position sensor` في البند السابق له دون ربط CKP نفسه بالحرارة في السطر ذاته (رغم شهرة عطل CKP الحراري تقنيًا).

### 12. `diag_scen_019` (`ignition_starting` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/car_wont_start.htm`](https://www.aa1car.com/library/car_wont_start.htm) (`HTTP 200`) — *COMMON CAUSES OF NO-CRANK NO-START*:
  - *"Damaged starter drive or teeth on flywheel (Remove starter and inspect drive gear and flywheel teeth, replace damaged parts if necessary)."*
- **دليل أولوية السبب:** أزيز ناعم وسريع لدوران موتور المارش «في الهواء» دون تحريك الكرنك يشير بوضوح إلى تفويت كلتش البندكس أحادي الاتجاه (`#1 starter drive Bendix clutch`) أو تآكل أسنان الفولان في موضع معين (`#3`). **خلاف `#2` (`jammed starter pinion gear`):** الترس المحشور/القافش يوقف الدوران أو يعض مع خبطة معدنية ولا يدور بسلاسة «في الهواء»؛ الأدق لعدم التعشيق هو فشل السولينويد بدفع الشوكة أو انزلاق كلتش البندكس!
- **دليل الاستعجال (`soon`):** عطل تشغيل يمنع الدوارة وقد يتطور لعدم إقلاع تام، دون خطر أثناء السير — `soon` سليم.
- **نطاق السيارة:** محركات الاحتراق الداخلي بمارش ترس بندكس وفولان.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **ملاحظة في `#2`:** وصف `jammed starter pinion gear` لا ينسجم مع «الدوران السريع بصوت أزيز ناعم في الهوا»؛ الأولى استبداله بـ`broken starter drive fork / failing solenoid engagement`.

### 13. `diag_scen_020` (`ignition_starting` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/ignition_coils.htm`](https://www.aa1car.com/library/ignition_coils.htm) (`HTTP 200`) — *IGNITION COIL DIAGNOSIS* و*HOW TO REPLACE AN IGNITION COIL*:
  - *"single coil failure will only affect one cylinder... P030X misfire code"* + *"moisture contamination that causes corrosion is the number one cause of coil failure"* + *"spark flashover caused by moisture"*.
- **دليل أولوية السبب:** التفتفة المرتبطة بالرطوبة والمطر في **سلندر واحد** رغم البوجيهات الجديدة والتحسن مع السخونة والجفاف تدل على تسرب شرارة خارجي بالرطوبة عبر شق بوتة الموبينة (`#1`) أو أسلاك البوجيهات (`#2` إن وجدت) أو فيشة الـCOP (`#3`).
- **دليل الاستعجال (`soon`):** تفتفة أسطوانة مستمرة تمرر وقودًا غير محترق لعلبة البيئة وقد تتلف المحول الحفاز (`misfire.htm`) — `soon` سليم.
- **نطاق السيارة:** سيارات إشعال `COP` أو `DIS/Distributor` بأسلاك (`#2 damaged spark plug wires` يقتصر على الطرازات غير الـ`COP`، بينما `#1/#3` في `COP`).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف، فقط الإشارة لقيد `COP` vs `plug wires` في `#2`.

### 14. `diag_scen_021` (`engine` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/vacleak.htm`](https://www.aa1car.com/library/vacleak.htm) (`HTTP 200`) — *Symptoms of an Engine Vacuum Leak*:
  - *"vacuum leaks... have the most noticeable effect at idle. At part and full throttle, there is so much air entering the engine that a little extra air from a vacuum leak has a negligible effect."* + *"throttle body and intake manifold... PCV or vacuum hoses."*
- **دليل أولوية السبب:** تذبذب السلانسيه صعودًا وهبوطًا عند الإشارة ونعومة تامة عند السير السريع هو النمط المميز لـ`intake vacuum leak` (`#1`)، يليه اتساخ دائرة السلانسيه/الثروتل (`#2`)، ثم تشقق ليّ أو صمام `PCV` (`#3`).
- **دليل الاستعجال (`soon`):** لا يوقف القيادة على السريع، لكنه يخلط نسبة الهواء والوقود (`lean misfire`) وقد يطفي الموتور في الإشارة — `soon` سليم.
- **نطاق السيارة:** محركات البنزين ذات الخانق (`throttle body`) وتفريغ مشعب السحب (لا ينطبق على الديزل لغياب الفاكيوم).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 15. `diag_scen_022` (`engine` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/problem_engine_smoke.htm`](https://www.aa1car.com/library/problem_engine_smoke.htm) (`HTTP 200`) — *BLUE EXHAUST SMOKE* و*NOTE*:
  - *"BLUE EXHAUST SMOKE: ...worn valve guide seals or guides, or it may be worn or broken piston rings..."*
- **دليل أولوية السبب:** نفخة زرقاء عابرة عند التشغيل بعد ركنة الليل واختفاؤها طوال السير مع نقص زيت طفيف تعكس تسلل الزيت عبر جلود الصبابات (`#1 valve stem seals`) أثناء السكون.
- **دليل الاستعجال (`soon`):** نفخة خفيفة صباحية بدون نقص زيت خطير لا توجب الوقف الفوري ما دام مستوى الزيت يُراقب ولا تنخفض لمبة الضغط (`DO NOT let the engine oil level get too low`)، وإنما فحص قريب قبل تلوث علبة البيئة — `soon` سليم.
- **نطاق السيارة:** محركات الاحتراق الداخلي (4 أشواط).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **ملاحظة مصدر:** الصفحة تذكر `#1 valve stem seals` وتذم الشنبر المكسور (`wrong_causes`)، لكنها **لا تذكر** `#2 clogged oil drainback passages` ولا `#3 PCV system oil draw` نصًا (هما سببان تقنيان صحيحان من خارج المقال).

### 16. `diag_scen_023` (`engine` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/misfire.htm`](https://www.aa1car.com/library/misfire.htm) (`HTTP 200`) — *CYLINDER MISFIRE CODES* و*MISFIRE DIAGNOSIS WITH A SCAN TOOL*:
  - يثبت أن كود `P0302` يعني سلندر 2 و`P0304` سلندر 4، وأن انتقال الكود بتبديل قطعة الإشعال (`coil-on-plug`) يحسم الخلل في الموبينة/بوتتها لا الكبس ولا الرشاش.
- **دليل أولوية السبب:** انتقال العطل بالملامسة التبديلية من `P0302` إلى `P0304` يثبت بنسبة قاطعة أن الجزء المنقول (الموبينة وبوتتها) هو المسبب، وينفي كبس السلندر والرشاش الثابتين في مكانهما.
- **دليل الاستعجال (`soon`):** تفتفة محرك واضحة ورعشة؛ تستلزم إصلاحًا سريعًا حتى لا يتلف الحفاز وتزيد الانبعاثات (`emissions... fail`, `flash while misfiring`) — `soon` سليم.
- **نطاق السيارة:** محركات `Coil-on-Plug (COP)` التي بها موبينة مستقلة لكل سلندر.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** ملاحظة صياغة طفيفة: `#1 faulty ignition coil` و`#3 worn coil internal winding` متداخلان، لكن كقائمة أجزاء إنجليزية للمتوقع فالأول والتاني أدقّان والثالث تفسير داخلي للأول.

### 17. `diag_scen_024` (`engine` · `routine`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/saturn_vibration_engine_mount.htm`](https://www.aa1car.com/library/saturn_vibration_engine_mount.htm) (`HTTP 200`) — يخص `Saturn 1.9L 1992-2002` واهتزاز السلانسيه/45–60 mph فقط، دون عرض التبديل بين `D/R` و`N`.
- **المرجع العام الأفضل بالملف نفسه لـAA1Car:** [`https://www.aa1car.com/library/vibrations.htm`](https://www.aa1car.com/library/vibrations.htm) (*VIBRATIONS THAT CHANGE WITH ENGINE SPEED OR RPM*):
  - *"vibration that comes and goes with changing engine speed can be due to a broken or collapsed motor mount... clunk or shudder... when the transmission is put into gear... Transverse-mounted engines roll quite a bit... rubber bushings deteriorate."*
- **دليل أولوية السبب:** نعومة المحرك وسحبه الممتاز + اختفاء الاهتزاز عند تحييد عزم الحمل على `N` يستبعد التفتفة وترصيص الكاوتش (تظل ساكنة)، ويثبت نقل الاهتزاز عبر كراسي الموتور/الفتيس الهيدروليكية والمطاطية المتهالكة.
- **دليل الاستعجال (`routine`):** المحرك يعمل وسحبه سليم والاهتزاز راحة/نقل ضوضاء أولًا ما لم يكن الكرسي مكسورًا بالكامل يشد الخراطيم — `routine` سليم.
- **نطاق السيارة:** سيارات الفتيس الأوتوماتيك (تضع حمل التورك كونفرتر عند `D/R` والمحرك متوقف على الفرامل).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **ملاحظة مرجع:** `saturn_vibration_engine_mount.htm` ضيق الطراز؛ يستبدل مستقبلًا بـ`vibrations.htm`.

### 18. `diag_scen_025` (`engine` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/spark_knock.htm`](https://www.aa1car.com/library/spark_knock.htm) (`HTTP 200`) — *H1* و*WHAT CAUSES OF SPARK KNOCK*:
  - *"Spark Knock is a knocking, rattling or pinging noise... when the engine is accelerating or is working hard under load... (1) EGR valve... (2) A bad knock sensor... (3) Excessive carbon buildup... (5) Low octane gas."*
- **دليل أولوية السبب:** التصفيق المعدني فقط عند السخونة والحمل/التجاوز واختفاؤه في السلانسيه يتطابق مع `Detonation` (`low octane fuel` #1، `carbon buildup` #2، `knock sensor / EGR` #3).
- **دليل الاستعجال (`soon`):** المصدر ينص صراحة: *"Detonation is very bad for your engine because over a long period of time it may cause the head gasket to fail, the rings to break, piston lands to crack and/or rod bearing damage"* — يستوجب معالجة قريبة (`soon`) مع تجنب الحمل الشديد.
- **نطاق السيارة:** محركات الإشعال بالشرارة (بنزين) خاصة ذات نسبة الانضغاط المرتفعة أو التيربو أو في جو حار.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 19. `diag_scen_026` (`transmission` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/transmission_slipping.htm`](https://www.aa1car.com/library/transmission_slipping.htm) (`HTTP 200`) — **مرجع خاطئ للشكوى!** عنوانه ومحتواه الكامل هو **`Automatic Transmission Slipping`** (`ATF fluid`, `torque converter`, `valve body`) ولا يذكر كلمة واحدة عن اسطوانة الدبرياج المانيوال أو الديسك أو تليين الدبرياج الهيدروليكي!
- **دليل أولوية السبب (فنيًا):** ارتفاع الـ`RPM` فوق 4000 على الغيارات العالية (3 و4) مع بطء تسارع ورائحة احتراق (`clutch smell`) وعمل المحرك بسلاسة على السلانسيه هو العرض الكلاسيكي لتفويت اسطوانة الدبرياج (`worn clutch friction disc`) ثم ضعف ريش الديسك (`pressure plate`) أو تسرب زيت/عدم رجوع الدبرياج الهيدروليكي.
- **دليل الاستعجال (`soon`):** السيارة على وشك فقدان نقل الحركة تمامًا في المطلع مع خطر احتراق الفولان — `soon` سليم (وقد يصل لـ`stop_now` إذا اشتدت رائحة الشياط وارتفع الدخان).
- **نطاق السيارة:** **فتيس مانيوال فقط** (يستحيل انطباقه على أوتوماتيك `TCC` أو `CVT` كما في الرابط المسجّل!).
- **حقوق الاستخدام:** الرابط المسجّل غير مطابق للنطاق؛ يلزم استبداله بمرجع دبرياج مانيوال موثوق.
- **أي خلاف:** **خلاف مرجع حرج:** `transmission_slipping.htm` لا يدعم أيًا من الأسباب الثلاثة للفتيس المانيوال؛ يجب عزله وتغيير `source_url`.

### 20. `diag_scen_027` (`transmission` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/transmission_slipping.htm`](https://www.aa1car.com/library/transmission_slipping.htm) (`HTTP 200`) — يذكر فقط فحص `torque converter clutch (TCC)` بسكان تول في سطر 1936؛ الوصف الأدق لـ`shudder` يظهر في [`vibrations.htm`](https://www.aa1car.com/library/vibrations.htm) (سطر 2104):
  - *"A shudder that comes and goes with changing vehicle speed can sometimes be traced to a lockup torque converter that is engaging and disengaging. Such problems may be caused by a bad vehicle speed sensor, MAP sensor, engine computer or TCC solenoid."*
- **دليل أولوية السبب:** الاهتزاز الشبيه بمطبات التحذير على سرعة 70–85 عند تثبيت خفيف للبنزين واختفاؤه **في نفس الثانية** بمجرد لمس الفرامل أو رفع القدم يطابق ارتجاف كلتش محول العزم (`TCC shudder`) حيث يفك مفتاح الفرامل قفل المحول فورًا — مما ينفي الترصيص واعوجاج الطنابير.
- **دليل الاستعجال (`soon`):** التآكل المستمر في بطانة قفل محول العزم يلوث زيت الفتيس بالكامل وقد يتطلب توضيب المحول/الفتيس إذا أُهمل — `soon` سليم.
- **نطاق السيارة:** فتيس أوتوماتيك تقليدي بمحوّل عزم ذي قفل (`lock-up TCC`)؛ لا ينطبق على المانيوال ولا القابض الجاف `dry DCT`.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **ملاحظة مصدر:** الرابط الأفضل للوصف هو `vibrations.htm`؛ كما أن قاعدة *"فصل القفل عند لمس الفرامل"* ليست مكتوبة في أي من الصفحتين وتعتمد على المنطق التشخيصي العام للـTCC.

### 21. `diag_scen_028` (`transmission` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/transmission_slipping.htm`](https://www.aa1car.com/library/transmission_slipping.htm) (`HTTP 200`) — *Transmission Slipping Caused By Low Fluid Level* و*Low Fluid Pressure*:
  - *"If the fluid level in your transmission is low, the transmission may hesitate for a few seconds before engaging when you first put it into Drive or Reverse."* + *"worn pump... valve body... plugged transmission filter."*
- **دليل أولوية السبب:** تأخر تعشيق `D` لـ3 ثوانٍ في البرد وتحسنه النسبي عند التمدد الحراري للزيت مع ارتفاع الـ`RPM` بين النقلات يضع نقص مستوى زيت `ATF` أولًا (`#1` يتوسع قليلًا بالسخونة)، ثم تصلب سيلات/سولينويدات البودي فالف (`#2`)، ثم انسداد الفلتر (`#3`).
- **دليل الاستعجال (`soon`):** القيادة بزيت ناقص أو ضغط ضعيف تحرق كلتشات الفتيس بسرعة — `soon` سليم ومطلوب قبل تلف الفتيس.
- **نطاق السيارة:** ناقل حركة أوتوماتيك هيدروليكي تقليدي (`stepped AT`).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 22. `diag_scen_029` (`transmission` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/5_car_noises.htm`](https://www.aa1car.com/library/5_car_noises.htm) (`HTTP 200`) — **مرجع خاطئ تمامًا!** يحتوي فقط على 5 أصوات (بلية عجل، تيل فرامل، تنفيس حرارة، طقطقة صبابات، تسريب شكمان) ولا يذكر الفتيس المانيوال أو السنكرونايزر أو اسطوانة الدبرياج إطلاقًا!
- **دليل أولوية السبب (**خلاف ترتيب فني مهم**):** خربشة الترس الثالث **مع** المارشدير معًا (بينما التروس 1 و2 و4 و5 سليمة) تستحق وقفة: ترس **المارشدير (`Reverse`) في أغلب سيارات المانيوال بلا حلقة سنكرونايزر أصلًا**، وتكرار خربشته مع التالت يلمح بقوة إما إلى **عدم فصل كامل للدبرياج** (`#2 failing clutch hydraulic slave/master cylinder` يظهر أولًا بالمارشدير وبأضعف سنكرونايزر كالتالت!) أو لتآكل مزدوج، لذا قد ينافس `#2` الصدارة بقوة أمام `#1 worn transmission synchronizer ring`!
- **دليل الاستعجال (`soon`):** التبديل القسري مع الخربشة يكسر أسنان التروس وحلقة المزامن — `soon` سليم (ولا يتطلب توقفًا طارئًا إذا دخل الترس ببطء وبدون انغلاق).
- **نطاق السيارة:** ناقل حركة يدوي (`manual transmission`) بدبرياج هيدروليكي (ملاحظة: بعض المانيوال بكابل لا تحتوي `slave/master cylinder`).
- **حقوق الاستخدام:** المرجع المسجّل غير صالح إثباتيًا.
- **أي خلاف:** **خلاف مرجع حرج + ملاحظة ترتيب `#1/#2`:** يجب استبدال `5_car_noises.htm` بمرجع مانيوال وسنكرونايزر معتمد ومراجعة أسبقية عدم فصل الدبرياج عند اقتران التالت والمارشدير.

### 23. `diag_scen_030` (`transmission` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/vibrations.htm`](https://www.aa1car.com/library/vibrations.htm) (`HTTP 200`) — *ACCELERATION/COAST VIBRATIONS & NOISE*:
  - *"Excessive backlash in the differential gears, or worn bearings or gears in the transmission or transaxle will typically make a whining noise that's loudest during deceleration... check the lube levels in the differential, transmission or transaxle."*
- **دليل أولوية السبب:** اختفاء الونة تمامًا فور فصل القير إلى `N` مع استمرار العجل بالدوران بنفس السرعة يفصل حتمًا بين ضوضاء الحمل في الفتيس/الكرونة ونقص زيتهما (`#1..#3`) وبين بلي العجل والكاوتش المستمرين مع دوران العجل.
- **دليل الاستعجال (`soon`):** الونة تحت الحمل قد تنذر بنقص زيت الجيربوكس أو بداية تآكل بلي العمود الرئيسي مما قد يفضي لتلف التروس إذا استمر — `soon` سليم.
- **نطاق السيارة:** فتيس مانيوال أو جيربوكس/كرونة تقليدية (التموير على `N` أثناء السير أمانًا في المانيوال أكثر منه في بعض الأوتوماتيك الحديث).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** ملاحظة طفيفة: المرجع يذكر أن صوت تروس الكرونة قد يعلو عند ترك البنزين (`deceleration`) بينما الشكوى تصف الصوت تحت الدوس (`drive-side gear whine`) — والآلية واحدة في التفريق بفصل `N`.

### 24. `diag_scen_031` (`fuel` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/evap_system.htm`](https://www.aa1car.com/library/evap_system.htm) (`HTTP 200`) — *EVAP SYSTEM COMPONENTS*:
  - يصف `purge control or vent solenoid` و`charcoal canister` ومشاكل `vent line`، لكنه **لا يذكر عرض «غلبة الدوارة والتبطيل لحظة الخروج من البنزينة بعد التفويل ثم التعافي» نصًا**.
- **دليل أولوية السبب:** اقتران المشكلة حصرًا بـ«أول ما أمون بنزين» ثم اختفاؤها طول التانك هو العلامة الكلاسيكية لانفتاح `EVAP purge valve` دائمًا (`#1` — يدفع بخار التانك المضغوط بالبنزين داخل المانيفولد فيغرق الموتور عند الدوارة)، ثم تشبع الفحم (`#2`) أو تعطل بلف التهوية (`#3`).
- **دليل الاستعجال (`soon`):** تعطل مؤقت بعد التموين قد يبطل المحرك عند مغادرة المحطة ثم يستقر — `soon` سليم.
- **نطاق السيارة:** سيارات البنزين بنظام تحكم أبخرة الوقود `EVAP` (`OBD-II` 1996+).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **فجوة نصية في المرجع:** المرجع يثبت وظيفة المكونات دون النص على عرض *ما بعد التفويل مباشرة*.

### 25. `diag_scen_032` (`fuel` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/fuel_filters.htm`](https://www.aa1car.com/library/fuel_filters.htm) (`HTTP 200`) — *FUEL FILTER MEDIA*:
  - *"Eventually the filter media becomes clogged with debris, which creates a restriction... can cause major driveability problems (such as hard starting, lack of high speed power and/or stalling)."* (ومع `fuel_pump_diagnose.htm`: *"pump that can deliver adequate pressure but not enough volume may allow the engine to start and idle normally, but it will starve the engine for fuel... under load, accelerating hard or cruising at highway speeds."*).
- **دليل أولوية السبب:** استقرار السلانسيه والتشغيل ثم الاختناق الفوري فقط عند التجاوز والمطلع (`high-load fuel volume starvation`) يطابق انسداد فلتر البنزين (`#1`) أو ضعف تدفق الطرمبة (`#2`) أو سدد المصفاة الداخلية (`#3`).
- **دليل الاستعجال (`soon`):** فقدان العزم المفاجئ أثناء التجاوز أو صعود كوبري سريع خطير في المناورات وإن كانت السيارة تسير في العادي — `soon` سليم.
- **نطاق السيارة:** سيارات الحقن أو الكربراتير ذات فلتر بنزين قابل للسدد (بعض السيارات الحديثة `returnless` يقع فلترها مدى الحياة داخل التانك، فيتقارب `#1` و`#3`).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف جوهري.

### 26. `diag_scen_033` (`fuel` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/fuel_pump_diagnose.htm`](https://www.aa1car.com/library/fuel_pump_diagnose.htm) (`HTTP 200`) — *Residual Fuel Pressure Test*:
  - *"If pressure drops quickly, the vehicle may have a leaky fuel line, a leaky fuel pump check valve, a leaky fuel pressure regulator or one or more leaky fuel injectors. Low residual fuel pressure can cause hard starting..."*
- **دليل أولوية السبب:** طول الدوارة بعد ركنة ساعات مقابل التشغيل الفوري بعد ثوانٍ والتحسن بفتح الكونتاكت مرتين (`priming fuel rail`) يثبت هروب الضغط المتبقي بالمسطرة عبر بلف عدم الرجوع بالطرمبة (`#1`) أو منظم الضغط (`#2`) أو تقطير رشاش (`#3`).
- **دليل الاستعجال (`soon`):** عطل تشغيل وتأخير دوارة (أو تطور متدرج للطرمبة أو غسل أسطوانة عند تقطير رشاش) دون عطل طريق مفاجئ — `soon` سليم.
- **نطاق السيارة:** محركات الحقن الإلكتروني التي تعتمد على بقاء ضغط المسطرة بعد الإطفاء.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 27. `diag_scen_037` (`exhaust` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/o2sensor.htm`](https://www.aa1car.com/library/o2sensor.htm) (`HTTP 200`) — **مرجع خاطئ للشكوى!** يتحدث فقط عن حساس الأكسجين وفحصه، ولا يذكر شرخ فرن الشكمان أو الجوان أو انغلاق الشرخ بالتمدد الحراري بعد 3 دقائق!
- **المراجع الفعلية الصحيحة:** [`https://www.aa1car.com/library/2004/bf110438.htm`](https://www.aa1car.com/library/2004/bf110438.htm) (`How to Inspect Your Exhaust System`: *"exhaust manifold gasket... thermal expansion and contraction... cracking... intermittent hiss or popping noise... path for carbon monoxide to enter the passenger compartment through the cowl vent"*) + [`https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB`](https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB) (ص `342`, `717` لتحذير تسرب العادم وCO).
- **دليل أولوية السبب:** تكتكة معدنية أمامية سريعة في البرد مع ريحة عادم خفيفة تهدأ بتمدد المعدن خلال 2–3 دقائق تطابق شرخ فرن الشكمان (`#1`)، تلف جوان الفرن (`#2`)، أو كسر مسمار/جاويط الفرن (`#3`).
- **دليل الاستعجال (`soon` مع تحفظ CO):** لأن تسرب فرن الشكمان قريب مباشرة من فتحة سحب هواء الكابينة (`cowl vent`) كما يحذر `bf110438.htm` صراحةً، يظل `soon` مقبولًا فقط عند سماع الصوت خارجيًا **أما إذا دخلت رائحة العادم للمقصورة فيجب أن يرتفع التحذير إلى فتح النوافذ و`stop_now`/فحص فوري**.
- **نطاق السيارة:** محركات الاحتراق الداخلي ذات مشعب عادم (فرن) من الحديد الزهر أو الاستانلس.
- **حقوق الاستخدام:** المرجع المسجّل خاطئ؛ يُستبدل بـ`Kia PDF ص 342/717` + `bf110438.htm` للبحث.
- **أي خلاف:** **خلاف مرجع حرج (`o2sensor.htm` لا صلة له) + تحفظ تحذير CO لدرجة الاستعجال.**

### 28. `diag_scen_038` (`exhaust` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/o2sensor.htm`](https://www.aa1car.com/library/o2sensor.htm) (`HTTP 200`) — *O2 SENSORS AND OBD II* و*OXYGEN SENSOR DIAGNOSIS*:
  - يشرح مقارنة الحساس الأمامي والخلفي لإضاءة `P0420` (عجز الحفاز)، **لكنه لا ينص تحديدًا على أثر «التنفيس قبل الحساس التاني» في كود `P0420`**.
- **دليل أولوية السبب:** وجود تنفيس مسموع قرب الحساس الثاني مع سحب ممتاز ونظافة التجميع على السريع يرجّح تسرب عادم (يسحب أكسجينًا خارجيًا فيظن الحساس التاني أن الحفاز لا يخزن الأكسجين -> `P0420` كاذب!) كسبب `#1` قبل استبدال الحفاز (`#2`) أو الحساس الخلفي (`#3`). (ملاحظة دقيقة: يجب أن يكون التنفيس **قبل** أو عند الحساس التاني تحديدًا لا بعده!)
- **دليل الاستعجال (`soon`):** سحب طبيعي ولا يوجد احمرار/اختناق للعلبة، لكن تسرب العادم تحت المنتصف يرفع الانبعاثات ويحمل خطر تسرب CO إذا تسلل للأرضية — `soon` سليم.
- **نطاق السيارة:** سيارات بنزين `OBD-II` (1996+) ذات حساس أكسجين خلفي بعد الحفاز.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **فجوة مصدر:** `o2sensor.htm` لا يفصّل كيف يسبّب تسريب العادم أمام الحساس التاني كود `P0420` كاذبًا (مع الإحالة في نفس الصفحة إلى رابط آخر هو *Troubleshooting a P0420 Catalyst Code*).

### 29. `diag_scen_041` (`ac_heating` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/ac_no_cooling.htm`](https://www.aa1car.com/library/ac_no_cooling.htm) (`HTTP 200`) — يفحص الكمبريسور والضغوط والفريون عمومًا **ولكنه لا يذكر عطل مروحة المكثف/السربنتينة أو انسدادها عند الوقوف مقابل السرعة 80**!
- **المرجع المكمّل المباشر:** [`https://www.aa1car.com/library/electric_cooling_fan.htm`](https://www.aa1car.com/library/electric_cooling_fan.htm) (سطور 290, 297–298): *"can cause... poor cooling performance from the air conditioner... The fan also comes on when the A/C is turned on to provide additional airflow through the condenser... above 30 mph."*
- **دليل أولوية السبب:** التبريد الممتاز على 80 كم/س (تدفق هواء سريع) وضَعفه بالوقوف بالزحمة يثبت صلاحية الكمبريسور والدائرة، ويضع ضعف airflow المكثف (`#1 fan`, `#2 blocked condenser fins`) أولًا. (ملاحظة `#3`: *نقص الفريون* يقلل التبريد دائمًا أو يفصل القاطع ولا يتوقف أثره كليًا بفتح الطريق على 80 مثل ضعف المروحة/الريلاي).
- **دليل الاستعجال (`soon`):** عند توقف مروحة المكثف/الرادياتير يرتفع ضغط الفريون جدًا وقد ترتفع حرارة المحرك نفسه بالزحمة — لذا `soon` سليم (وليس `routine`!).
- **نطاق السيارة:** مكيفات السيارات التي تعتمد على مروحة رادياتير/مكثف كهربائية أو كلتش بالوقوف.
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **فجوة مصدر:** `ac_no_cooling.htm` لا يذكر مشكلة السربنتينة/المروحة في الزحمة (`electric_cooling_fan.htm` هو الدليل الصريح) + تحفظ على إدراج `low refrigerant charge` مع `#3`.

### 30. `diag_scen_042` (`ac_heating` · `routine`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/cabin_air_filter.htm`](https://www.aa1car.com/library/cabin_air_filter.htm) (`HTTP 200`) — *How to Replace Your Cabin Air Filter*:
  - نص مصور بالصفحة: *"This is what a really dirty cabin air filter looks like... The filter was so dirty that it was obstructing airflow through the heater and A/C."*
- **دليل أولوية السبب:** برودة الهواء الشديدة (إثبات كفاءة دائرة الفريون والكمبريسور) مع كتمة شديدة لاندفاع الهواء حتى على أعلى سرعة (4) وصوت بلاور مكتوم بالتابلوه يضع فلتر التكييف المسدود (`#1`) بالصدارة قبل تجمد الثلاجة (`#2`) أو انسداد المجرى/البوابات (`#3`).
- **دليل الاستعجال (`routine`):** لا يهدد سلامة السير؛ قد يجهد البلاور أو يضعف مزيل الرطوبة قليلًا فقط — `routine` سليم.
- **نطاق السيارة:** سيارات مزودة بفلتر كابينة (`cabin air filter` — قرابة 80% من السيارات الحديثة كما يذكر المرجع؛ بعض الموديلات قبل 2000 قد تخلو منه).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 31. `diag_scen_043` (`ac_heating` · `routine`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/ac_no_cooling.htm`](https://www.aa1car.com/library/ac_no_cooling.htm) (`HTTP 200`) — **لا يشرح ظاهرة التجمد المتقطع بعد 30 دقيقة!**
- **المرجع الصحيح في AA1Car:** [`https://www.aa1car.com/library/ac98.htm`](https://www.aa1car.com/library/ac98.htm) (*AIR CONDITIONER PROBLEM: INTERMITTENT COOLING*, سطر 159 و171):
  - *"An A/C system that blows cold air for awhile then warm air is probably freezing up. This can be caused by air and moisture in the system that allows ice to form..."* و*"A bad temperature sensor (an... evaporator temperature sensor...)."*
- **دليل أولوية السبب:** التبريد الممتاز أول 10 دقائق ثم انقطاع التدفق بعد 30 دقيقة وعودته بمجرد فصل A/C لـ5 دقائق (ذوبان الجليد!) يثبت تثلج الثلاجة (`evaporator icing`) عبر ثرموستات/ثيرمستور الثلاجة (`#1`) أو رطوبة بدائرة الفريون (`#3`). **ملاحظة `#2` (`clogged or stuck AC expansion valve`):** لو كان صمام التمدد مسدودًا لضعف التبريد دائمًا من الدقيقة الأولى لا بعد 30 دقيقة (إلا لو كان عالقًا *مفتوحًا* فيُغرق الثلاجة وتتجمد، والتسمية العامة `clogged` توحي بالعكس).
- **دليل الاستعجال (`routine`):** مشكلة راحة/تبريد وتكوين جليد على الثلاجة دون خطر أمان فوري — `routine` سليم.
- **نطاق السيارة:** أنظمة التكييف ذات صمام تمدد/أوريفيس وحساس ثلاجة (`evaporator thermistor/cycling switch`).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **خلاف مرجع + صياغة `#2`:** يجب تبديل `ac_no_cooling.htm` إلى `ac98.htm` وتوضيح أن صمام التمدد لا يسبب التثلج إذا كان مسدودًا مغلقًا.

### 32. `diag_scen_044` (`ac_heating` · `routine`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/ac98.htm`](https://www.aa1car.com/library/ac98.htm) (`HTTP 200`) — **لا يذكر مقاومة سرعات البلاور (`blower motor resistor`) ولا اختفاء السرعات 1–3 مع عمل 4 نهائيًا!**
- **دليل أولوية السبب (فنيًا):** في سيارات التحكم اليدوي بالسرعات 1–4، تمر السرعات الدنيا عبر مقاومات خفض الجهد بينما تمر السرعة القصوى (4) مباشرة بـ12V عبر ريلاي/مفتاح — لذا توقف 1–3 وعمل 4 بقوتها يحصر العطل في `blower resistor pack` (`#1`), `burned resistor connector` (`#2`), وارتفاع أمبير موتور البلاور العجوز كسبب حرق المقاومة (`#3`).
- **دليل الاستعجال (`routine`):** السرعة 4 ما زالت تعمل ولا يوجد تلف حرج فوري — `routine` سليم (مع التنبه في `#2` لعدم ذوبان الفيشة إذا شغّلت باستمرار).
- **نطاق السيارة:** السيارات ذات مفاتيح مروحة المقصورة متعددة السرعات بمقاومة (`manual HVAC`)؛ لا ينطبق على الأنظمة الإلكترونية المتغيرة `PWM / Blower Control Module` في التكييف الأوتوماتيكي الكامل.
- **حقوق الاستخدام:** المرجع المسجّل لا يدعم السبب.
- **أي خلاف:** **خلاف مرجع حرج:** `ac98.htm` خالٍ من ذكر مقاومة مروحة التكييف؛ يلزم ربطه بمرجع كهرباء تكييف داخلي (`blower motor resistor`).

### 33. `diag_scen_045` (`ac_heating` · `routine`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/coolant_recovery_systems.htm`](https://www.aa1car.com/library/coolant_recovery_systems.htm) (`HTTP 200`) — *Changing Coolant* (سطر 832):
  - *"If the trapped air is not removed, it may block the flow of coolant through the heater core resulting in no heat output from the heater."*
- **دليل أولوية السبب (**خلاف `#3`**):** أن يكون **أحد خرطومي الدفاية ساخنًا نار والآخر دافئًا/باردًا** يثبت أن المياه الساخنة *لا تمر* خلال ريدياتير الدفاية (`heater core`) — وهذا يثبت سدد السربنتينة (`#1`) أو جيب هواء محبوس بها (`#2`). **خلاف `#3 stuck blend door actuator`:** لو كانت بوابة الهواء عالقة على البارد لكان كلا خرطومي الدفاية ساخنين بتدفق طبيعي (لا فرق حرارة حاد بين الداخل والخارج)!
- **دليل الاستعجال (`routine`):** حرارة الموتور بالمنتصف الطبيعي (دون غليان) والمشكلة نقص تدفئة الصالون فقط — `routine` سليم.
- **نطاق السيارة:** سيارات ذات دفاية مقصورة بمياه المحرك (وليست سخانات كهربائية `PTC` خالصة بالسيارات الكهربائية).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** **خلاف في `#3` (`stuck blend door actuator`)** لأن فرق الحرارة الكبير بين الخرطومين يستبعد بوابة الهواء ويرجّح الانسداد أو الهواء المحبوس أو صمام التحكم بالماء.

### 34. `diag_scen_046` (`suspension` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/cvjoint1.htm`](https://www.aa1car.com/library/cvjoint1.htm) (`HTTP 200`) — *CV JOINT WEAR* و*CV JOINT LUBRICATION* (مؤكَّد أيضًا في `5_car_noises.htm` سطر 22):
  - *"Play between the balls and cage windows can produce a popping or clicking sound when the joint is operated at an angle (as when turning a corner)... outer CV joints almost always wear out long before the inner ones."* + *"torn CV joint boot... loss of grease... quickly ruin the joint."*
- **دليل أولوية السبب:** الصمت في الخط المستقيم والطقطقة الإيقاعية عند كسر الطارة للآخر بالذات يشخص الكوبلن الخارجي (`#1 outer CV joint`) وتلف جلدة الكوبلن وتسرب الشحم (`#2`) ثم الكوبلن/العكس (`#3`).
- **دليل الاستعجال (`soon`):** الكوبلن المفوت يتآكل بسرعة وقد ينكسر مع عزم دوران فجائي فيفقد السيارة الدفع — `soon` سليم.
- **نطاق السيارة:** الدفع الأمامي (`FWD`) أو الدفع الرباعي/الكلي (`AWD`) ذو العكوس الأمامية بمفاصل `CV` (لا ينطبق على الدفع الخلفي التقليدي بمحور أمامي صلب بلا عكوس).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** تداخل صياغة طفيف بين `#1 outer CV joint` و`#3 damaged front half-shaft` لأن العكس يحوي الكوبلن الخارجي.

### 35. `diag_scen_047` (`suspension` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/strut_suspensions.htm`](https://www.aa1car.com/library/strut_suspensions.htm) (`HTTP 200`) — *Strut Diagnosis*:
  - *"A weak strut will produce the same symptoms as a weak shock absorber: a bouncy ride (especially after hitting bumps and potholes), excessive body sway and roll when cornering... nose dive when braking hard... bounce test... continues to bounce, the struts are weak."*
- **دليل أولوية السبب:** ارتداد السيارة 3–4 مرات بعد مطب واحد + غطس المقدمة بالفرملة + العوم على السريع يعود لتلف مخمدات الصدمات (`#1 shocks/struts`, `#2 leaking dampers`) لأن السوستة بدون إخماد زيت تتأرجح بحرية. (ملاحظة طفيفة: `#3 worn strut mounts` يسبب خبطة علوية أو ثقل لف، وليس تكرار التماوج والغطس).
- **دليل الاستعجال (`soon`):** إطالة مسافة التوقف وفقدان تماسك الإطارات على المطبات السريعة يرفعان خطر الحوادث — `soon` سليم.
- **نطاق السيارة:** جميع السيارات (سواء `MacPherson strut` أو مساعدين منفصلين مع سوستة).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف جوهري سوى ثانوية `#3 strut mounts` مقارنة بتلف المساعدين نفسهم.

### 36. `diag_scen_048` (`suspension` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.aa1car.com/library/5_car_noises.htm`](https://www.aa1car.com/library/5_car_noises.htm) (`HTTP 200`) — **مرجع خاطئ للشكوى!** لا يذكر مسامير التوازن (`sway bar end links`) أو كاوتشات عمود التوازن (`sway bar bushings`) ولا كاوتشات المقصات (`control arm bushings`) بتاتًا! (يوجد ذكر عابر فقط في `vibrations.htm` سطر 2101: *"control arm bushings, ball joints, sway bar mounts"*).
- **دليل أولوية السبب (فنيًا):** الخبطة/التزييق فقط عند صعود مطب بعجلة واحدة مائلًا (حيث يلتوي عمود التوازن بين العجلتين) مع هدوئها على المطب المستقيم (حيث تتحرك العجلتان معًا فلا يلتوي عمود التوازن) هو أدق نمط تفريقي لـ`sway bar end links` (`#1`) ثم `sway bar bushings` (`#2`) ثم `control arm bushings` (`#3`).
- **دليل الاستعجال (`soon`):** لا يوقف القيادة فورًا لكنه يضعف تماسك المنعطفات وقد ينفصل مسمار التوازن أو يتفاقم تلف الجلب — `soon` سليم.
- **نطاق السيارة:** السيارات المزودة بعمود توازن أمامي (`stabilizer / anti-roll bar`).
- **حقوق الاستخدام:** الرابط المسجّل لا يدعم الأسباب.
- **أي خلاف:** **خلاف مرجع حرج:** يجب استبدال `5_car_noises.htm` بمرجع يوثّق عمل `sway bar links / bushings`.

### 37. `diag_scen_049` (`suspension` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.tirerack.com/upgrade-garage/what-causes-vibrations-when-driving`](https://www.tirerack.com/upgrade-garage/what-causes-vibrations-when-driving) — **رابط غير متاح عمليًا! يرجع `HTTP 200` لكنه يعرض صفحة حظر Akamai (`We're sorry. This page is currently unavailable`) ولا يحوي أي نص فني قابل للقراءة!**
- **المرجع المفتوح المقروء البديل على AA1Car:** [`https://www.aa1car.com/library/2003/bf50360.htm`](https://www.aa1car.com/library/2003/bf50360.htm) (`HTTP 200` — *Wheel Bearing Hub Repair*): *"A classic symptom of a bad wheel bearing is noise... squeaks, chirps, squeals, moans, etc... A bearing failure can be dangerous because it may cause the wheel to separate from the vehicle and/or cause a loss of steering control!"*
- **دليل أولوية السبب:** تحققت الفيزياء بدقة: عند الانعطاف **يسارًا** («ألف شمال») ينتقل الحمل الجانبي للعجلة **اليمنى** فتشتد زنة الطائرة؛ وعند الانعطاف **يمينًا** يرتفع الحمل عن العجلة اليمنى فيختفي الصوت — فالعطل حتمًا في **بلية/صرة العجلة الأمامية اليمنى (`right-front wheel bearing / hub / race`)**، وبخلاف دوشة الكاوتش المتموج التي لا تندثر تمامًا بتبديل ميل المنعطف.
- **دليل الاستعجال (`soon` مع ميل للتحذير الشديد):** حسب `bf50360.htm` (سطر 273) تأخر تبديل بلية العجل قد يؤدي لانفصال العجلة أو تعطيل `ABS` — لذا على الأقل `soon` عاجل (ويُنصح بعدم السفر السريع عليها).
- **نطاق السيارة:** جميع السيارات ذات بلي عجل وصرة (`hub assembly` أو بلي مخروطي).
- **حقوق الاستخدام:** يجب استبدال رابط `TireRack` المحجوب بـ`bf50360.htm` (للبحث) أو مرجع مفتوح مماثل.
- **أي خلاف:** **خلاف مرجع حرج (`TireRack` محجوب بـAkamai).**

### 38. `diag_scen_053` (`steering` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/power_steering_fluid.htm`](https://www.aa1car.com/library/power_steering_fluid.htm) (`HTTP 200`) — *HOW TO CHECK POWER STEERING FLUID LEVEL* و*CONDITION OF THE POWER STEERING FLUID*:
  - *"If the level gets too low, air can be drawn into the pump, causing noise and/or a reduction in power steering assist... If the fluid appears foamy, it is aerated. This may be the result of the fluid level getting too low and pulling air into the pump, or it could be the result of a leaky shaft seal."*
- **دليل أولوية السبب:** وجود رغوة بيضاء (`aerated fluid`) في قربة الزيت مع عوي عند نهاية اللفة وتقل بالبرد ينفي الباور الكهربائي والزوايا ويدين نقص الزيت (`#1`) ثم شفط الهواء عبر ليّ السحب/الأورينج (`#2`) ثم تآكل الطرمبة (`#3`).
- **دليل الاستعجال (`soon`):** تشغيل الطرمبة مع هواء ونقص زيت يتلف طرمبة الباور سريعًا (`Starving the pump while it is running could damage the pump`, سطر 1533) وقد يفقد السائق مساعدة التوجيه — `soon` سليم.
- **نطاق السيارة:** **الباور الهيدروليكي (`Hydraulic Power Steering`) فقط**؛ مستثنى منه الباور الكهربائي `EPS` (لا قربة زيت) وكذلك يشار للالتزام بنوع الزيت الموصى به (`ATF / synthetic PSF`).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 39. `diag_scen_054` (`steering` · `soon`)
- **المصدر وموضع الدليل:** [`https://www.aa1car.com/library/steerpul.htm`](https://www.aa1car.com/library/steerpul.htm) (`HTTP 200`) — *WHAT CAUSES A STEERING PULL?*:
  - يشرح حرفيًا: *Uneven Camber Side-to-Side*, *Uneven Caster Side-to-Side*, *A Defective Tire or Ply Steer* (*"pull towards the side..."*), و*collapsed control arm bushing / bent strut*, مع تفريق `Brake Drag` (*"raise and spin... excessive heat"*).
- **دليل أولوية السبب:** ثبات ضغط الإطارات + برودة الطنابير + سحب مستمر لليمين بلا لمس فرامل + ثقل طبيعي للطارة يستبعد كاليبر الفرامل القافش والطرمبة، ويضع ضبط الزوايا (`camber/caster #1`) وسحب الكاوتش (`radial ply pull #2`) وأجزاء العفشة المنحنية (`#3`) بالترتيب.
- **دليل الاستعجال (`soon`):** يرهق السائق بالشد المستمر، يأكل الكاوتش، وقد يخفي ذراع مقص أو صرة منحنية من خبطة رصيف — `soon` سليم.
- **نطاق السيارة:** جميع السيارات (عدا الإشارة لوجود `camera lane-centering calibration` في الأنظمة الحديثة `ADAS` المذكور بسطر 1710).
- **حقوق الاستخدام:** ربط خارجي/بحث فقط (`AA1Car`).
- **أي خلاف:** لا يوجد خلاف.

### 40. `diag_scen_056` (`tires` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.tirerack.com/upgrade-garage/what-causes-vibrations-when-driving`](https://www.tirerack.com/upgrade-garage/what-causes-vibrations-when-driving) — **رابط غير متاح عمليًا (صفحة حظر Akamai)!**
- **المرجع المقروء البديل على AA1Car:** [`https://www.aa1car.com/library/wheel_balancing.htm`](https://www.aa1car.com/library/wheel_balancing.htm) و[`https://www.aa1car.com/library/vibrations.htm`](https://www.aa1car.com/library/vibrations.htm) (`HTTP 200`):
  - `vibrations.htm`: *"Nine out of ten times, speed-sensitive vibrations are due to an out-of-balance wheel... vibration or shake usually starts in at 45 to 50 mph... A back-and-forth shimmy in the steering wheel means one or both front wheels are dynamically imbalanced, or a rim is bent."*
  - `wheel_balancing.htm` (سطر 191 — ملاحظة دقيقة!): يشير إلى أن اختفاء الرجة كليًا فوق سرعة أعلى (مثل 125 كم/س بعد ذروة 95–110) قد يحدث أحيانًا عبر **رنين الترصيص/تفاوت صلابة الجنب (`Radial Force Variation`)** بينما الترصيص البسيط كثيرًا ما يزداد مع السرعة!
- **دليل أولوية السبب:** نعومة تحت 80 كم/س ورجة الطارة يمينًا وشمالًا في نافذة 95–110 مع نعومة الفرامل تمامًا تضع عدم ترصيص العجلتين الأماميتين (`#1`) وسقوط الرصاصة (`#2`) واعوجاج خفيف بالجنط/الكاوتش (`#3`) بالصدارة.
- **دليل الاستعجال (`soon`):** المرجع يطمئن أن الترصيص لا يسبب عطلًا مفاجئًا فوريًا، لكنه يتلف الكاوتش بـ`cupping wear` ويمزق الأذرع والمقصات ويُربك التوجيه على السريع — `soon` سليم.
- **نطاق السيارة:** جميع سيارات الركوب.
- **حقوق الاستخدام:** يجب استبدال رابط `TireRack` المحجوب بـ`wheel_balancing.htm` / `vibrations.htm` (للبحث).
- **أي خلاف:** **خلاف مرجع حرج (`TireRack` محجوب بـAkamai) + ملاحظة عن ذروة 95–110 و`RFV`.**

### 41. `diag_scen_057` (`tires` · `soon`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.tirerack.com/upgrade-garage/what-causes-uneven-tire-wear`](https://www.tirerack.com/upgrade-garage/what-causes-uneven-tire-wear) — **رابط غير متاح عمليًا (صفحة حظر Akamai)!**
- **المرجع المفتوح الموثوق البديل:** [`https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB`](https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB) PDF ص `654` (`Sec 8-62`, `HTTP 200`): *"WARNING - Tire underinflation: Severe underinflation... can lead to severe heat build-up, causing blowouts, tread separation... Underinflation also results in excessive wear..."* + [`https://www.aa1car.com/library/tire_wear.htm`](https://www.aa1car.com/library/tire_wear.htm) (*Underinflated Tires*, سطر 64: *"tread flexes more than usual"*).
- **دليل أولوية السبب:** تآكل الكتفين/الحرفين الخارجي والداخلي مع بقاء منتصف النقشة عاليًا وسلامة الزوايا هو نمط نقص ضغط الهواء المزمن (`underinflation`) بعكس زيادة الضغط (تمسح المنتصف) وخطأ الزوايا (يمسح طرفًا واحدًا غالبًا). (ملاحظة طفيفة: `#2 heavy front load` و`#3 failure to check cold pressure` متداخلة مع `#1` وليست أسبابًا مستقلة تمامًا في الصياغة، لكن المعنى سليم).
- **دليل الاستعجال (`soon`):** نقص الهواء المزمن يرفع حرارة الجوانب على السريع ويؤدي لانفجار الإطار حسب تحذير `Kia PDF ص 654` و`tirefail.htm` — `soon` سليم (بل عاجل فحص الضغط فورًا).
- **نطاق السيارة:** جميع الإطارات الهوائية للركوب.
- **حقوق الاستخدام:** يجب استبدال رابط `TireRack` المحجوب بدليل `Kia` (`ص 654`) + `tire_wear.htm`.
- **أي خلاف:** **خلاف مرجع حرج (`TireRack` محجوب بـAkamai).**

### 42. `diag_scen_058` (`tires` · `routine`)
- **المصدر وموضع الدليل المسجّل:** [`https://www.tirerack.com/upgrade-garage/what-causes-uneven-tire-wear`](https://www.tirerack.com/upgrade-garage/what-causes-uneven-tire-wear) — **رابط غير متاح عمليًا (صفحة حظر Akamai)!**
- **المرجع المفتوح الموثوق البديل:** [`https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB`](https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB) PDF ص `654` (`Sec 8-62`) وص `655` (`Sec 8-63`, `HTTP 200`):
  - ص `654`: *"Overinflation produces a harsh ride, excessive wear at the center of the tire tread, and a greater possibility of damage from road hazards."*
  - ص `655`: *"Warm tires normally exceed recommended cold tire pressures by 28 to 41 kPa (4 to 6 psi). Do not release air from warm tires..."* و*"Use a good quality gauge."*
- **دليل أولوية السبب:** تأكل شريط الوسط فقط مع خشونة ونطنطة هو نصيحة `Overinflation` حرفيًا (`Kia PDF ص 654`), ثم عطل عداد الهواء (`#2`) وضبط الضغط ساخنًا/خطأ القياس (`#3`).
- **دليل الاستعجال (`routine`):** ما لم يتجاوز الضغط الحد الأقصى على الجدار (`sidewall max`) فالمشكلة تآكل سريع في الوسط وخشونة ركوب وزيادة تأثر بالنقر (`road hazards`) — `routine` سليم.
- **نطاق السيارة:** جميع الإطارات الهوائية للركوب.
- **حقوق الاستخدام:** يجب استبدال رابط `TireRack` المحجوب بدليل `Kia` (`ص 654–655`).
- **أي خلاف:** **خلاف مرجع حرج (`TireRack` محجوب بـAkamai).**

### 43. `diag_scen_060` (`tires` · `routine`)
- **المصدر وموضع الدليل:** [`https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB`](https://ownersmanual.kia.com/full_pdf/QLS/2021/en_GB) (`HTTP 200`) — **المواضع الدقيقة داخل الـPDF:**
  - PDF ص `564` (`Sec 7-12`, *CAUTION*): *"In winter or cold weather, the low tire pressure telltale may illuminate if the tire pressure was adjusted to the recommended tire inflation pressure in warm weather. It does not mean your TPMS is malfunctioning because the decreased temperature leads to a lowering of tire pressure."*
  - PDF ص `562`–`563` (`Sec 7-10`–`7-11`, *TPMS malfunction indicator*): *"When the system detects a malfunction, the telltale will flash for approximately 1 minute and then remain continuously illuminated... The TPMS malfunction indicator may blink for approximately 1 minute and then remain continuously illuminated because the TPMS sensor is not mounted on the spare wheel."*
- **دليل أولوية السبب:** إضاءة اللمبة في الصباح البارد عند `28 PSI` ثم انطفاؤها بعد ربع ساعة سير (سخونة الهواء ترفع الضغط) + وميضها دقيقة ثم ثباتها عند تركيب الاستبن الخالي من الحساس يطابق النص الحرفي للدليل بنسبة 100% (`#1 borderline cold tire pressure`, `#2 missing TPMS sensor in spare`, `#3 weak TPMS sensor battery` إذا استمرت مع إطارات أصلية).
- **دليل الاستعجال (`routine`):** الدليل يؤكد أن الإضاءة الحرارية البسيطة ليست عطلًا خطيرًا وإنما تتطلب النفخ على البارد للضغط الموصى به، وتركيب الاستبن بلا حساس سلوك طبيعي متوقع — `routine` سليم (بشرط التأكد أن الضغط لا يقل كثيرًا عن 28 PSI).
- **نطاق السيارة:** السيارات المزودة بنظام `Direct TPMS` ذي حساسات داخل الصمامات (بعض السيارات تستخدم `Indirect TPMS` عبر حساسات ABS ولا تميز رقم حساس مفقود بنفس الوميض؛ كما أن بعض الاستبن الكامل الحجم يحوي حساسًا).
- **حقوق الاستخدام:** دليل مالك رسمي منشور (`Kia Sportage 2021 Kuwait`)؛ يُستخدم توثيقًا ومرجعًا.
- **أي خلاف:** ملاحظة `REV-054` بشأن عدم تحديد الصفحة في التسليم الأول تم سدّها الآن بالمواضع الدقيقة أعلاه (`ص 562–564`).
