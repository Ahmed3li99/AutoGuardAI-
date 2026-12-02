# تسليم حالات Mechanics Stack Exchange الـ33 المرشحة (جيمناي → كلود، مراجعة Codex)

تاريخ التسليم: 30 نوفمبر 2026 · المرجع التأسيسي: `GEMINI.md` و`docs/DATA_CATALOG_AR.md` و`datasets/catalog.json`.

## 1. مسار الملفات والإصدار والبصمة

- **المصدر الأصلي:** [Stack Exchange Data Dump — Internet Archive](https://archive.org/details/stackexchange) (لقطة أبريل 2024، تواريخ أعضاء الأرشيف `2024-04-06 UTC`).
- **رابط التنزيل المباشر:** https://archive.org/download/stackexchange/mechanics.stackexchange.com.7z
- **الأرشيف المحلي:** `data/raw/mechanics_stackexchange/mechanics.stackexchange.com.7z` (`65,574,895` بايت · `MD5`: `c1aedc402bac3cbc90e741e0c4d0ba0e` · `SHA-256`: `d5082b227fe67845d6050f043a96492456b434baac6caaad09bc6ca3956145eb`).
- **الملفات المستخرجة المفحوصة (`data/raw/mechanics_stackexchange/extracted/`):**
  - `Posts.xml` (`80,297,604` بايت · `SHA-256`: `fa81823bbc012356c4ce1a3552533cb86107de3600a371b58ba4c66706a6ad06`)
  - `Comments.xml` (`35,101,306` بايت · `SHA-256`: `34c51d1efb915a729aac2388088b20a3ade88a149444bac390bc2586114b4582`)
  - `Users.xml` (`17,101,771` بايت · `SHA-256`: `27bfd21630e3e7a0bf92644fe03118a7ea6d5276477926883088af5ac2de7412`)
  - `PostHistory.xml` (`133,079,496` بايت · `SHA-256`: `e9b87c35e4e5512ed0c625197df22276a435a8a149307d45054b085595f21adc`)
- **ملف البصمات المرجعي:** `datasets/fingerprints/mechanics_stackexchange.json`.
- **ملف التسليم المهيكَل (JSON):** `datasets/mechanics_stackexchange_candidates_33.json`.

## 2. الإسناد والترخيص

- **الترخيص:** `CC BY-SA` بحسب كل مساهمة ومراجعة (`ContentLicense` داخل `Posts.xml` و`PostHistory.xml`): المساهمات الأقدم تحمل `CC BY-SA 3.0` والأحدث تحمل `CC BY-SA 4.0` (وتاريخ التعليق/المراجعة يحدد نسختها عند غياب الحقل الصريح في التعليقات).
- **شروط الإسناد:** ذكر شبكة Stack Exchange وموقع Motor Vehicle Maintenance & Repair كمصدر، والاحتفاظ بالرابط المباشر للسؤال (`https://mechanics.stackexchange.com/questions/<id>`) واسم المؤلف ورابط ملفه الشخصي (`https://mechanics.stackexchange.com/users/<uid>`)، والالتزام بشروط ShareAlike عند إعادة توزيع أعمال مشتقة.
- في الحالات الـ33 الموثقة أدناه (بمطابقة حقل `ContentLicense` في `Posts.xml`): **18** سؤالًا بـ`CC BY-SA 3.0` و**15** سؤالًا بـ`CC BY-SA 4.0`، وفي الإجابات المقبولة **17** بـ`CC BY-SA 3.0` و**16** بـ`CC BY-SA 4.0` (وبعض الحالات مثل `48760` يحمل فيها السؤال `3.0` والإجابة المقبولة `4.0` أو تتغير النسخة عند تعديل لاحق في `PostHistory`).
- **فصل أكواد الشكوى الأولى عن التعديلات اللاحقة (`REV-036`):** في `datasets/mechanics_stackexchange_candidates_33.json`، يبقى الحقل العام `dtcs` لفهرسة الحالة، بينما يحمل `pre_solution.initial_dtcs` الأكواد الموجودة عند أول نص منشور فقط (عند توقيت `pre_solution.initial_date` في `PostHistoryTypeId` 1 و2)، ويُسجَّل كل كود ظهر لاحقًا في `later_edits.later_dtcs` مع رقم المراجعة وتاريخها؛ في 9 حالات من الـ33 يظهر كود واحد على الأقل في تعديل لاحق لا في الشكوى الأولى (مثل `41539` الذي يخلو مدخله الأول من `P2647`، ولا يظهر `P2647` إلا في المراجعة `PH 116907` بتاريخ `2017-02-04T00:19:35.127`).

## 3. التغطية الفعلية والاستخدام المقترح وحدوده

- **تغطية الأرشيف الكامل:** `27,266` سؤالًا، منها `9,028` بإجابة مقبولة؛ و`841` سؤالًا يطابق تعبير أكواد OBD-II (`\b[PBCU][0-3][0-9A-F]{3}\b` دون حساسية لحالة الحرف)، منها `245` بإجابة مقبولة.
- **نتيجة فحص القائمة المرشحة الأولية (33 حالة):** **10** مكتملة ومؤكدة (أو بقيود متابعة موثقة)، **9** جزئية (فحص ناقص أو إصلاح مؤقت أو ظهور كود آخر)، و**14** ناقصة/غير مؤكدة أو عاد العطل فيها.
- **الاستخدام المقترح وحدوده (وفق `datasets/catalog.json`):**
  - **المسموح:** `develop_check` فقط — دراسة استخراج الأدلة وبناء خط فحص التوجيه والشكوى (T14) وفهم فصل ما قبل الحل عن التعديلات اللاحقة.
  - **الممنوع:** لا تدريب (`train: no`) ولا معايرة (`calibrate: no`) ولا اختبار نهائي (`final_test: no`) ولا تجميع داخل التطبيق (`bundle_sample: no`).
  - **الضوابط الإلزامية لكلود:**
    1. ابدأ دائمًا بنسخة `PostHistoryTypeId=2` (النص الأولي للسؤال) عند بناء مدخلات ما قبل الحل؛ ولا تُدخل تعديلات `PostHistoryTypeId=5` اللاحقة أو الإجابات المقبولة في مدخلات التنبؤ.
    2. اعتمد الحالة المقبولة فقط بوصفها «تفضيل صاحب السؤال» لا دليل نجاح؛ دليل النتيجة المعتمد في هذا التسليم هو تأكيد المالك المؤرخ في تعليق أو تعديل لاحق.
    3. لا تشتق تعليمات إصلاح للمالك النهائي من نصوص المنتدى وحدها؛ أي إرشاد للمالك يظل مشروطًا بمرجع مصنّع مطابق للسيارة (R11).

## 4. ملخص الحالات الـ33 المرشحة

| # | القيد / المعرّف | السيارة | الأكواد | الرخصة (Q / A) | الحالة | مَن أكّد النتيجة ومتى |
|---|---|---|---|---|---|---|
| 1 | [40279](https://mechanics.stackexchange.com/questions/40279) | 2000 Mazda MPV | `P1512, P1520` | CC BY-SA 3.0 / CC BY-SA 3.0 | **ناقصة** | ElectronicsNewbie (uid=24510) — لعزل القصر فقط، غير مؤكد للعطل النهائي (2016-12-27T19:57:36.113) |
| 2 | [79795](https://mechanics.stackexchange.com/questions/79795) | 2002 Nissan Maxima | `P0306` | CC BY-SA 4.0 / CC BY-SA 4.0 | **جزئية** | Ethan Bierlein (uid=60412) (2020-09-20T03:14:06.383) |
| 3 | [32444](https://mechanics.stackexchange.com/questions/32444) | 2001 Honda Prelude SH | `P0117, P0170, P0177` | CC BY-SA 3.0 / CC BY-SA 3.0 | **ناقصة** | Jason C (uid=9884) — لاكتشاف التسريب فقط، لا لنتيجة الإصلاح النهائي (2016-07-12T05:06:24.987) |
| 4 | [24145](https://mechanics.stackexchange.com/questions/24145) | 2005 Honda Accord I4 | `P0507` | CC BY-SA 3.0 / CC BY-SA 3.0 | **مكتملة ومؤكدة** | moof2k (uid=13042) (2016-01-05T05:50:24.993) |
| 5 | [35850](https://mechanics.stackexchange.com/questions/35850) | 2006 Pontiac Solstice (aftermarket turbo) | `P0010, P0011, P0171, P0455, P0507` | CC BY-SA 3.0 / CC BY-SA 3.0 | **ناقصة / لم يُحل الأصلي** | 3Dave (uid=10824) (2016-09-12T14:05:39.507) |
| 6 | [41539](https://mechanics.stackexchange.com/questions/41539) | 2005 Honda Civic (1.7L, 112k mi) | `P2647` | CC BY-SA 3.0 / CC BY-SA 3.0 | **مكتملة (عَرَضية)** | Prodnegel (uid=25638) (2017-02-04T00:15:27.157) |
| 7 | [14703](https://mechanics.stackexchange.com/questions/14703) | 2000 Chevrolet Silverado 1500 4WD (4.8L V8) | `P0300` | CC BY-SA 3.0 / CC BY-SA 3.0 | **مكتملة ومؤكدة** | StephenH (uid=7859) (2015-10-14T13:17:53.407) |
| 8 | [48760](https://mechanics.stackexchange.com/questions/48760) | 2002 Toyota Sienna | `P0100, P0101, P0110, P0171, P0174, P0302, P0306` | CC BY-SA 3.0 / CC BY-SA 4.0 | **مكتملة ومؤكدة (بمتابعة سنة)** | James-Jesse Drinkard (uid=2078) (2017-10-27T23:04:52.047 (وتأكيد سنة في 2018-11-27T19:24:31.663)) |
| 9 | [35638](https://mechanics.stackexchange.com/questions/35638) | 2006 VW Jetta 2.5L | `P0300, P0305` | CC BY-SA 3.0 / CC BY-SA 3.0 | **جزئية (حُل التقطيع وظهر P2279)** | Marc (uid=21915) (2016-09-10T21:10:48.460) |
| 10 | [43501](https://mechanics.stackexchange.com/questions/43501) | 2011 Ford Fusion SEL 3.0L (6-speed) | `P1783` | CC BY-SA 3.0 / CC BY-SA 3.0 | **مكتملة ومؤكدة** | Quesofat (uid=26958) (2017-08-18T14:47:14.240 (ومتابعة 2018-02-27T18:18:28.630)) |
| 11 | [67907](https://mechanics.stackexchange.com/questions/67907) | 2007 Toyota Corolla | `P0341, P0420` | CC BY-SA 4.0 / CC BY-SA 4.0 | **ناقصة / لم يُحل** | Marc (uid=21915) — أكد فشل الحل (2019-08-01T11:25:34.723) |
| 12 | [82101](https://mechanics.stackexchange.com/questions/82101) | Peugeot Partner II 1.6L HDI | `P0405` | CC BY-SA 4.0 / CC BY-SA 4.0 | **ناقصة** | Robert S. Barnes (uid=7132) — للقياسات فقط (2021-03-10T11:31:01.503) |
| 13 | [22272](https://mechanics.stackexchange.com/questions/22272) | 2002 Honda CR-V | `P0122, P0139, P0420, P1456` | CC BY-SA 3.0 / CC BY-SA 3.0 | **جزئية (نقص قياس الدينامو)** | Nilloc (uid=166) (2015-12-21T15:48:33.737) |
| 14 | [73902](https://mechanics.stackexchange.com/questions/73902) | 2009 Kia Ceed 1.4L (120k km) | `P0420` | CC BY-SA 4.0 / CC BY-SA 4.0 | **مكتملة ومؤكدة** | dimpep (uid=54641) (2020-01-31T13:52:23.940) |
| 15 | [90730](https://mechanics.stackexchange.com/questions/90730) | 2005 Toyota Sienna | `P0304` | CC BY-SA 4.0 / CC BY-SA 4.0 | **جزئية (تشخيص الورشة مجهول)** | rogerdpack (uid=4157) (2023-01-06T18:42:37.703 (والتعديل 2023-01-09T17:45:56.830)) |
| 16 | [92722](https://mechanics.stackexchange.com/questions/92722) | 2006 Honda Civic EX (84k mi) | `P2646` | CC BY-SA 4.0 / CC BY-SA 4.0 | **ناقصة** | غير مؤكد (—) |
| 17 | [28297](https://mechanics.stackexchange.com/questions/28297) | 2009 Mercedes GLK 280 | `P0171, P0174` | CC BY-SA 3.0 / CC BY-SA 3.0 | **جزئية (إصلاح مؤقت بلا إعادة قياس)** | Zaid (uid=675) (2016-04-28T20:33:37.303) |
| 18 | [68966](https://mechanics.stackexchange.com/questions/68966) | 2002 Toyota Sienna 3.0L V6 | `P1346` | CC BY-SA 4.0 / CC BY-SA 4.0 | **ناقصة / عاد الكود وبيعت السيارة** | James-Jesse Drinkard (uid=2078) — أكد استمرار الكود متقطعًا (2019-09-14T01:25:03.263) |
| 19 | [40788](https://mechanics.stackexchange.com/questions/40788) | 2004 Chevrolet Suburban 1500 | `P0171, P0174` | CC BY-SA 3.0 / CC BY-SA 3.0 | **جزئية (دليل فحص الجوان غير مفصل)** | HunterX3 (uid=25106) (2017-01-16T16:44:55.740) |
| 20 | [4988](https://mechanics.stackexchange.com/questions/4988) | 2004 Mazda 3 | `P0335, P2178, P2188, P2196` | CC BY-SA 3.0 / CC BY-SA 3.0 | **جزئية (تفاصيل فحص الورشة غير مذكورة)** | Trev (uid=145) (2012-12-27T16:54:45.017) |
| 21 | [55930](https://mechanics.stackexchange.com/questions/55930) | 2006 Ford Focus Tunier 1.6 TDCi (145k km) | `P0087` | CC BY-SA 4.0 / CC BY-SA 4.0 | **مكتملة ومؤكدة** | Yannick Huber (uid=38943) (2018-07-14T23:10:51.300) |
| 22 | [13093](https://mechanics.stackexchange.com/questions/13093) | 2001 Honda Accord (F23A4) | `P1166, P1167` | CC BY-SA 3.0 / CC BY-SA 3.0 | **ناقصة** | غير مؤكد (—) |
| 23 | [45979](https://mechanics.stackexchange.com/questions/45979) | 2004 Ford Ranger 3.0L OHV V6 (137,100 mi) | `P0506` | CC BY-SA 3.0 / CC BY-SA 3.0 | **ناقصة** | غير مؤكد (—) |
| 24 | [52917](https://mechanics.stackexchange.com/questions/52917) | 2007 Dodge Nitro R/T 4.0L | `P0302` | CC BY-SA 3.0 / CC BY-SA 3.0 | **ناقصة** | غير مؤكد (—) |
| 25 | [68719](https://mechanics.stackexchange.com/questions/68719) | 2001 Toyota Tacoma 2WD 2.4L (<100k mi) | `P0171, P0301` | CC BY-SA 4.0 / CC BY-SA 4.0 | **مكتملة ومؤكدة** | sbuck (uid=1980) (2019-09-12T18:14:21.703) |
| 26 | [4168](https://mechanics.stackexchange.com/questions/4168) | 1999 Toyota Avalon XLS (105k mi) | `P0171` | CC BY-SA 3.0 / CC BY-SA 3.0 | **جزئية (تشخيص بالعزل بلا إصلاح دائم)** | theonlylos (uid=891) (2012-09-03T16:11:37.750) |
| 27 | [11250](https://mechanics.stackexchange.com/questions/11250) | 2000 Chevrolet Blazer 4.3L V6 (234k mi) | `P0300` | CC BY-SA 3.0 / CC BY-SA 3.0 | **ناقصة / ملتبسة** | Shelby115 (uid=6403) — إفادة جزئية/ملتبسة (2014-12-21T01:25:57.547) |
| 28 | [65268](https://mechanics.stackexchange.com/questions/65268) | 2002 Honda CR-V 2.4 VTEC (170k mi) | `P1259` | CC BY-SA 4.0 / CC BY-SA 4.0 | **ناقصة / عاد العطل** | elrobis (uid=4509) — أكد عودة العطل (2019-04-12T17:30:13.507) |
| 29 | [77147](https://mechanics.stackexchange.com/questions/77147) | 2005 Chevrolet Express 3500 4.8L V8 (130k mi) | `P0300` | CC BY-SA 4.0 / CC BY-SA 4.0 | **مكتملة (متابعة < أسبوع)** | Beefi1123 (uid=57832) (2020-08-07T20:54:24.213) |
| 30 | [87960](https://mechanics.stackexchange.com/questions/87960) | 2002 Renault Clio 1.2L 16v | `P0500` | CC BY-SA 4.0 / CC BY-SA 4.0 | **ناقصة** | غير مؤكد (—) |
| 31 | [63007](https://mechanics.stackexchange.com/questions/63007) | 2003 Rover 25 1.4L 16v | `P0302, P0313, P0340` | CC BY-SA 4.0 / CC BY-SA 4.0 | **مكتملة للعرض (سبب الجذر مجهول)** | Alex (uid=45121) (2019-02-19T08:47:38.263) |
| 32 | [79113](https://mechanics.stackexchange.com/questions/79113) | 2010 Fiat Ducato Maxi Multijet 120 (418k km) | `P0520` | CC BY-SA 4.0 / CC BY-SA 4.0 | **جزئية (تداخل عاملين بلا نتيجة فحص الحساس)** | Robert S. Barnes (uid=7132) (2020-09-14T09:21:51.067) |
| 33 | [77308](https://mechanics.stackexchange.com/questions/77308) | 2005 VW Jetta 2.5L (MK5 manual) | `P0411` | CC BY-SA 4.0 / CC BY-SA 4.0 | **ناقصة** | غير مؤكد (—) |

## 5. تفاصيل الأدلة وفصل ما قبل الحل عن التعديلات اللاحقة (الحالات 1–33)

### 1. QID `40279` — Replace or Repair Mazda MPV 2000 faulty ECU? (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/40279 · السيارة: `2000 Mazda MPV` · الأكواد: `P1512, P1520`
- **المؤلفان والترخيص:** السؤال: [ElectronicsNewbie](https://mechanics.stackexchange.com/users/24510) (`uid=24510`, `2016-12-27T11:00:54.293`, `CC BY-SA 3.0`) · الإجابة المقبولة [#40296](https://mechanics.stackexchange.com/a/40296): [vini_i](https://mechanics.stackexchange.com/users/11911) (`uid=11911`, `2016-12-27T22:11:02.933`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 112686 (2016-12-27T11:00:54.293): كودا P1520 وP1512 بعد إزالة أقفال الضفيرة والسؤال عن إصلاح/استبدال الـECU.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 6):** PH 112714/112715/112755/112791/112920 (2016-12-27..28): إضافة تفاصيل عزل قصر أسلاك حساس الأكسجين الخلفي الأيسر وقياسات جهد IMRC Terminal 1 و5 وردود على الإجابة.
- **دليل الفحص:** PH 112755 وC 67925 (ElectronicsNewbie, uid=24510, 2016-12-27..28): قياس جهد IMRC Term 1 (<1V بدل B+، مع وجود B+ على PCM Pin 42 عند فصله) وTerm 2 (B+)؛ ورصد أسلاك مقشرة بحساس O2.
- **دليل الإصلاح:** C 67882 (ElectronicsNewbie, uid=24510, 2016-12-27T19:57:36.113): عزل أسلاك حساس الأكسجين الأيسر الخلفي فقط؛ لا يوجد سجل لتبديل IMRC أو PCM.
- **دليل النتيجة ومن أكّدها ومتى:** C 67882 (ElectronicsNewbie, 2016-12-27T19:57:36.113): اختفى قصر الدائرة، لكن المشكلة الأصلية (تعطل IMRC/ECU) لم يُؤكد إصلاحها ولا نتيجتها النهائية. · **التأكيد:** ElectronicsNewbie (uid=24510) — لعزل القصر فقط، غير مؤكد للعطل النهائي بتاريخ `2016-12-27T19:57:36.113`
- **النقص أو القيد:** إصلاح IMRC/ECU النهائي ونتيجته بعد الإصلاح غير موجودين.

### 2. QID `79795` — Can a bad timing chain result in only a single cylinder misfiring? (جزئية)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/79795 · السيارة: `2002 Nissan Maxima` · الأكواد: `P0306`
- **المؤلفان والترخيص:** السؤال: [Ethan Bierlein](https://mechanics.stackexchange.com/users/60412) (`uid=60412`, `2020-09-20T00:52:31.677`, `CC BY-SA 4.0`) · الإجابة المقبولة [#79798](https://mechanics.stackexchange.com/a/79798): [Moab](https://mechanics.stackexchange.com/users/16882) (`uid=16882`, `2020-09-20T11:13:17.023`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 229845 (2020-09-20T00:52:31.677): خشونة سلانسيه وتسارع ضعيف + P0306؛ بدّل بوجيه 6 وأضاف منظف بخاخات بلا تحسن (لا توجد تعديلات لاحقة على السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات لاحقة على السؤال (PH type=5 = 0). التأكيد جاء في تعليق C 135043.
- **دليل الفحص:** PH 229845 (Ethan Bierlein, uid=60412, 2020-09-20T00:52:31.677): قراءة OBD لكود P0306 واستبعاد البوجيه باستبداله؛ لم يُجرَ اختبار تبديل الكويل بين أسطوانتين أو فحص ضغط الأسطوانة قبل التغيير.
- **دليل الإصلاح:** C 135043 (Ethan Bierlein, uid=60412, 2020-09-20T03:14:06.383): استبدال كويل الإشعال لأسطوانة 6.
- **دليل النتيجة ومن أكّدها ومتى:** C 135043 (Ethan Bierlein, uid=60412, 2020-09-20T03:14:06.383): "swapped in a new ignition coil and took the car for a spin - cylinder misfires are gone and every other effect of it as well." · **التأكيد:** Ethan Bierlein (uid=60412) بتاريخ `2020-09-20T03:14:06.383`
- **النقص أو القيد:** غياب اختبار تشخيصي مباشر يثبت عطل الكويل قبل تغييره، ومتابعة قصيرة المدى (~20 دقيقة).

### 3. QID `32444` — Overheat, coolant loss, P0170/P0117, hard start, smoke, delayed throttle, no vtec (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/32444 · السيارة: `2001 Honda Prelude SH` · الأكواد: `P0117, P0170, P0177`
- **المؤلفان والترخيص:** السؤال: [Jason C](https://mechanics.stackexchange.com/users/9884) (`uid=9884`, `2016-07-04T23:36:40.617`, `CC BY-SA 3.0`) · الإجابة المقبولة [#32453](https://mechanics.stackexchange.com/a/32453): [Jason C](https://mechanics.stackexchange.com/users/9884) (`uid=9884`, `2016-07-05T03:18:20.477`, `CC BY-SA 3.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 89530 & PH 89533 (2016-07-04T23:36..46): P0170 حُل بتغيير MAP وفلتر الهواء، ثم سخونة 309°F وP0177 (P0117 بالعنوان) وانطفاء وهواء بارد بالدفاية.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 11):** PH 89673..89744 (2016-07-06) وAccA 32453 PH 89558..90518 (2016-07-05..12): ملء الردياتير، تكرار السخونة بعد 170 ميلًا، ثم فحص UV dye وكشف تسريب غطاء خزان التمدد.
- **دليل الفحص:** C 53489 (2016-07-05) وAccA 32453 PH 90468 (Jason C, uid=9884, 2016-07-12T05:06:24.987): الردياتير فارغ، واختبار صبغة UV أظهر تسريبًا غزيرًا من غطاء خزان التمدد التالف عند رفع RPM، وفحص الزيت أظهر خلوه من المبرد.
- **دليل الإصلاح:** PH 90468 (2016-07-12) وC 54186 (2016-07-13): طلب خزانًا وأغطية وخراطيم جديدة وفك الخزان القديم؛ لا يوجد تأكيد للتركيب.
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: إعادة الملء المؤقتة نجحت 45 دقيقة ثم فرغ بعد 170 ميلًا؛ ولا يوجد تأكيد بعد تركيب القطع الجديدة. · **التأكيد:** Jason C (uid=9884) — لاكتشاف التسريب فقط، لا لنتيجة الإصلاح النهائي بتاريخ `2016-07-12T05:06:24.987`
- **النقص أو القيد:** لم يُوثّق تركيب القطع المطلوبة ولا نتيجة التشغيل بعدها.

### 4. QID `24145` — 2005 Honda Accord 4cyl revving idle when warm (مكتملة ومؤكدة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/24145 · السيارة: `2005 Honda Accord I4` · الأكواد: `P0507`
- **المؤلفان والترخيص:** السؤال: [moof2k](https://mechanics.stackexchange.com/users/13042) (`uid=13042`, `2016-01-03T19:07:38.630`, `CC BY-SA 3.0`) · الإجابة المقبولة [#24146](https://mechanics.stackexchange.com/a/24146): [Pᴀᴜʟsᴛᴇʀ2](https://mechanics.stackexchange.com/users/4152) (`uid=4152`, `2016-01-03T19:14:38.317`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 66164 (2016-01-03T19:07:38.630): تذبذب سلانسيه 1200-2000 RPM عند السخونة وكود P0507 سابق؛ فُحص الفلتر وفصل MAF ونُظّفت البوابة وIAC بلا جدوى.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 7):** PH 66168..66199 (2016-01-03): فحص 14.5V وفصل IAC/MAP وسدّ السحب؛ ثم PH 66410/66414 (2016-01-05): تقرير فحص الميكانيكي والحل النهائي.
- **دليل الفحص:** PH 66192..66199 (2016-01-03) وPH 66410 (moof2k, uid=13042, 2016-01-05T06:00:06.027): اختبر الميكانيكي تسريبات الهواء ولم يجد تسريبًا وشخّص صمام IAC.
- **دليل الإصلاح:** C 36707 (moof2k, uid=13042, 2016-01-05T05:50:24.993): "Replaced the IAC."
- **دليل النتيجة ومن أكّدها ومتى:** C 36707 (2016-01-05T05:50:24.993) وPH 66410 (2016-01-05T06:00:06.027): "Replaced the IAC. Problem gone. :)" / "Resolved: It was the Idle Air Control (IAC) valve." · **التأكيد:** moof2k (uid=13042) بتاريخ `2016-01-05T05:50:24.993`

### 5. QID `35850` — 06 Solstice - weird hesitation / bogging under heavy throttle (ناقصة / لم يُحل الأصلي)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/35850 · السيارة: `2006 Pontiac Solstice (aftermarket turbo)` · الأكواد: `P0010, P0011, P0171, P0455, P0507`
- **المؤلفان والترخيص:** السؤال: [3Dave](https://mechanics.stackexchange.com/users/10824) (`uid=10824`, `2016-08-31T14:14:40.993`, `CC BY-SA 3.0`) · الإجابة المقبولة [#36202](https://mechanics.stackexchange.com/a/36202): [3Dave](https://mechanics.stackexchange.com/users/10824) (`uid=10824`, `2016-09-12T14:05:39.507`, `CC BY-SA 3.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 97940 (2016-08-31T14:14:40.993): تقطيع تحت دعسة >60-75% دون 3000 RPM مع AFR 10-10.5 وأكواد P0010, P0011, P0455, P0507.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 2):** PH 98249 (09-03) وPH 98532 (09-06): بدّل مشغلات الكامة فظهر صوت ديزل وهبوط تفريغ + P0171؛ ثم AccA 36202 (PH 99082, 2016-09-12).
- **دليل الفحص:** AccA 36202 PH 99082 (3Dave, uid=10824, 2016-09-12T14:05:39.507): فك مشغل العادم الجديد (Dorman) ووجد مصفاته مكسورة داخل الرأس.
- **دليل الإصلاح:** AccA 36202 PH 99082 (2016-09-12T14:05:39.507): أعاد تركيب مشغل الكامة القديم.
- **دليل النتيجة ومن أكّدها ومتى:** AccA 36202 PH 99082 (2016-09-12): زال صوت الديزل، لكن الشكوى الأصلية عادت: "Unfortunately, the low-RPM / WOT hesitation problem I had before is back". · **التأكيد:** 3Dave (uid=10824) بتاريخ `2016-09-12T14:05:39.507`
- **النقص أو القيد:** المشكلة الأصلية (تقطيع RPM المنخفض) لم تُحل.

### 6. QID `41539` — Check Engine light soon after starting car (مكتملة (عَرَضية))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/41539 · السيارة: `2005 Honda Civic (1.7L, 112k mi)` · الأكواد: `P2647`
- **المؤلفان والترخيص:** السؤال: [Prodnegel](https://mechanics.stackexchange.com/users/25638) (`uid=25638`, `2017-02-02T14:57:02.407`, `CC BY-SA 3.0`) · الإجابة المقبولة [#41563](https://mechanics.stackexchange.com/a/41563): [Prodnegel](https://mechanics.stackexchange.com/users/25638) (`uid=25638`, `2017-02-03T13:36:35.880`, `CC BY-SA 3.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 116729..116734 (2017-02-02T14:57..15:25): تغير صوت المحرك بعد التشغيل بـ20 ثانية وإضاءة CEL (الكود P2647 لم يكن معروفًا وقت السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 3):** AccA 41563 PH 116822/116841/116906 (2017-02-03..04) وPH 116907 (2017-02-04): إضافة قراءة P2647 وتزويد الزيت وزوال اللمبة.
- **دليل الفحص:** PH 116841 (Prodnegel, uid=25638, 2017-02-03T15:43:22.660): قراءة P2647 وفحص مقياس الزيت (أقل من النقطة السفلى).
- **دليل الإصلاح:** PH 116841 (2017-02-03T15:43:22.660): إضافة ~2 كوارت زيت محرك.
- **دليل النتيجة ومن أكّدها ومتى:** C 70205 (2017-02-04T00:15:27.157) وPH 116906 (2017-02-04T00:18:43.043): "THE CEL IS GONE!!!" · **التأكيد:** Prodnegel (uid=25638) بتاريخ `2017-02-04T00:15:27.157`
- **النقص أو القيد:** تأكيد قصير المدى وسبب نقص/تسرب الزيت الأصلي لم يُفحص.

### 7. QID `14703` — Random Cylinder Misfire in Cylinders 2, 5, 6, and 8; P0300; Chevy Silverado 1500 4WD (مكتملة ومؤكدة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/14703 · السيارة: `2000 Chevrolet Silverado 1500 4WD (4.8L V8)` · الأكواد: `P0300`
- **المؤلفان والترخيص:** السؤال: [StephenH](https://mechanics.stackexchange.com/users/7859) (`uid=7859`, `2014-12-23T13:38:09.580`, `CC BY-SA 3.0`) · الإجابة المقبولة [#14704](https://mechanics.stackexchange.com/a/14704): [Pᴀᴜʟsᴛᴇʀ2](https://mechanics.stackexchange.com/users/4152) (`uid=4152`, `2014-12-23T14:59:38.677`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 39887 (2014-12-23T13:38:09.580): وميض CEL، سلانسيه خشن، وتقطيع >1500 RPM على أسطوانات 2 و5 و6 و8 (P0300)؛ جرّب كويل 2 وEGR ورش كربراتير وفصل MAF بلا أثر (لا تعديلات لاحقة على السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. الفحص والإصلاح والنتيجة وردت في تعليقات C 17835 وC 18978 وC 32304.
- **دليل الفحص:** C 17835 (StephenH, uid=7859, 2015-01-05T15:47:52.307): قياس ضغط الوقود عند Schrader (49 psi مقابل 55-62)، وفحص الميكانيكي أثبت سحب هواء في مجمع السحب ("after testing it that the intake manifold is indeed sucking in air").
- **دليل الإصلاح:** C 32304 (StephenH, uid=7859, 2015-10-14T13:17:53.407): استبدل الميكانيكي جوان مجمع السحب العلوي وجوانات الكويلات.
- **دليل النتيجة ومن أكّدها ومتى:** C 32304 (StephenH, uid=7859, 2015-10-14T13:17:53.407): "My mechanic ended up replacing the upper intake manifold gasket as well as the coil gaskets (it's all part of the same gasket kit). It did solve the problem." · **التأكيد:** StephenH (uid=7859) بتاريخ `2015-10-14T13:17:53.407`

### 8. QID `48760` — Cause for a P0306 misfire code on a 2002 Toyota Sienna? (مكتملة ومؤكدة (بمتابعة سنة))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/48760 · السيارة: `2002 Toyota Sienna` · الأكواد: `P0100, P0101, P0110, P0171, P0174, P0302, P0306`
- **المؤلفان والترخيص:** السؤال: [James-Jesse Drinkard](https://mechanics.stackexchange.com/users/2078) (`uid=2078`, `2017-10-15T18:46:34.623`, `CC BY-SA 3.0`) · الإجابة المقبولة [#48956](https://mechanics.stackexchange.com/a/48956): [James-Jesse Drinkard](https://mechanics.stackexchange.com/users/2078) (`uid=2078`, `2017-10-24T00:51:16.947`, `CC BY-SA 4.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 140152 (2017-10-15T18:46:34.623): تضمن إصلاحات سابقة (MAF لـP0100/0101/0110 ووردات شفة العادم لـP0171/0174) وبقاء P0306 رغم قياس الضغط (130 مقابل 150) وleak-down وnoid light.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** AccA 48956 PH 140788 (2017-10-24)، PH 141121 (2017-10-27)، PH 179140 (2018-11-27)، وC 86199 (2017-11-17): تشخيص الميكانيكي وتحديث ما بعد سنة.
- **دليل الفحص:** AccA 48956 PH 140788 (2017-10-24) وC 86199 (James-Jesse Drinkard, uid=2078, 2017-11-17T17:07:59.803): فحص ميكانيكي بجهاز Snap-on واختبار شرارة الكويلات مباشرة فأظهر غياب الشرارة بكويلين.
- **دليل الإصلاح:** PH 141121 (2017-10-27) وC 86199 (2017-11-17): استبدال جميع الكويلات والبوجيهات بقطع Denso OEM.
- **دليل النتيجة ومن أكّدها ومتى:** PH 141121 (2017-10-27T23:04:52.047): "totally fixed the misfire"؛ وPH 179140 (2018-11-27T19:24:31.663): "still running great after a year later." · **التأكيد:** James-Jesse Drinkard (uid=2078) بتاريخ `2017-10-27T23:04:52.047 (وتأكيد سنة في 2018-11-27T19:24:31.663)`

### 9. QID `35638` — P0305 cylinder 5 misfire detected (جزئية (حُل التقطيع وظهر P2279))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/35638 · السيارة: `2006 VW Jetta 2.5L` · الأكواد: `P0300, P0305`
- **المؤلفان والترخيص:** السؤال: [Marc](https://mechanics.stackexchange.com/users/21915) (`uid=21915`, `2016-08-25T22:58:34.000`, `CC BY-SA 3.0`) · الإجابة المقبولة [#35803](https://mechanics.stackexchange.com/a/35803): [TRIGGA](https://mechanics.stackexchange.com/users/20273) (`uid=20273`, `2016-08-30T13:33:37.343`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 97269 (2016-08-25T22:58:34.000) وPH 97334 (08-26): P0305 واهتزاز بعد jump start؛ نقل الكويلات وظل P0305 على أسطوانة 5.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 2):** PH 97795 (2016-08-30T11:58:41.297): ظهور P0300؛ ثم C 60278 (2016-09-10) بحل التقطيع وظهور P2279.
- **دليل الفحص:** PH 97269 (Marc, uid=21915, 2016-08-25): اختبار نقل الكويلات بين الأسطوانات (ظل الكود بأسطوانة 5).
- **دليل الإصلاح:** C 60278 (Marc, uid=21915, 2016-09-10T21:10:48.460): "I cleaned the the coil packs and the wires and replaced the spark plugs."
- **دليل النتيجة ومن أكّدها ومتى:** C 60278 (Marc, uid=21915, 2016-09-10T21:10:48.460): "Problem solved... Now I have a p2279 intake air leak, is it related?" · **التأكيد:** Marc (uid=21915) بتاريخ `2016-09-10T21:10:48.460`
- **النقص أو القيد:** ظهر كود جديد P2279 بعد الإصلاح ولم يُؤكَّد حله.

### 10. QID `43501` — How to replace the transmission temp sensor? (مكتملة ومؤكدة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/43501 · السيارة: `2011 Ford Fusion SEL 3.0L (6-speed)` · الأكواد: `P1783`
- **المؤلفان والترخيص:** السؤال: [Quesofat](https://mechanics.stackexchange.com/users/26958) (`uid=26958`, `2017-04-07T01:41:20.490`, `CC BY-SA 3.0`) · الإجابة المقبولة [#52098](https://mechanics.stackexchange.com/a/52098): [Quesofat](https://mechanics.stackexchange.com/users/26958) (`uid=26958`, `2018-02-27T18:18:28.630`, `CC BY-SA 3.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 122726/122746/122765 (2017-04-07): لمبة wrench + صوت مروحة + تقطيع على سرعة >80 mph بعد 15-30 دقيقة، وكود P1783 (صُحّح من p1787 في PH 122746).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 2):** C 79314 (2017-07-11)، C 81432 (2017-08-18)، AccA 52098 PH 151031 (2018-02-27)، وC 94952 (2018-05-04).
- **دليل الفحص:** C 79314 (2017-07-11) وC 81432 (Quesofat, uid=26958, 2017-08-18T14:47:14.240): فحص ميكانيكي للسائل/الخطوط/الحساس/TCC، ثم وكالة Ford فحصت ووجدت زيت الفتيس زائدًا ("saw the trans fluid was overfull").
- **دليل الإصلاح:** C 81432 (2017-08-18) وAccA 52098 PH 151031 (2018-02-27): ضبط مستوى زيت الفتيس + تحديث برمجية PCM/الفتيس.
- **دليل النتيجة ومن أكّدها ومتى:** C 81432 (2017-08-18T14:47:14.240): "This seems to have fixed the issue." وPH 151031 (2018-02-27T18:18:28.630): "the transmission ran a lot cooler." · **التأكيد:** Quesofat (uid=26958) بتاريخ `2017-08-18T14:47:14.240 (ومتابعة 2018-02-27T18:18:28.630)`

### 11. QID `67907` — Car jerks intermittently - Corolla 2007 (ناقصة / لم يُحل)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/67907 · السيارة: `2007 Toyota Corolla` · الأكواد: `P0341, P0420`
- **المؤلفان والترخيص:** السؤال: [Marc](https://mechanics.stackexchange.com/users/21915) (`uid=21915`, `2019-06-09T21:58:56.880`, `CC BY-SA 4.0`) · الإجابة المقبولة [#67927](https://mechanics.stackexchange.com/a/67927): [Cullub](https://mechanics.stackexchange.com/users/12770) (`uid=12770`, `2019-06-10T15:30:50.477`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 197890 (2019-06-09T21:58:56.880): نفضة متقطعة على الطريق السريع + P0341 ثم P0420 بعد يومين (فُحصت O2 sensors وقيل إنها سليمة).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 3):** PH 197947 (06-10)، C 120069 (2019-08-01)، وPH 228675 (2020-08-27): استبدال حساسي O2 بالورشة وعودة النفضة مع صوت خشخشة.
- **دليل الفحص:** PH 197890 (Marc, uid=21915, 2019-06-09): P0341 لم يتكرر؛ فحص حساسات O2 عند P0420 ثم اشتبهت الورشة بحساسات O2.
- **دليل الإصلاح:** C 120069 (Marc, uid=21915, 2019-08-01T11:25:34.723): "They changed the 2 o2 sensors".
- **دليل النتيجة ومن أكّدها ومتى:** C 120069 (2019-08-01T11:25:34.723): "I don't think the problem is fixed. Also the check engine light is still on." وفي PH 228675 (2020-08-27) ما زالت تنفض. · **التأكيد:** Marc (uid=21915) — أكد فشل الحل بتاريخ `2019-08-01T11:25:34.723`
- **النقص أو القيد:** العطل الأساسي لم يُحل وبقيت اللمبة مضاءة.

### 12. QID `82101` — Brand New EGR Defective, wiring harness problem or both? (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/82101 · السيارة: `Peugeot Partner II 1.6L HDI` · الأكواد: `P0405`
- **المؤلفان والترخيص:** السؤال: [Robert S. Barnes](https://mechanics.stackexchange.com/users/7132) (`uid=7132`, `2021-03-07T16:16:12.693`, `CC BY-SA 4.0`) · الإجابة المقبولة [#82108](https://mechanics.stackexchange.com/a/82108): [Robert S. Barnes](https://mechanics.stackexchange.com/users/7132) (`uid=7132`, `2021-03-08T10:38:38.907`, `CC BY-SA 4.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 238701 (2021-03-07T16:16:12.693): P0405 دائم بعد تركيب EGR جديد واختبار ثنائي الاتجاه؛ فحص مبدئي بالملتيميتر والضفيرة.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** AccA 82108 PH 238730..239077 (2021-03-08..17): إعادة قياس المقاومات بالأومميتر وتوثيق مخطط الأطراف.
- **دليل الفحص:** AccA 82108 PH 238730 & PH 238799 (Robert S. Barnes, uid=7132, 2021-03-08..10): قياسات مقاومة بين أطراف EGR الأصلي والبديل، وجهد 5V/أرضي على الفيشة مع KOEO، وفحص الاستمرارية بين 2 و3 (175 MOhm).
- **دليل الإصلاح:** لا يوجد إصلاح منفذ (في C 140170 بتاريخ 2021-03-08 فكر بإرجاع الـEGR الأصلي مغلقًا فقط).
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: لا يوجد تأكيد إصلاح أو زوال كود P0405. · **التأكيد:** Robert S. Barnes (uid=7132) — للقياسات فقط بتاريخ `2021-03-10T11:31:01.503`
- **النقص أو القيد:** لم يُنفَّذ إصلاح ECU/EGR ولا توجد نتيجة بعد الإصلاح.

### 13. QID `22272` — 2002 Honda CRV Suddenly Throwing Multiple Codes and then a Dead Battery (جزئية (نقص قياس الدينامو))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/22272 · السيارة: `2002 Honda CR-V` · الأكواد: `P0122, P0139, P0420, P1456`
- **المؤلفان والترخيص:** السؤال: [Nilloc](https://mechanics.stackexchange.com/users/166) (`uid=166`, `2015-11-03T16:24:56.867`, `CC BY-SA 3.0`) · الإجابة المقبولة [#22288](https://mechanics.stackexchange.com/a/22288): [HandyHowie](https://mechanics.stackexchange.com/users/11847) (`uid=11847`, `2015-11-03T20:59:27.497`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 60457 (2015-11-03T16:24:56.867): أربعة أكواد (P0122, P0139, P0420, P1456) ثم ضعف شديد بالبطارية وقياس 8-9V على أقطابها (لا تعديلات على السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. المتابعة في C 33474 (2015-11-10) وC 35418 (2015-12-21).
- **دليل الفحص:** PH 60457 (Nilloc, uid=166, 2015-11-03T16:24:56.867): قياس جهد البطارية 8-9V؛ لكن لم يُذكر رقم فحص جهد الدينامو أثناء التشغيل (13-14V) المطلوب في AccA 22288.
- **دليل الإصلاح:** C 33474 (2015-11-10) وC 35418 (Nilloc, uid=166, 2015-12-21T15:48:33.737): شحن البطارية ثم استبدالها ببطارية جديدة.
- **دليل النتيجة ومن أكّدها ومتى:** C 35418 (Nilloc, uid=166, 2015-12-21T15:48:33.737): "The codes cleared and didn't return after charging the battery, and the battery was later replaced and no CEL returned. It also passed inspection a week or so later." · **التأكيد:** Nilloc (uid=166) بتاريخ `2015-12-21T15:48:33.737`
- **النقص أو القيد:** لم يُسجل قياس فولت الشحن/الدينامو رقميًا.

### 14. QID `73902` — Check engine light, p0420 error and o2 sensor voltages (مكتملة ومؤكدة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/73902 · السيارة: `2009 Kia Ceed 1.4L (120k km)` · الأكواد: `P0420`
- **المؤلفان والترخيص:** السؤال: [dimpep](https://mechanics.stackexchange.com/users/54641) (`uid=54641`, `2020-01-16T12:18:08.320`, `CC BY-SA 4.0`) · الإجابة المقبولة [#73906](https://mechanics.stackexchange.com/a/73906): [user9181](https://mechanics.stackexchange.com/users/23528) (`uid=23528`, `2020-01-16T17:06:47.630`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 214055 (2020-01-16T12:18:08.320): كود P0420 وزيادة استهلاك الوقود (~10.5 L/100km) مع قراءات Torque/OBD Fusion وفحص العادم (لا تعديلات لاحقة على السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. النتيجة وردت في C 127908 (2020-01-31).
- **دليل الفحص:** PH 214055 (dimpep, uid=54641, 2020-01-16T12:18:08.320): تذبذب جهد O2 الخلفي مطابقًا للأمامي بعد دقيقتين عند 90°C، حرارة حفاز ~400°C، وقيم عادم (CO 0.12%، HC 64/71 ppm، λ=0.991).
- **دليل الإصلاح:** C 127908 (dimpep, uid=54641, 2020-01-31T13:52:23.940): "I changed the cat".
- **دليل النتيجة ومن أكّدها ومتى:** C 127908 (dimpep, uid=54641, 2020-01-31T13:52:23.940): "I changed the cat and the problem gone." · **التأكيد:** dimpep (uid=54641) بتاريخ `2020-01-31T13:52:23.940`

### 15. QID `90730` — what causes a sienna to keep fouling spark plugs (misfire cylinder) (جزئية (تشخيص الورشة مجهول))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/90730 · السيارة: `2005 Toyota Sienna` · الأكواد: `P0304`
- **المؤلفان والترخيص:** السؤال: [rogerdpack](https://mechanics.stackexchange.com/users/4157) (`uid=4157`, `2023-01-06T06:52:49.563`, `CC BY-SA 4.0`) · الإجابة المقبولة [#90731](https://mechanics.stackexchange.com/a/90731): [rogerdpack](https://mechanics.stackexchange.com/users/4157) (`uid=4157`, `2023-01-06T06:52:49.563`, `CC BY-SA 4.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 273799 (2023-01-06T06:52:49.563): P0304 متكرر واتساخ بوجيه 4، وفحص ضغط الأسطوانات طبيعي.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** AccA 90731 PH 273803 (01-06) وPH 273967 (2023-01-09) وC 155862 (01-06): توضيح أن ميكانيكيًا شخص الكويل وبدّله قبل أكثر من سنة.
- **دليل الفحص:** PH 273799 (rogerdpack, uid=4157, 2023-01-06): اختبار ضغط أسطوانات سليم؛ أما فحص الميكانيكي للكويل فغير معلوم: "I'm not sure how but a mechanic diagnosed it" (C 155862).
- **دليل الإصلاح:** C 155862 (2023-01-06T18:42:37.703) وPH 273967 (2023-01-09T17:45:56.830): استبدال كويل الإشعال على يد ميكانيكي.
- **دليل النتيجة ومن أكّدها ومتى:** PH 273967 (rogerdpack, uid=4157, 2023-01-09T17:45:56.830): "replacing that ignition coil seems to have cleared up the problem for more than a year, same spark plug." · **التأكيد:** rogerdpack (uid=4157) بتاريخ `2023-01-06T18:42:37.703 (والتعديل 2023-01-09T17:45:56.830)`
- **النقص أو القيد:** طريقة الفحص التي اعتمدها الميكانيكي لتشخيص الكويل غير موثقة.

### 16. QID `92722` — If there are only two symptoms of a blown head gasket, is it really a head gasket problem? (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/92722 · السيارة: `2006 Honda Civic EX (84k mi)` · الأكواد: `P2646`
- **المؤلفان والترخيص:** السؤال: [Stay-at-home-dad](https://mechanics.stackexchange.com/users/32256) (`uid=32256`, `2023-05-02T16:45:48.067`, `CC BY-SA 4.0`) · الإجابة المقبولة [#92729](https://mechanics.stackexchange.com/a/92729): [R.. GitHub STOP HELPING ICE](https://mechanics.stackexchange.com/users/426) (`uid=426`, `2023-05-03T01:38:33.663`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 279891 (2023-05-02T16:45:48.067): نقص مبرد متكرر، دفاية باردة يمينًا، زيت حليبي تحت الغطاء، فقاعات باختبار القمع، وكود P2646 قديم مُسح ولم يعد.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 3):** PH 279895/279913/279962 (2023-05-02..03): تفاصيل السرعة (75 mph) ونظافة عصا الزيت وعداد CarFax 84k.
- **دليل الفحص:** PH 279891 (Stay-at-home-dad, uid=32256, 2023-05-02): اختبار قمع الردياتير (فقاعة كل دقيقة) وفحص غطاء الزيت وعصا الزيت.
- **دليل الإصلاح:** لا يوجد إصلاح منفذ ("It's sat in my driveway for the past four months").
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: لا يوجد إصلاح أو نتيجة. · **التأكيد:** غير مؤكد
- **النقص أو القيد:** لم يتم إصلاح جوان وش السلندر ولا توجد نتيجة.

### 17. QID `28297` — Are widebands known to go lazy over time? (جزئية (إصلاح مؤقت بلا إعادة قياس))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/28297 · السيارة: `2009 Mercedes GLK 280` · الأكواد: `P0171, P0174`
- **المؤلفان والترخيص:** السؤال: [Zaid](https://mechanics.stackexchange.com/users/675) (`uid=675`, `2016-04-14T21:33:25.587`, `CC BY-SA 3.0`) · الإجابة المقبولة [#28585](https://mechanics.stackexchange.com/a/28585): [Zaid](https://mechanics.stackexchange.com/users/675) (`uid=675`, `2016-04-19T21:22:41.243`, `CC BY-SA 3.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 79156 & PH 79258 (2016-04-14..15): P0171/P0174 عند التوقف؛ wideband lambda 0.8-1.2 وLTFT -0.8% وSTFT -15%..+20% ولقطات شاشة.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 4):** AccA 28585 PH 79951 (2016-04-19): إصلاح عزل علبة الفلتر وظهور تسريب آخر؛ ثم PH 81434 (2016-04-28): كشف شرخ خرطوم التهوية.
- **دليل الفحص:** PH 79951 (04-19) وPH 81434 (Zaid, uid=675, 2016-04-28T20:33:37.303): فحص STFT عند الضغط على الفرامل، ثم سد سحب الهواء ورش brake cleaner لكشف شرخ part-load breather hose.
- **دليل الإصلاح:** PH 79951 (تثبيت علبة فلتر الهواء) + PH 81434 (2016-04-28T20:33:37.303): سد الشرخ مؤقتًا بشريط لاصق (duct tape).
- **دليل النتيجة ومن أكّدها ومتى:** PH 79951 (اختفاء تذبذب STFT بعد تثبيت علبة الهواء) وPH 81434 (2016-04-28T20:33:37.303): "the car felt much crisper in response to throttle changes. There was no need to replace the wideband sensors after all!" · **التأكيد:** Zaid (uid=675) بتاريخ `2016-04-28T20:33:37.303`
- **النقص أو القيد:** الإصلاح بشريط لاصق مؤقت فقط ولم يُعد تسجيل fuel trims بعده ("didn't get the chance to log the fuel trims").

### 18. QID `68966` — Can I rotate a camshaft backwards on a Toyota DOHC engine if no timing belt is installed? (ناقصة / عاد الكود وبيعت السيارة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/68966 · السيارة: `2002 Toyota Sienna 3.0L V6` · الأكواد: `P1346`
- **المؤلفان والترخيص:** السؤال: [James-Jesse Drinkard](https://mechanics.stackexchange.com/users/2078) (`uid=2078`, `2019-07-17T00:11:46.897`, `CC BY-SA 4.0`) · الإجابة المقبولة [#68975](https://mechanics.stackexchange.com/a/68975): [SteveRacer](https://mechanics.stackexchange.com/users/17671) (`uid=17671`, `2019-07-17T07:36:00.483`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 200887 (2019-07-17T00:11:46.897): P1346 بعد تغيير طلمبة المياه وسير الكاتينة واستبدال حساس الكامة (عاد الكود خلال ساعة).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 10):** PH 201409..206238 (2019-07-23..09-14): إعادة ضبط السير 3 مرات بالـfeeler gauge، ثم عودة P1346 متقطعًا وبيع السيارة.
- **دليل الفحص:** PH 203860 (James-Jesse Drinkard, uid=2078, 2019-08-27): رصد انحراف بكرة كامة bank 1 بسن واحد والتحقق بمقياس الخلوص (feeler gauge).
- **دليل الإصلاح:** PH 203860 (2019-08-27T00:12:30.507): إعادة ضبط سير الكاتينة.
- **دليل النتيجة ومن أكّدها ومتى:** PH 204766 (2019-09-07) وPH 206238 (2019-09-14T01:25:03.263): "I'm still getting a P1346 code... off and on... so I sold [the car]." · **التأكيد:** James-Jesse Drinkard (uid=2078) — أكد استمرار الكود متقطعًا بتاريخ `2019-09-14T01:25:03.263`
- **النقص أو القيد:** عاد الكود P1346 متقطعًا وبيعت السيارة دون حسم السبب الكهربائي.

### 19. QID `40788` — How Long does engine take to relearn lean condition is resolved? (جزئية (دليل فحص الجوان غير مفصل))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/40788 · السيارة: `2004 Chevrolet Suburban 1500` · الأكواد: `P0171, P0174`
- **المؤلفان والترخيص:** السؤال: [HunterX3](https://mechanics.stackexchange.com/users/25106) (`uid=25106`, `2017-01-11T12:06:54.883`, `CC BY-SA 3.0`) · الإجابة المقبولة [#40789](https://mechanics.stackexchange.com/a/40789): [SteveRacer](https://mechanics.stackexchange.com/users/17671) (`uid=17671`, `2017-01-11T12:20:41.987`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 114438 (2017-01-11T12:06:54.883): P0171 وP0174؛ استُبدل MAF مكسور وفُحصت وصلات السحب بصريًا وعادت الأكواد بعد ~100 ميل (لا تعديلات على السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. المتابعة في C 68764..69083 (2017-01-11..16).
- **دليل الفحص:** PH 114438 (2017-01-11): فحص MAF المكسور وفحص بصري للخراطيم؛ لم يُوثَّق اختبار carb cleaner المقترح في C 68781 قبل تغيير الجوان.
- **دليل الإصلاح:** C 69083 (HunterX3, uid=25106, 2017-01-16T16:44:55.740): استبدال جوان مجمع السحب (intake manifold gasket).
- **دليل النتيجة ومن أكّدها ومتى:** C 69083 (HunterX3, uid=25106, 2017-01-16T16:44:55.740): "Just a follow up, the issue was solved by replacing the intake manifold gasket." · **التأكيد:** HunterX3 (uid=25106) بتاريخ `2017-01-16T16:44:55.740`
- **النقص أو القيد:** لم يُذكر الاختبار الذي أثبت تسريب جوان مجمع السحب قبل استبداله.

### 20. QID `4988` — Sputtering while driving & idling (جزئية (تفاصيل فحص الورشة غير مذكورة))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/4988 · السيارة: `2004 Mazda 3` · الأكواد: `P0335, P2178, P2188, P2196`
- **المؤلفان والترخيص:** السؤال: [Trev](https://mechanics.stackexchange.com/users/145) (`uid=145`, `2012-12-20T23:43:18.273`, `CC BY-SA 3.0`) · الإجابة المقبولة [#5027](https://mechanics.stackexchange.com/a/5027): [Trev](https://mechanics.stackexchange.com/users/145) (`uid=145`, `2012-12-27T17:13:02.120`, `CC BY-SA 3.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 13179 (2012-12-20T23:43:18.273): تقطيع ورائحة بيض فاسد دون ذكر أي أكواد (الأكواد P2178, P0335, P2196 أُضيفت في PH 13191 بتاريخ 2012-12-21T15:51:54.673).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 3):** PH 13191 (12-21): الأكواد؛ PH 13216 (12-23): تبديل O2 sensor وفشله بعودة P2196/P2188؛ PH 13279 & AccA 5027 (2012-12-27): تنظيف MAF والحل.
- **دليل الفحص:** PH 13216 وPH 13279 (Trev, uid=145, 2012-12-23..27): الورشة أمضت 5 ساعات تشخيص ثم وجدت حساس MAF متآكلًا/مصدئًا ("shop found that the MAF sensor was corroded")، دون تفاصيل الفحص الكهربائي.
- **دليل الإصلاح:** AccA 5027 PH 13281 (Trev, uid=145, 2012-12-27T17:13:02.120): استبدال O2 sensor (غير كافٍ وحده) ثم تنظيف حساس MAF.
- **دليل النتيجة ومن أكّدها ومتى:** PH 13279 (Trev, uid=145, 2012-12-27T16:54:45.017): "The car is now fixed - at least it seems to be. I've driven it a few days and the symptoms have not returned." · **التأكيد:** Trev (uid=145) بتاريخ `2012-12-27T16:54:45.017`
- **النقص أو القيد:** الأكواد أُضيفت بعد السؤال الأول، وطريقة فحص الورشة غير مفصلة.

### 21. QID `55930` — Fuel Rail Pressure dropping & engine shutting down - Whats the cause? (مكتملة ومؤكدة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/55930 · السيارة: `2006 Ford Focus Tunier 1.6 TDCi (145k km)` · الأكواد: `P0087`
- **المؤلفان والترخيص:** السؤال: [Yannick Huber](https://mechanics.stackexchange.com/users/38943) (`uid=38943`, `2018-07-12T08:46:15.393`, `CC BY-SA 4.0`) · الإجابة المقبولة [#55933](https://mechanics.stackexchange.com/a/55933): [GdD](https://mechanics.stackexchange.com/users/17594) (`uid=17594`, `2018-07-12T12:40:46.313`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 164344/164350/164359/164361 (2018-07-12T08:46..12:30): انطفاء المحرك تحت الحمل الكامل مع رسم تسجيل OBD-II لهبوط ضغط مسطرة الوقود؛ أُضيف كود P0087 في PH 164361 قبل الإجابة بـ10 دقائق.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 11):** PH 164388 (12T20:08): رسم ضغط السلانسيه المستقر؛ PH 165558 (2018-07-14T23:10:51.300) وPH 165896 (07-18): إضافة الحل والنتيجة.
- **دليل الفحص:** PH 164344 وPH 164388 (Yannick Huber, uid=38943, 2018-07-12): تسجيل OBD-II حي أظهر هبوط Fuel Rail Pressure قبل الانطفاء تحت الحمل مع ثباته في السلانسيه.
- **دليل الإصلاح:** PH 165558 (Yannick Huber, uid=38943, 2018-07-14T23:10:51.300): استبدال فلتر الوقود ("The replacement of the fuel-filter").
- **دليل النتيجة ومن أكّدها ومتى:** PH 165558 (Yannick Huber, uid=38943, 2018-07-14T23:10:51.300): "The replacement of the fuel-filter solved the problem. The engine works again and the error code doesn't appear anymore after it was deleted." · **التأكيد:** Yannick Huber (uid=38943) بتاريخ `2018-07-14T23:10:51.300`

### 22. QID `13093` — How to fix P1167 in a 2001 Honda Accord, with a F23A4 engine (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/13093 · السيارة: `2001 Honda Accord (F23A4)` · الأكواد: `P1166, P1167`
- **المؤلفان والترخيص:** السؤال: [ususer](https://mechanics.stackexchange.com/users/7016) (`uid=7016`, `2014-11-09T04:34:45.183`, `CC BY-SA 3.0`) · الإجابة المقبولة [#13096](https://mechanics.stackexchange.com/a/13096): [Allan Osborne](https://mechanics.stackexchange.com/users/3975) (`uid=3975`, `2014-11-09T12:09:08.707`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 37262 (2014-11-09T04:34:45.183): كودا P1166 وP1167؛ استُبدل حساس O2 فزال P1166 وعاد P1167 بعد يوم؛ فحص فيوز #6 (15A) ووجده سليمًا.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات لاحقة. في C 17476 (2014-12-14) سأل كيف يختبر الريليه أو الحساس.
- **دليل الفحص:** PH 37262 (ususer, uid=7016, 2014-11-09): فحص فيوز #6 (15A) فقط؛ لم يُفحص الريليه أو سخان حساس A/F.
- **دليل الإصلاح:** استُبدل حساس O2 قبل السؤال (أغلق P1166 فقط)؛ لا إصلاح لـP1167.
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: لا يوجد إصلاح أو نتيجة لكود P1167. · **التأكيد:** غير مؤكد
- **النقص أو القيد:** P1167 بقي دون تشخيص نهائي أو إصلاح.

### 23. QID `45979` — Is hot desert weather the source of my recurring car problem? (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/45979 · السيارة: `2004 Ford Ranger 3.0L OHV V6 (137,100 mi)` · الأكواد: `P0506`
- **المؤلفان والترخيص:** السؤال: [Z W](https://mechanics.stackexchange.com/users/29798) (`uid=29798`, `2017-07-08T05:32:21.937`, `CC BY-SA 3.0`) · الإجابة المقبولة [#45982](https://mechanics.stackexchange.com/a/45982): [juhist](https://mechanics.stackexchange.com/users/13825) (`uid=13825`, `2017-07-08T08:47:33.820`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 130886 & PH 131931 (2017-07-08): تأخر تشغيل بالحر الشديد + سلانسيه منخفض (~0.5 krpm) + P0506 (تاريخ قديم لطلمبة وقود وأسلاك بوجيهات).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 2):** PH 132336 (2017-07-12T20:09:26.657): إضافة نتيجة اختبار الدخان بالورشة.
- **دليل الفحص:** PH 132336 (Z W, uid=29798, 2017-07-12T20:09:26.657): أجرى ميكانيكي اختبار دخان (smoke test) وكشف تسريبين: خرطوم سحب الهواء وجسم البوابة (throttle body).
- **دليل الإصلاح:** PH 132336 (2017-07-12): أُصلح الخرطوم؛ وأجل استبدال البوابة ليقوم بها بنفسه لاحقًا.
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: لا يوجد تأكيد لتنفيذ استبدال البوابة ولا لزوال P0506/تأخر التشغيل. · **التأكيد:** غير مؤكد
- **النقص أو القيد:** الإصلاح الأساسي (throttle body) والنتيجة بعده غير موثقين.

### 24. QID `52917` — Rough idle and 02 sensor voltage drops to zero, cylinder 2 misfire (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/52917 · السيارة: `2007 Dodge Nitro R/T 4.0L` · الأكواد: `P0302`
- **المؤلفان والترخيص:** السؤال: [Underminer](https://mechanics.stackexchange.com/users/26825) (`uid=26825`, `2018-03-27T20:25:31.967`, `CC BY-SA 3.0`) · الإجابة المقبولة [#52921](https://mechanics.stackexchange.com/a/52921): [Milison](https://mechanics.stackexchange.com/users/35294) (`uid=35294`, `2018-03-28T01:55:35.533`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 154736 (2018-03-27T20:25:31.967): خشونة سلانسيه بعد السخونة في الزحام مع P0302 وتسجيل OBD2 لهبوط O2 B2S2 إلى 0V بالتزامن مع 0% commanded EGR.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. C 92857 (2018-03-28) ذكر عدم عمل فحص الضغط بعد.
- **دليل الفحص:** PH 154736 (Underminer, uid=26825, 2018-03-27): رسم بيانات OBD2 فقط.
- **دليل الإصلاح:** لا يوجد إصلاح بعد الاستشارة (بوجيهات وكويلات وبخاخ قد استُبدلت سابقًا دون حل).
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: لا يوجد إصلاح أو نتيجة. · **التأكيد:** غير مؤكد
- **النقص أو القيد:** لم تُنفذ اختبارات الضغط/الشفط ولا يوجد إصلاح أو نتيجة.

### 25. QID `68719` — Narrowing down cause of misfire when engine is warm (مكتملة ومؤكدة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/68719 · السيارة: `2001 Toyota Tacoma 2WD 2.4L (<100k mi)` · الأكواد: `P0171, P0301`
- **المؤلفان والترخيص:** السؤال: [sbuck](https://mechanics.stackexchange.com/users/1980) (`uid=1980`, `2019-07-08T04:56:29.157`, `CC BY-SA 4.0`) · الإجابة المقبولة [#69485](https://mechanics.stackexchange.com/a/69485): [Pᴀᴜʟsᴛᴇʀ2](https://mechanics.stackexchange.com/users/4152) (`uid=4152`, `2019-08-08T12:17:31.207`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 200229 (2019-07-08T04:56:29.157): تقطيع ووميض CEL عند إعادة التشغيل دافئًا + P0301 (وP0171 مرة)؛ بدّل البوجيهات، بدّل الكويلين 1 و4 بلا تغير، نظّف MAF/TB، وصوّر fuel trims (لا تعديلات على السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. المتابعة في C 119619 (07-19)، C 120394 (08-08)، وC 122775 (2019-09-12).
- **دليل الفحص:** PH 200229 (2019-07-08) وC 122775 (sbuck, uid=1980, 2019-09-12T18:14:21.703): استبعاد البوجيهات والكويل (بالتبديل) ومنظف BG44k (C 120394)، ثم فك البخاخات ورصد **شرخ مرئي في بخاخ أسطوانة 1** مع توثيق مصوّر.
- **دليل الإصلاح:** C 122775 (sbuck, uid=1980, 2019-09-12T18:14:21.703): استبدال البخاخات الأربعة بطقم Toyota مجدد.
- **دليل النتيجة ومن أكّدها ومتى:** C 122775 (sbuck, uid=1980, 2019-09-12T18:14:21.703): "Issue resolved! I ended up replacing all 4 injectors with a set of refurbished Toyota injectors. Check out the crack that was on the injector I pulled out of cylinder 1" · **التأكيد:** sbuck (uid=1980) بتاريخ `2019-09-12T18:14:21.703`

### 26. QID `4168` — Engine Revving/Misfiring - Formerly Running Lean - No Trouble Codes Now (جزئية (تشخيص بالعزل بلا إصلاح دائم))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/4168 · السيارة: `1999 Toyota Avalon XLS (105k mi)` · الأكواد: `P0171`
- **المؤلفان والترخيص:** السؤال: [theonlylos](https://mechanics.stackexchange.com/users/891) (`uid=891`, `2012-08-19T05:24:09.910`, `CC BY-SA 3.0`) · الإجابة المقبولة [#4246](https://mechanics.stackexchange.com/a/4246): [Brian Knoblauch](https://mechanics.stackexchange.com/users/644) (`uid=644`, `2012-08-30T13:36:47.810`, `CC BY-SA 3.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 10036 (2012-08-19T05:24:09.910): كان لديه P0171 وفُحص بـVacuum Gauge وضغط الهواء وتبديل جوان السحب/حلقات، ثم عاد تذبذب السلانسيه بلا أكواد.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 1):** PH 10179 (2012-08-27T18:26:07.567): نجحت في التفتيش لكن زاد التذبذب إلى انطفاء المحرك؛ ثم C 4205 (2012-09-03).
- **دليل الفحص:** C 4205 (theonlylos, uid=891, 2012-09-03T16:11:37.750): اختبار عزل بفصل صمام EGR لعدة أيام.
- **دليل الإصلاح:** فصل صمام EGR كإجراء اختباري/عزل فقط؛ لم يُوثق استبدال أو إصلاح الصمام.
- **دليل النتيجة ومن أكّدها ومتى:** C 4205 (theonlylos, uid=891, 2012-09-03T16:11:37.750): "After a few days of driving with the EGR valve disconnected I haven't had the issue come back so it seems that that was the issue." · **التأكيد:** theonlylos (uid=891) بتاريخ `2012-09-03T16:11:37.750`
- **النقص أو القيد:** إصلاح دائم لـEGR بعد التشخيص بالعزل غير موثق.

### 27. QID `11250` — Engine missfires when accellerating first gear (ناقصة / ملتبسة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/11250 · السيارة: `2000 Chevrolet Blazer 4.3L V6 (234k mi)` · الأكواد: `P0300`
- **المؤلفان والترخيص:** السؤال: [Shelby115](https://mechanics.stackexchange.com/users/6403) (`uid=6403`, `2014-07-08T20:46:41.193`, `CC BY-SA 3.0`) · الإجابة المقبولة [#11942](https://mechanics.stackexchange.com/a/11942): [Shelby115](https://mechanics.stackexchange.com/users/6403) (`uid=6403`, `2014-08-20T16:52:59.380`, `CC BY-SA 3.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 29438 (2014-07-08T20:46:41.193): تقطيع على الغيار الأول 1500-2250 RPM عند التسارع **دون أي كود عطل أو CEL**.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 4):** PH 30714 (07-15): تغيير أسلاك البوجيهات بلا حل؛ PH 31173 (2014-07-27): ظهور P0300 لأول مرة؛ AccA 11942 PH 33118 (08-20) وPH 39830 (2014-12-21).
- **دليل الفحص:** لا يوجد اختبار فحص موثق للفاكيوم أو سبب التقطيع قبل الاستبدال.
- **دليل الإصلاح:** PH 33118 (2014-08-20): استبدال معظم خراطيم الفاكيوم عدا واحد؛ PH 39830 (2014-12-21): ذكر عبارة ملتبسة بتبديل "master-cylinder" مرتين.
- **دليل النتيجة ومن أكّدها ومتى:** PH 33118: "not 100% fixed yet, but 90% of the issues have gone away"؛ PH 39830 (Shelby115, uid=6403, 2014-12-21): غير واضح تقنيًا. · **التأكيد:** Shelby115 (uid=6403) — إفادة جزئية/ملتبسة بتاريخ `2014-12-21T01:25:57.547`
- **النقص أو القيد:** غياب الفحص المسبق، والحل المذكور في التعديل (master-cylinder) ملتبس ولا يرتبط بـP0300.

### 28. QID `65268` — Honda 2.4 VTEC (2002 CRV): Throwing code P1259 after doing a lot of work on it this weekend (ناقصة / عاد العطل)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/65268 · السيارة: `2002 Honda CR-V 2.4 VTEC (170k mi)` · الأكواد: `P1259`
- **المؤلفان والترخيص:** السؤال: [elrobis](https://mechanics.stackexchange.com/users/4509) (`uid=4509`, `2019-04-08T21:18:24.457`, `CC BY-SA 4.0`) · الإجابة المقبولة [#65320](https://mechanics.stackexchange.com/a/65320): [Ben](https://mechanics.stackexchange.com/users/14393) (`uid=14393`, `2019-04-10T21:39:19.397`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 191573 (2019-04-08T21:18:24.457): P1259 وتقطيع بعد استبدال الردياتير وفلاتر وخرطوم ناقل الحركة وغسيل المحرك.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 3):** PH 191661 (04-09): بدّل VTC solenoid assembly واختفت الأعراض مؤقتًا؛ PH 191906 (2019-04-12): عادت المشكلة بعد 3 أيام.
- **دليل الفحص:** PH 191661 (04-09): فحص بصري لمصفاة VTC (نظيفة) ورطوبة محتملة بفيشة حساس ضغط الزيت؛ C 114093 (04-12): لم يظهر العطل وقت فحص وكالة Honda.
- **دليل الإصلاح:** PH 191661 (elrobis, uid=4509, 2019-04-09): استبدال VTC solenoid assembly (Dorman).
- **دليل النتيجة ومن أكّدها ومتى:** PH 191906 (elrobis, uid=4509, 2019-04-12T17:30:13.507): "Problem has returned... after she was on the interstate for about 30-40 minutes." · **التأكيد:** elrobis (uid=4509) — أكد عودة العطل بتاريخ `2019-04-12T17:30:13.507`
- **النقص أو القيد:** العطل عاد بعد 3 أيام ولم يُحسم السبب النهائي.

### 29. QID `77147` — Chasing 05 Chevy Express Flashing Engine Light P0300 (مكتملة (متابعة < أسبوع))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/77147 · السيارة: `2005 Chevrolet Express 3500 4.8L V8 (130k mi)` · الأكواد: `P0300`
- **المؤلفان والترخيص:** السؤال: [Beefi1123](https://mechanics.stackexchange.com/users/57832) (`uid=57832`, `2020-06-02T02:35:14.673`, `CC BY-SA 4.0`) · الإجابة المقبولة [#79163](https://mechanics.stackexchange.com/a/79163): [Beefi1123](https://mechanics.stackexchange.com/users/57832) (`uid=57832`, `2020-08-07T20:54:24.213`, `CC BY-SA 4.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 222604 (2020-06-02T02:35:14.673): وميض CEL مع P0300 فوق 52 mph على الطريق السريع؛ جرّب بوجيهات/أسلاك وتنظيف MAF/TB وCrank Relearn بلا نتيجة (لا تعديلات على السؤال).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. الحل والنتيجة في AccA 79163 (PH 227567, 2020-08-07).
- **دليل الفحص:** AccA 79163 PH 227567 (Beefi1123, uid=57832, 2020-08-07T20:54:24.213): قيادة اختبارية من ميكانيكي على الطريق السريع بجهاز الفحص رصدت تقطيعًا على أسطوانات 5 و6 و8 دون اهتزاز محسوس.
- **دليل الإصلاح:** AccA 79163 PH 227567 (2020-08-07T20:54:24.213): أجرى الميكانيكي إعادة تعلم حساس الكرنك (Crank Relearn).
- **دليل النتيجة ومن أكّدها ومتى:** AccA 79163 PH 227567 (Beefi1123, uid=57832, 2020-08-07T20:54:24.213): "did another crank relearn and then it was all good. Having been less than a week ago, I'm a little skeptical, but so far so good." · **التأكيد:** Beefi1123 (uid=57832) بتاريخ `2020-08-07T20:54:24.213`
- **النقص أو القيد:** مدة المتابعة بعد الإصلاح أقل من أسبوع.

### 30. QID `87960` — Determining root cause for Renault Clio not starting (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/87960 · السيارة: `2002 Renault Clio 1.2L 16v` · الأكواد: `P0500`
- **المؤلفان والترخيص:** السؤال: [User7007](https://mechanics.stackexchange.com/users/63260) (`uid=63260`, `2022-02-25T09:00:09.257`, `CC BY-SA 4.0`) · الإجابة المقبولة [#87962](https://mechanics.stackexchange.com/a/87962): [GdD](https://mechanics.stackexchange.com/users/17594) (`uid=17594`, `2022-02-25T10:25:20.627`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 259528 (2022-02-25T09:00:09.257): عدم دوران السلف تمامًا رغم الشحن والـjump start ووجود أضواء؛ PH 259532 (10:19): كود P0500 قديم سابق للعطل.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 1):** PH 259532 (2022-02-25T10:19:15.613): توضيح أن P0500 كان موجودًا قبل مشكلة عدم التشغيل.
- **دليل الفحص:** PH 259528 وC 150670..150674: تأكيد عمل الأضواء والمساحات وعدم دوران السلف عند التوصيل؛ لم يُفحص السلف أو الريليه بالملتيميتر.
- **دليل الإصلاح:** لا يوجد إصلاح منفذ بعد الإجابة.
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: لا توجد نتيجة أو إصلاح. · **التأكيد:** غير مؤكد
- **النقص أو القيد:** كود P0500 غير مرتبط بعدم الدوران، ولا يوجد فحص كهربائي للسلف ولا إصلاح ولا نتيجة.

### 31. QID `63007` — Engine makes tapping/knocking noise all the time, won't rev correctly and has no power (مكتملة للعرض (سبب الجذر مجهول))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/63007 · السيارة: `2003 Rover 25 1.4L 16v` · الأكواد: `P0302, P0313, P0340`
- **المؤلفان والترخيص:** السؤال: [Alex](https://mechanics.stackexchange.com/users/45121) (`uid=45121`, `2019-01-22T09:44:31.267`, `CC BY-SA 4.0`) · الإجابة المقبولة [#63832](https://mechanics.stackexchange.com/a/63832): [Alex](https://mechanics.stackexchange.com/users/45121) (`uid=45121`, `2019-02-19T08:47:38.263`, `CC BY-SA 4.0` — إجابة ذاتية)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 184714 (2019-01-22T09:44:31.267): P0302/P0313 ثم صوت طرق معدني ونقص عزم مع P0340 (تغيير البخاخات/الأسلاك/البوجيهات/حساس الكامة أزال الكود دون إزالة الطرق)؛ فحص بالسماعة وغطاء التكيهات والشرارة.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 4):** PH 185280 (01-28) وPH 186450 (02-12) وAccA 63832 PH 187120 (2019-02-19): فك رأس السلندر ورصد انحناء الصمامات ثم استبدالها.
- **دليل الفحص:** PH 185280 (2019-01-28) وPH 186450 (Alex, uid=45121, 2019-02-12T12:41:09.473): فحص توقيت السير (سليم) ثم فك رأس السلندر ورصد ارتطام الصمامات بالمكابس وانحناء صمامي سحب بالعين المجردة.
- **دليل الإصلاح:** AccA 63832 PH 187120 (Alex, uid=45121, 2019-02-19T08:47:38.263): استبدال جميع الصمامات الـ16 وتنظيف الـhydraulic followers.
- **دليل النتيجة ومن أكّدها ومتى:** AccA 63832 PH 187120 (Alex, uid=45121, 2019-02-19T08:47:38.263): "everything seems fine now, it runs well, but I still don't know why pistons and valves have met." · **التأكيد:** Alex (uid=45121) بتاريخ `2019-02-19T08:47:38.263`
- **النقص أو القيد:** السبب الميكانيكي الأول لتصادم الصمامات بالمكابس لم يُعرف.

### 32. QID `79113` — Oil Pressure Warning Light on Fiat Ducato (جزئية (تداخل عاملين بلا نتيجة فحص الحساس))
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/79113 · السيارة: `2010 Fiat Ducato Maxi Multijet 120 (418k km)` · الأكواد: `P0520`
- **المؤلفان والترخيص:** السؤال: [Robert S. Barnes](https://mechanics.stackexchange.com/users/7132) (`uid=7132`, `2020-08-05T07:10:09.453`, `CC BY-SA 4.0`) · الإجابة المقبولة [#79721](https://mechanics.stackexchange.com/a/79721): [Pᴀᴜʟsᴛᴇʀ2](https://mechanics.stackexchange.com/users/4152) (`uid=4152`, `2020-09-14T10:41:24.957`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 227405 (2020-08-05T07:10:09.453): إضاءة لمبة ضغط الزيت عند تبديل الغيارات صعودًا؛ EOBD لم يُظهر أكوادًا.
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 2):** PH 227519 (2020-08-06T20:57:09.353): قراءة Launch أظهرت P0520؛ PH 229590 (2020-09-14T09:21:51.067): غسيل الكارتير + خفض مقعد السائق.
- **دليل الفحص:** PH 227519 (Robert S. Barnes, uid=7132, 2020-08-06): قراءة P0520 بماسح Launch؛ لكن نتائج اختبار الحساس والضفيرة الموعود في C 133762 لم تُذكر.
- **دليل الإصلاح:** PH 229590 (Robert S. Barnes, uid=7132, 2020-09-14T09:21:51.067): تغيير زيت وفلتر مع غسيل IPA/Naphthalene مرتين + خفض مقعد السائق لتحسين التحكم بالدبرياج.
- **دليل النتيجة ومن أكّدها ومتى:** PH 229590 (Robert S. Barnes, uid=7132, 2020-09-14T09:21:51.067): "drove another few hundred kilometers and the problem seems to have gone away." · **التأكيد:** Robert S. Barnes (uid=7132) بتاريخ `2020-09-14T09:21:51.067`
- **النقص أو القيد:** تداخل تدخلين (غسيل الزيت + خفض المقعد) وغياب نتيجة فحص الحساس/الضفيرة وتأكيد مسح P0520.

### 33. QID `77308` — 2005 VW Jetta 2.5L - Lack of power, jerking/bucking when accelerating (ناقصة)
- **الرابط والسيارة والأكواد:** https://mechanics.stackexchange.com/questions/77308 · السيارة: `2005 VW Jetta 2.5L (MK5 manual)` · الأكواد: `P0411`
- **المؤلفان والترخيص:** السؤال: [Wes](https://mechanics.stackexchange.com/users/58007) (`uid=58007`, `2020-06-13T04:53:36.560`, `CC BY-SA 4.0`) · الإجابة المقبولة [#77321](https://mechanics.stackexchange.com/a/77321): [Jupiter](https://mechanics.stackexchange.com/users/53798) (`uid=53798`, `2020-06-14T12:21:01.750`, `CC BY-SA 4.0`)
- **المعلومات المتاحة قبل الحل (`PostHistoryTypeId=2` / ما قبل التعديل):** PH 223153 (2020-06-13T04:53:36.560): ضعف تسارع وتقطيع حول 2000 RPM + P0411 (اختفى بعد تغيير flex pipe، ثم عاد التقطيع؛ ورشة العادم لاحظت خلخلة داخل الحفاز).
- **التعديلات اللاحقة (`PostHistoryTypeId=5` والتعليقات اللاحقة، عدد تعديلات السؤال = 0):** لا توجد تعديلات على السؤال. المتابعة في C 132136 (2020-06-14).
- **دليل الفحص:** C 132136 (Wes, uid=58007, 2020-06-14T21:13:20.293): فكّ صواميل الشفة قبل المحول الحفاز لتنفيس العادم فتحسّن الأداء مؤقتًا.
- **دليل الإصلاح:** C 132136: خطط لاستبدال الحفاز ("I'll take it to have the cat replaced")؛ لا يوجد سجل تنفيذ.
- **دليل النتيجة ومن أكّدها ومتى:** ناقصة: لا يوجد تأكيد بعد استبدال المحول الحفاز. · **التأكيد:** غير مؤكد
- **النقص أو القيد:** لم يُوثق تغيير المحول الحفاز ولا نتيجة التشغيل بعده.
