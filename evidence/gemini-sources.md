# مصفوفة أدلة المصادر الرسمية للمشروع الشخصي (`evidence/gemini-sources.md`)

مرجع التسليم: `MSG-007` و`MSG-008` و`MSG-010` · تاريخ التوثيق: 30 نوفمبر 2026 (فحص حي مباشر عبر المتصفح للمصادر الرسمية، بدون تجاوز بوابات مدفوعة أو CAPTCHA).

> **قاعدة الفصل الأساسية (`01-PROJECT-PLAN-AR.md` §10):** وجود خيار في دليل مالك جامع (موسوم بـ `if equipped` / `*`) أو في سوق آخر **لا يثبت** دعمه في سيارة محددة. تفصل المصفوفة أدناه بين: (1) إعداد يضبطه المالك من شاشة/أزرار السيارة بلا أداة، (2) ميزة متوقفة على عتاد المصنع (`if equipped`)، (3) إعداد محصور بالوكيل/أداة الخدمة (`KDS`/`GDS`/`Techstream`)، و(4) ما يظل مجهولًا حتى القراءة الموثقة للوحدة أو مرجع صيانة مرخّص.

---

## 1. ملخص المصادر الرسمية المفحوصة عبر الأسواق والماركات

| الماركة | الموديل / السنة | السوق | المصدر الرسمي والرابط | الترخيص / الوصول | تصنيف النطاق |
|---|---|---|---|---|---|
| **Kia** | Sportage (`QLS`, 2021) | **الكويت** (`countryCode=D08`) | بوابة كيا الكويت (`https://www.kia.com/kw/owners/manuals-guides.html`) ← [WebHelp EN](https://ownersmanual.kia.com/manual/Sportage?projCode=QLS&year=2021&langCode=en_GB&countryCode=D08&content=ownersmanual) ([index](https://ownersmanual.kia.com/full_webhelp/QLS/2021/en_GB/index.html), `20210524004816374_UH88RIE6.pdf`) و[PDF AR](https://ownersmanual.kia.com/full_pdf/QLS/2021/ar_AA) (`pdfDocId: D202503140035`) | عام بلا تسجيل/VIN (بروشور 2021 غير منشور على `kia.com/kw`) | دليل مالك جامع للشرق الأوسط/الكويت |
| **Hyundai** | TUCSON (`NX4e`, 2023) | **المملكة المتحدة UK** (`countryCode=C21`) | [بوابة هيونداي UK](https://ownersmanual.hyundai.com/main?langCode=en_UK&countryCode=C21) ← [دليل TUCSON 2023](https://ownersmanual.hyundai.com/manual/TUCSON?projCode=NX4e&year=2023&langCode=en_UK&countryCode=C21&content=pdfDownload) ← [PDF مباشر (752 ص)](https://ownersmanual.hyundai.com/full_pdf/NX4e/2023/en_UK) | عام بلا تسجيل/VIN | دليل مالك رسمي لسوق UK |
| **Toyota** | Corolla Hybrid Hatchback (`PZ49X-12T06-EN`, 2024) | **المملكة المتحدة / أوروبا UK-EU** | [بوابة تويوتا UK](https://www.toyota.co.uk/customer/manuals) ← [عارض HTML](https://customerportal.tweddle-aws.eu/content?id=3114add9-1bf7-465a-88bd-4be6bcd96ee9&publicationType=OM) و[PDF مباشر (648 ص)](https://customerportal.tweddle-aws.eu/pdf/PZ49X-12T06-EN?modelType=Corolla%20Hybrid%20Hatchback&lineOffDate=2024-01-08) | عام بلا تسجيل/VIN | دليل مالك رسمي + جدول تخصيص مالك مقابل وكيل |
| **Toyota** | RAV4 (`AXAA54R, MXAA52R`, Mar–Oct 2023) | **أستراليا AU** *(مصدر بوابة إضافي)* | [بوابة تويوتا أستراليا](https://www.toyota.com.au/owners/manuals) ← [صفحة RAV4](https://toyotamanuals.com.au/document/landing_page/rav4-owners-manual-oct-22-current) ← [PDF عارض](https://toyotamanuals.com.au/docs/rav4-owners-manual-oct-22-current/) | عرض عام للمتصفح (PDF غير قابل للطباعة بعد الموافقة) | دليل مالك رسمي لسوق أستراليا |
| **Kia Service** | بوابات الصيانة والبرمجة (`KDS`/`GDS`/`IBU`/`BCM`) | **أوروبا/عام (`kia-hotline`) وأمريكا فقط (`kiatechinfo`)** | [KIA GSW](https://www.kia-hotline.com/) ([TourGuide](https://www.kia-hotline.com/euro5/jsp/tourguide.tiles)) و[KGIS US](https://kiatechinfo.snapon.com/) | **مغلقة باشتراك مدفوع وتسجيل دخول** (وKGIS أمريكا فقط + CAPTCHA) | عائق موثق لتكويد الوحدات وأكواد `UDS` |

*(ملاحظة مقارنة مع الموجود في `owner_options.json`: فورد `F-150 2024 US` ومازدا `CX-5 2024 US` تغطيان السوق الأمريكي فقط؛ المصادر الثلاثة أعلاه تغطي الكويت وUK/أوروبا وأستراليا.)*

---

## 2. مصفوفة الأدلة التفصيلية: قائمة المالك مقابل العتاد مقابل تكويد الوحدة/الوكيل

| الماركة والسوق والموديل | الميزة / الوظيفة | القسم والصفحة في الدليل الرسمي | التصنيف | الآلية والأداة المطلوبة | قيود التجهيز (`if equipped`) وما نجهله |
|---|---|---|---|---|---|
| **Kia Sportage 2021** (الكويت `D08`) | **نور الشبورة الأمامي** (`Front fog light`) | Sec 4 *Lighting*, ص `4-145` (`p=239`), مؤشر ص `4-107` (`p=201`) | **عتاد ومفتاح ذراع** (ليس في `User Settings`) | مفتاح الذراع بعد `parklight`؛ لا توجد أداة أو خيار قائمة | موسوم `(if equipped)`؛ لا يثبت الدليل وجود المصابيح/الذراع أو دعم أي تكويد `OBD` |
| **Kia Sportage 2021** (الكويت `D08`) | **نور الشبورة الخلفي** (`Rear fog light`) | Sec 4 *Lighting*, ص `4-146` (`p=240`), مؤشر ص `4-107` (`p=201`) | **عتاد ومفتاح ذراع** (ليس في `User Settings`) | مفتاح الذراع مع `Ignition ON` + المصابيح الأمامية/الشبورة الأمامية | موسوم `(if equipped)`؛ نجهل تجهيز الفئة ومعرّف `IBU`/`BCM` |
| **Kia Sportage 2021** (الكويت `D08`) | **إضاءة الترحيب والمرايا** (`Welcome Mirror/Light`) | Sec 4 *User settings > Convenience* ص `4-85` (`p=179`), *Welcome system* ص `4-159` (`p=253`) | **قائمة مالك** (شاشة العدادات) | أزرار المقود `MODE/MOVE/OK` عند الوقوف و`P`/`N`؛ لا أداة | موسوم `(if equipped)`؛ نجهل وجود المرايا/الأعتاب المضيئة في الفئة دون فحص |
| **Kia Sportage 2021** (الكويت `D08`) | **وميض الإشارة بلمسة** (`One Touch Turn Signal`) وتأخير المصابيح (`Head Lamp Delay`) | Sec 4 *User settings > Light* ص `4-85` (`p=179`), *Escort* ص `4-140` (`p=234`), *Lane change* ص `4-145` (`p=239`) | **قائمة مالك** (شاشة العدادات) | `Off / 3 / 5 / 7` ومضات، و`Head Lamp Delay` عبر `User Settings` | وظيفة اللمسة الواحدة موسومة `(if equipped)` |
| **Kia Sportage 2021** (الكويت `D08`) | **القفل/الفتح التلقائي للأبواب** (`Automatic Lock/Unlock`) | Sec 4 *User settings > Door/Tailgate* ص `4-84` (`p=178`), ص `4-24` (`p=118`) | **قائمة مالك** (شاشة العدادات) | `Enable on Speed (>15 km/h)` / `Shift`، و`Vehicle Off` / `Driver Door` / `Shift to P` | خيار القفل/الفتح على النقلة مشروط بـ AT/DCT |
| **Kia Sportage 2021** (الكويت `D08`) | **مسّاحة خلفية تلقائية مع R** (`Auto rear wiper`) وتذكير الصيانة | Sec 4 *Convenience / Service interval* ص `4-85`–`4-86` (`p=179`–`180`), ص `4-74`–`4-75` | **قائمة مالك** (شاشة العدادات) | صندوق اختيار وتصفير (`OK` > 5 ث) | موسوم `(if equipped)` |
| **Hyundai TUCSON 2023** (UK `C21`) | **نور الشبورة الخلفي** (`Rear fog lamp`) | Ch 5 *Exterior lights* ص `5-60` (PDF `220`), مؤشر ص `4-25` (PDF `133`) | **عتاد ومفتاح ذراع** (لا شبورة أمامية في هذا الدليل) | مفتاح ذراع الإضاءة مع تشغيل المصابيح الأمامية | موسوم `(if equipped)`؛ نجهل فئة السيارة ورمز `IBU` |
| **Hyundai TUCSON 2023** (UK `C21`) | **الإضاءة والأبواب والراحة** (`One Touch Turn Signal`, `Headlight Delay`, `Ambient Light`, `Auto Lock/Unlock`, `Two Press Unlock`, `Welcome Mirror/Light`, `Auto Rear Wiper`) | Ch 4 *User settings mode* ص `4-38`–`4-45` (PDF `146`–`153`), Ch 5 ص `5-18`, `5-20`, `5-59`–`5-69` | **قائمة مالك** (شاشة الترفيه `Setup > Vehicle` أو العدادات) | إذا توفرت شاشة الترفيه تصبح قائمة العدادات غير مدعومة وتُستخدم الشاشة (`ص 4-38`) | الإضاءة المحيطية والباب الكهربائي وHBA موسومة `(if equipped)`؛ لا يوثّق الدليل تكويد وحدة `KDS` |
| **Toyota Corolla HEV 2024** (UK/EU `PZ49X-12T06-EN`) | **مفتاح الشبورة الخلفية / الأمامية والخلفية** (`Fog light switch*`) | Sec 4-3 *Operating the lights and wipers* ص `224` (و`Automatic light off` ص `213`–`216`) | **عتاد ومفتاح ذراع** (نوعان من المفاتيح: خلفي فقط أو أمامي+خلفي) | تشغيل بمفتاح الذراع؛ ليس ضمن جدول التخصيص البرمجي | موسوم `* : If equipped`؛ لا يتغير من `User` ولا من جدول `Dealer` |
| **Toyota Corolla HEV 2024** (UK/EU `PZ49X-12T06-EN`) | **حساسية حساس الضوء**، **زمن إطفاء الإضاءة الداخلية**، **وميض قفل الريموت**، **Smart entry & 2-step unlock**، **الباب الخلفي الكهربائي** | Sec 8-2 *Customizable features* ص `514`–`528` (صفحات `518`–`527`) | **قائمة مالك** (عمود **[A]** شاشة الصوت أو **[B]** أزرار العدادات، وأغلبها متاح أيضًا عند **[C]** الوكيل) | شاشة السيارة `[A]` أو أزرار المقود `[B]` بلا أداة خارجية | بعض البنود مثل الباب الخلفي `*` وحساسية الضوء `*` مشروطة بالتجهيز |
| **Toyota Corolla HEV 2024** (UK/EU `PZ49X-12T06-EN`) | **زمن تأخير إطفاء المصابيح الأمامية (`Extended Headlight Lighting` 30–120 ث)**، **إعدادات `AHS` الستة**، **مؤقت الإضاءة المحيطية وأضواء الأبواب/الأكواب**، **إقفال الأبواب بعد 30–120 ث**، **طيّ المرايا التلقائي**، **تشغيل النوافذ وفتحة السقف بالمفتاح** | Sec 8-2 *Customizable features* ص `518`–`527` | **تعديل مركز خدمة / وحدة فقط (`[C]` = Dealer / repairer ONLY)** | عمود `[A]=—` و`[B]=—` و`[C]=O`؛ يتطلب أداة صيانة/وكيل Toyota (مثل `Techstream`/أداة مؤهلة) | يثبت الدليل أن هذه الوظائف **ليست** في قائمة المالك، لكنه لا ينشر أرقام وحداتها (`BCM`/`ECU`) أو أوامر `UDS` |

---

## 3. ما نجهله حاليًا (العوائق الموثقة قبل أي تعديل فعلي)

1. **غياب جداول تجهيز الفئات (`Trim / VIN Option Codes`)** على المواقع العامة لكيا الكويت وهيونداي UK وتويوتا UK/AU: لا يكفي دليل المالك لإثبات وجود تجهيز موسوم بـ `if equipped` / `*` على سيارة مستخدم بعينها.
2. **غياب جداول الوحدات وأكواد الكتابة (`ECU / IBU / BCM / Variant Coding / UDS DIDs`):** بوابات المصنّعين الخاصة بالصيانة (`kia-hotline.com` و`KDS` و`kiatechinfo.snapon.com`) مغلقة باشتراك مدفوع، ولم تنشر Toyota أو Hyundai أرقام/إصدارات الـECU أو بايتات التكويد في أدلة المالك العامة.
3. **الخلاصة التشغيلية للمشروع الشخصي:**
   - أي خيار موثق كـ **قائمة مالك** (`User Settings` / `[A]` / `[B]`) يُعرض للمستخدم مع خطوات ضبطه من السيارة نفسها دون أوامر `OBD`.
   - أي خيار **موسوم `if equipped`** بلا إثبات فحص/VIN يظل `unconfirmed` حتى التحقق من التجهيز الفعلي (`REV-045`).
   - أي خيار **تعديل وحدة/وكيل (`[C]` أو خارج قائمة المالك)** يظل **ممنوع الكتابة** في المحاكي والمنتج حتى يتوفر مرجع صيانة مرخّص يحدد الوحدة وإصدارها والأداة وإجراء الاسترجاع.

---

## 4. فحص أول إعداد راحة ذي تكامل رسمي متاح والدليل المفقود (`MSG-012`)

> **الخلاصة:** لا يوجد حتى الآن إعداد راحة واحد في السيارات المفحوصة يمتلك تكامل كتابة رسمي عام ومكتمل الأركان يسمح بالتنفيذ الحي من أداة طرف ثالث دون اشتراك مصنّع مرخّص؛ أقرب مرشح موثّق رسميًا في دليل المالك هو إعدادات **[C]** في **Toyota Corolla Hybrid 2024 (UK)**، مع تحديد الدليل المفقود أدناه بدقة لكل مرشح.

| الحقل | **Toyota Corolla Hybrid 2024 (`UK / EU`)** *(المرشح الأقرب)* | **Ford F-150 2024 (`US`)** | **Kia Sportage 2021 (`Kuwait`) / Hyundai TUCSON 2023 (`UK`)** |
|---|---|---|---|
| **إعداد الراحة المرشح** | بنود **[C] Dealer / repairer ONLY** في Sec 8-2 (ص `518`–`527`): تأخير المصابيح `30–120ث`، طيّ المرايا التلقائي، فتح/قفل النوافذ بالمفتاح | `Autolock` / `Auto-Relock` في وحدة الجسم (`BCM`) | تفعيل/تخصيص وحدات الراحة خارج `User Settings` |
| **الوحدة المعمارية** | `Main Body ECU` / `BCM` عبر UDS (`ISO 14229`) على CAN/CAN-FD | `BCM` (عنوان CAN التقليدي `0x726` / `0x72E`) | `IBU` / `BCM` / `CLU` |
| **إصدار الوحدة الفعلي** | **مفقود** (لا ينشر دليل المالك `Part#` أو `SW Version` لسيارة معيّنة) | **مفقود** (يختلف حسب الفئة وسلسلة البناء) | **مفقود** (يتطلب قراءة فعلية عبر `0x22 F187/F195`) |
| **الأداة الرسمية** | **Toyota Global Techstream (`GTS+` / `Techstream Lite`)** | **Ford Diagnostic and Repair System (`FDRS`)** | **Kia `KDS 2.0` / Hyundai `GDS Smart`** |
| **شرط الوصول والترخيص** | اشتراك مهني في `TIS` (`techinfo.toyota.com` / `toyota-tech.eu`) + محوّل `VIM` معتمد (مثل `Mongoose-Plus MFC3`) + اعتماد `NASTF/VSP` للوظائف الأمنية | اشتراك `Ford PTS / FDRS` + واجهة `VCMM` معتمدة؛ بوابة `motorcraftservice.com/AsBuilt` مقفولة بتسجيل دخول | اشتراك مدفوع في `kia-hotline.com` أو `kiatechinfo.snapon.com`؛ وموديلات 2018+ ذات بوابة `ICU` قد تمنع تعديل العداد عبر `OBD-II` |
| **آلية الكتابة والقراءة اللاحقة** | جلسة `GTS+` (`0x10` ثم `0x22`/`0x2E` أو `0x31`) داخل البرنامج المرخّص فقط؛ لا تنشر Toyota خريطة `DID` أو صيغة قراءة ما بعد التعديل علنًا | حزم As-Built وPMI عبر خادم FDRS المرتبط بالـVIN؛ لا توجد مواصفة رسمية عامة لخرائط `726` أو قراءة/استرجاع `0x2E` لطرف ثالث | جلسة `KDS/GDS Smart` (`S/W Management -> Variant Coding`) وأكواد نشرات TSB؛ مغلقة ولا توجد خرائط UDS علنية موثّقة |
| **الدليل المفقود بدقة** | (1) رقم القطعة وإصدار سوفتوير الوحدة المطابق لسيارة محددة، (2) مواصفة `DID`/`Routine` والقراءة اللاحقة الرسمية خارج `TIS`، (3) تحقق ميداني على سيارة حقيقية | (1) مواصفة رسمية مفتوحة لـ `BCM 726` وإصدار SW، (2) مرجع `0x27` رسمي متاح، (3) تجربة قراءة/استرجاع ميدانية | (1) مرجع `KDS/TSB` مفتوح أو مرخّص يطابق رقم قطعة `IBU`/`BCM`، (2) أوامر القراءة والكتابة والاسترجاع، (3) تجربة ميدانية |

