# Reference data for OBD-II PIDs, DTCs, and complaint/recall/TSB priors

Scope: PID definitions (J1979), generic DTC lists, manufacturer DTCs (Mitsubishi/Toyota/Hyundai-Kia), NHTSA complaints/recalls/TSBs, non-US recall data, and published uses of complaint text. Researched 27 November 2026. Items marked **UNVERIFIED** came from search snippets, aggregators or third-party pages, not from a primary page I opened.

## Which open, machine-readable DTC and PID tables exist, and what are their licenses?

### Takeaway
Two open options fit the project. OBDex (CC0 data, MIT code, 9,533 generic DTCs and 132 PIDs, English and German) is the most complete and cleanly licensed. The second option is python-OBD's DTC dictionary and PID decoders, but those are GPL-2.0-or-later, which matters if code or tables are copied into the app. Wikipedia's "OBD-II PIDs" table gives the PID formulas, such as 0x42 = (256A+B)/1000 V, under CC BY-SA 4.0. No open list covers manufacturer-specific P1xxx codes in a trustworthy way.

### Cited Findings
**OBDex (foerbsnavi/OBDex)**
- Data license: CC0-1.0 ("public domain dedication"). Code license: MIT. — [OBDex GitHub](https://github.com/foerbsnavi/OBDex)
- Contents: 9,533 generic DTCs in seven families: P0 (3,705), P2 (3,495), P3 (155), B0 (323), C0 (626), U0 (1,055) and U3 (174). It also has 132 PIDs covering Mode 01 and Mode 09. English and German are complete, and the schema accepts other ISO 639-1 keys, so an Arabic field could be added. — [OBDex GitHub](https://github.com/foerbsnavi/OBDex)
- Manufacturer codes are deliberately excluded: "Manufacturer-specific codes such as P1xxx or B1xxx stay with their makers." — [OBDex GitHub](https://github.com/foerbsnavi/OBDex)
- Provenance claimed by the page: 30,875 source links across 244 sites. These include manufacturer OBD/service documents (11,336), manufacturer service bulletins from the NHTSA archive (6,861), CARB 13 CCR §1968.2 (6,308) and patents (2,749). Forums and AI-generated pages are excluded. 770 codes rest only on regulation, patents and reference works. The page says all codes were reviewed between 9 October and 7 November 2026. — [OBDex GitHub](https://github.com/foerbsnavi/OBDex)
- Caveat: one search snippet said the GitHub sidebar showed the license as "Unknown" for the license files, while the README states CC0/MIT. I did not open the LICENSE files directly. **Partly UNVERIFIED.** — [search result pointing to OBDex](https://github.com/foerbsnavi/OBDex)
- A downstream tool, `obd-diag` on PyPI, is MIT-licensed and uses OBDex texts. **UNVERIFIED (search snippet).** — [obd-diag on PyPI](https://pypi.org/project/obd-diag)

**python-OBD (brendan-w/python-OBD)**
- The repository is licensed GPL-2.0. — [python-OBD GitHub](https://github.com/brendan-w/python-OBD)
- The `obd/codes.py` header grants "GNU General Public License, either version 2 of the License, or (at your option) any later version". It credits Donour Sizemore (2004), Secons Ltd. (2009), Peter J. Creath (2009) and Brendan Whitfield (2016), and describes the module as "derived from pyobd". — [python-OBD codes.py](https://raw.githubusercontent.com/brendan-w/python-OBD/master/obd/codes.py)
- `codes.py` holds a `DTC` dict mapping code to description. The part I read covers P0001–P0999, P0A00–P0A29 and P2000 to about P2781, roughly 1,800+ entries (I read the first 100k of 130k characters). It showed no P1/manufacturer codes, and some entries are "Reserved". — [python-OBD codes.py](https://raw.githubusercontent.com/brendan-w/python-OBD/master/obd/codes.py)
- The full command list is in the online docs ("Command Tables"). The repo page shows no release versions; installation is `pip install obd`. — [python-OBD GitHub](https://github.com/brendan-w/python-OBD)

**Wikipedia "OBD-II PIDs"**
- PID 0x42 (control module voltage) has 2 bytes, a range of 0–65.535 V, and the formula (256A + B)/1000. — [Wikipedia: OBD-II PIDs](https://en.wikipedia.org/wiki/OBD-II_PIDs)
- It lists services 01–0A: 01 current data, 02 freeze frame, 03 stored DTCs, 04 clear, 05 O2 monitor test results (non-CAN), 06 other monitor results, 07 pending DTCs, 08 control, 09 vehicle info, 0A permanent DTCs. — [Wikipedia: OBD-II PIDs](https://en.wikipedia.org/wiki/OBD-II_PIDs)
- Text license is CC BY-SA 4.0. The page attributes the standard PIDs to SAE J1979. — [Wikipedia: OBD-II PIDs](https://en.wikipedia.org/wiki/OBD-II_PIDs)

**Other lists**
- `todrobbins/dtcdb` is a CSV DTC database. An aggregator lists it as MIT, last pushed 2013. **UNVERIFIED.** — [ecosyste.ms listing](https://awesome.ecosyste.ms/projects/github.com%2Ftodrobbins%2Fdtcdb)
- `peyo/dtc-and-vin-data` and the `OBDb` GitHub organization appeared in search. I did not inspect their contents or licenses. **UNVERIFIED.** — [peyo/dtc-and-vin-data](https://www.github.com/peyo/dtc-and-vin-data); [OBDb](https://github.com/OBDb)
- I did not find a primary licensing page for Torque app PID lists. **Gap.**

### Inferences
- The best fit for a non-commercial bilingual app is OBDex as the generic table, with Arabic added as a new language key. CC0 needs no attribution, but crediting the source is still good practice. Each entry should be labelled "generic (SAE J2012 / OBDex)".
- python-OBD GPL tables can be read at runtime through the installed library without copying them. Embedding or redistributing modified tables brings GPL obligations, so that needs a license decision.
- Wikipedia PID formulas are fine to use as facts. A formula itself is generally not copyrightable, but copied tables or text require CC BY-SA attribution and share-alike. This is a legal inference, not a verified legal opinion.
- PID 0x42 is the ECU-reported supply voltage. It is not a direct battery measurement and not the scan tool's input voltage (ELM327 `ATRV`). This matches project rule 3 and REV-008, but it is inferred from the PID name and formula; no source here states it.

### Gaps
- I did not verify OBDex's actual LICENSE file contents or its Arabic coverage (none stated).
- I did not obtain python-OBD's latest PyPI version and date.
- I did not check C/B/U generic coverage beyond OBDex's stated counts.

## What does SAE J2012 (and J1979) cost or permit, which public summaries are legal to use, and what is available for manufacturer-specific codes?

### Takeaway
SAE J2012 and its Digital Annex (an Excel DTC table) are paid, organization-licensed standards. The J2012DA costs about EUR 800–840 excluding VAT through resellers. The J1979 base document and its DA cost about EUR 175–185 excluding VAT. Manufacturer-specific definitions (P1xxx) are mostly behind OEM subscription portals. For Mitsubishi P1751, the public sources conflict, so the app must say the code is manufacturer-specific and its meaning depends on the vehicle and transmission.

### Cited Findings
**SAE J2012 / J2012DA**
- DIN Media sells J2012DA (2025-10-24 edition) for EUR 898.80 incl. VAT / EUR 840.00 excl. VAT. It describes the product as an Excel DTC spreadsheet for use in the buyer organization's work processes. A newer DIN listing dated 2026-07-29 appeared without a price. — [DIN Media J2012DA](https://www.dinmedia.de/en/standard/sae-j-2012da/397054650); [DIN Media J2012DA newer listing](https://www.dinmedia.de/en/standard/sae-j-2012da/405218104)
- Standards.ie sells J2012DA_202403 for EUR 801.00 excl. VAT and the 072010 edition for EUR 623.76 excl. VAT. — [standards.ie 202403](https://shop.standards.ie/en-ie/standards/sae-j2012da-202403-1027076_saig_sae_sae_3379145); [standards.ie 072010](https://shop.standards.ie/en-ie/standards/sae-j2012da-072010-1020881_saig_sae_sae_3502954)
- SAE Mobilus lists DA revisions 2010, 2013, 2016, 2018, 2024 and 2025-10. The 2018 revision added 337 new DTCs and revised 150. The DA columns contain the same information as J2012. I did not see an SAE price. — [SAE J2012DA_202510](https://saemobilus.sae.org/standards/j2012da_202510-digital-annex-diagnostic-trouble-code-definitions-failure-type-byte-definitions); [SAE J2012DA_201812](https://saemobilus.sae.org/standards/j2012da_201812-digital-annex-diagnostic-trouble-code-definitions-failure-type-byte-definitions)

**SAE J1979 / J1979DA**
- DIN Media lists J1979 (2025-05-23) at EUR 196.90 incl. VAT / EUR 184.02 excl. VAT, 143 pages. — [DIN Media J1979](https://www.dinmedia.de/en/standard/sae-j-1979/392739101)
- A J1979-DA listing shows EUR 186.60 incl. VAT / EUR 174.39 excl. VAT; the edition is unclear. The latest DA on DIN is dated 2026-07-16 and is described as a registry of emissions/propulsion data identifiers. Standards.ie sells J1979DA_201009 for EUR 180.51 excl. VAT. — [DIN Media J1979DA](https://www.dinmedia.de/en/standard/sae-j-1979da/404714466); [standards.ie J1979DA_201009](https://shop.standards.ie/en-ie/standards/sae-j1979da-201009-1020835_saig_sae_sae_3502960)
- SAE Mobilus also lists J1979DA_202504 and J1979DA_202510. — [SAE J1979DA_202510](https://saemobilus.sae.org/standards/j1979da_202510-j1979-da-digital-annex-e-e-diagnostic-test-modes)
- ISO 15031-5 (the ISO equivalent of J1979) was not researched in this pass. **Gap.**

**Manufacturer-specific DTCs and OEM portals**
- Toyota TIS (techinfo.toyota.com) is a paid subscription with Standard, Professional Diagnostic and Security Professional tiers. MFA was rolled out on 28 Aug 2025. — [Toyota TIS](https://techinfo.toyota.com)
- Historical TIS prices: USD 400 per 365 days (Standard) and USD 1,095 per 365 days (Professional Diagnostic) in a 2015 FAQ. A 2021 Techstream Lite kit cost USD 545 with one year Professional included. **Dated, not current prices.** — [Toyota Techstream Lite FAQ (priuschat copy, 2015)](https://attachments.priuschat.com/attachment-files/2015/05/75288_tslfaqtinfo.pdf); [Toyota TSL FAQ](https://one.tis.toyota.com/techInfoPortal/staticcontent/en/techinfo/html/prelogin/docs/tslfaqtinfo.pdf)
- Mitsubishi offers several subscription options through mitsubishitechinfo.com. No prices are shown and "MEDIC" is not named. — [I-CAR RTS Mitsubishi](https://rts.i-car.com/crn-476.html)
- Hyundai/Kia OEM portals and ALLDATA/Mitchell pricing and terms were not researched in this pass. **Gap.**
- **P1751 (Mitsubishi), conflicting public descriptions:**
  - A Mitsubishi-style 2005 Lancer 2.0L chart labels "DTC 54 (P1751): A/T Control Relay System". That page republishes repair-manual content, and its licensing is unknown. — [autorepairshq P1751](https://manuals.autorepairshq.com/Mitsubishi/2005/Lancer%20L4-2.0L%20SOHC/Repair%20and%20Diagnosis/A%20L%20L%20%20Diagnostic%20Trouble%20Codes%20%28%20DTC%20%29/Testing%20and%20Inspection/P%20Code%20Charts/P1751)
  - An aggregator describes it as a TCM-detected shift solenoid / hydraulic circuit performance fault. — [go-parts P1751](https://www.go-parts.com/garage/obd-p1751)
  - RepairPal (Galant) links it to the A/T control relay, or possibly shift solenoid "B" hydraulics. — [RepairPal](https://repairpal.com/check-engine-435)
  - An owner of a 2008 Lancer reported P1751 with "Transmission service required"; no diagnosis was given. This is an anecdote. — [Reddit mirror](https://lr.eu.psf.lt/r/mitsubishi/comments/1lev8h3/lancer_2008_transmission_code_p1751)
- NHTSA hosts Mitsubishi manufacturer-communication PDFs publicly (static.nhtsa.gov/odi/tsbs/...). I did not check their relevance to P1751. — [NHTSA MC-10208827](https://static.nhtsa.gov/odi/tsbs/2022/MC-10208827-0001.pdf); [NHTSA MC-10252683](https://static.nhtsa.gov/odi/tsbs/2024/MC-10252683-0001.pdf)

### Inferences
- Buying J2012DA (about EUR 800+) is probably unnecessary for a graduation project. OBDex's CC0 generic titles are the legal alternative, and the app can cite "SAE J2012 code structure" without reproducing SAE text.
- The SAE license is for the buyer organization's work processes, so redistributing the DA table inside a public app is likely not permitted. **Inference: I did not read the SAE license terms.**
- Sites that mirror repair-manual pages (for example autorepairshq) should not be used as a data source, because their right to republish the content is unclear.
- For P1xxx codes, the app should show "manufacturer-specific, meaning not confirmed for this vehicle/transmission". If a source is used, it should be named with its model, year and transmission scope. The Lancer CVT (Jatco) case may differ from older 4-speed automatic charts. This is an inference; no source confirmed the CVT definition.
- NHTSA-hosted manufacturer communications are public documents and can serve as legal, citable references for specific manufacturer DTCs on US-market models. Applicability to Egyptian-market vehicles must be checked.

### Gaps
- I did not obtain the official SAE Mobilus price or license terms for J2012/J1979.
- ISO 15031-5 / ISO 15031-6 pricing was not researched.
- Hyundai/Kia service-info portals, ALLDATA and Mitchell pricing and terms were not researched.
- Current Toyota TIS and Mitsubishi tech-info prices were not confirmed.
- I found no authoritative Mitsubishi CVT-specific definition of P1751.

## What do the NHTSA bulk files contain, how big are they, and what are the terms of use? What are the non-US equivalents?

### Takeaway
NHTSA publishes tab-delimited flat files for complaints, recalls and manufacturer communications (TSBs). These include make/model/year, component descriptions, mileage, a free-text narrative (up to 2,048 characters for complaints), and summaries (up to 4,000 characters for TSBs, which contain only summaries, not full bulletins). The data.gov metadata marks the data "public" with no named license. Transport Canada offers an open recalls CSV. The UK DVSA bulk recall data stopped at 2017.

### Cited Findings
**Complaints (FLAT_CMPL)**
- Distributed as FLAT_CMPL.zip and as COMPLAINTS_RECEIVED_YYYY-YYYY.zip (5-year chunks by received date). Records are TAB-delimited, dates are YYYYMMDD, and the maximum record length is 2,824. — [NHTSA CMPL.txt](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt)
- It has 51 fields. Key ones: CMPLID, ODINO (may repeat across components), MFR_NAME, MAKETXT, MODELTXT, YEARTXT (9999 = unknown), CRASH, FAILDATE, FIRE, INJURED, DEATHS, COMPDESC CHAR(128) (component), VIN CHAR(11) (partial VIN), DATEA, LDATE, MILES NUMBER(7), OCCURENCES, CDESCR CHAR(2048) (narrative), CMPL_TYPE (VOQ, EWR, etc.), plus FUEL_TYPE, TRANS_TYPE (AUTO/MAN), DRIVE_TRAIN, NUM_CYLS, VEH_SPEED, tire and child-seat fields, dealer fields, PROD_TYPE, VEHICLES_TOWED_YN and VEHICLE_OPERATOR. — [NHTSA CMPL.txt](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt)
- Data-quality notes: since the May–June 2021 changes, blank numeric fields appear as zero. A May 2021 system update caused discrepancies between files posted before and after 17 May 2021. — [NHTSA CMPL.txt](https://static.nhtsa.gov/odi/ffdd/cmpl/CMPL.txt)
- data.gov metadata: rights "public", access level "public", publisher NHTSA, format text/tab in ZIP, last modified 2026-09-03. No license is named and no file size is stated. — [data.gov complaints flat file](https://catalog.data.gov/dataset/nhtsas-office-of-defects-investigation-odi-complaints-complaints-flat-file)
- Mirror on data.transportation.gov: dataset jhit-z9cc. — [data.gov complaints flat file](https://catalog.data.gov/dataset/nhtsas-office-of-defects-investigation-odi-complaints-complaints-flat-file)
- NHTSA also exposes complaints through an API (listed on data.gov). — [data.gov complaints API](https://catalog.data.gov/dataset/nhtsas-office-of-defects-investigation-odi-complaints-nhtsa-api-59171)
- A BERT study filtered to direct customer complaints and ended up with 502,445 distinct complaints. This gives a rough scale; it is not a current count. — [arXiv 2012.02558](https://arxiv.org/pdf/2012.02558)

**Recalls (FLAT_RCL)**
- TAB-delimited, maximum record length 17,108, dictionary last updated May 2025. Its 29 fields include CAMPNO, MAKETXT, MODELTXT, YEARTXT, MFGCAMPNO, COMPNAME CHAR(256), MFGNAME, BGMAN/ENDMAN, POTAFF, ODATE, INFLUENCED_BY, RCDATE, FMVSS, DESC_DEFECT CHAR(6000), CONEQUENCE_DEFECT CHAR(2000) (misspelled in the source), CORRECTIVE_ACTION CHAR(6000), NOTES, MFR_COMP_NAME/DESC/PTNO, DO_NOT_DRIVE and PARK_OUTSIDE. — [NHTSA RCL.txt](https://static.nhtsa.gov/odi/ffdd/rcl/RCL.txt)

**Manufacturer communications / TSBs (MfrComms.txt, formerly TSBS.txt)**
- Renamed from TSBS.txt on 3 May 2024. TAB-delimited. Its 14 fields are: NHTSA ID, replacement bulletin no. (deprecated), date added, TSB/Document ID CHAR(128), Mfr Communication Date, Mfr campaign ID/software version, Communication Type (SBR, SCA, WPE, OTA, EMI, OTH), Make, Model, Model Year, NHTSA Components (up to 5), Mfr Component System, Mfr Component Subsystem, and Summary CHAR(4000). The file has no full-bulletin text field. — [NHTSA MfrComms.txt](https://static.nhtsa.gov/nhtsa/downloads/Temp/MfrComms.txt)
- Full bulletin PDFs are hosted individually under static.nhtsa.gov/odi/tsbs/YYYY/MC-xxxxxxxx-0001.pdf. — [example NHTSA MC PDF](https://static.nhtsa.gov/odi/tsbs/2024/MC-10252691-0001.pdf)
- The data.gov dataset for TSBs exists. — [data.gov TSBs](https://catalog.data.gov/dataset/nhtsas-office-of-defects-investigation-odi-technical-service-bulletins-system-tsbs-downloa)
- The main NHTSA datasets page (nhtsa.gov/nhtsa-datasets-and-apis) returned HTTP 403 to automated fetch, so I could not read it. **Gap.**

**Non-US equivalents**
- Transport Canada publishes the Vehicle Recalls Database on Open Government as CSV, with JSON/XML API endpoints listed. The full CSV is at opendatatc.tc.canada.ca/vrdb_full_monthly.csv, and a separate last-60-days dataset also exists. The page I saw was dated 2024-11-20. — [open.canada.ca VRDB](https://open.canada.ca/data/en/dataset/1ec92326-47ef-4110-b7ca-959fab03f96d); [Recalls last 60 days](https://open.canada.ca/data/en/dataset/1991fef6-9dfe-40e2-a0c6-19c60ddf4a02)
- The Canadian license is the Open Government Licence – Canada. **UNVERIFIED: this comes from a third-party listing, not the primary page.** — [Apify listing](https://apify.com/agentumgroup/ca-vehicle-recalls)
- UK (DVSA): the gov.uk recalls statistical dataset is withdrawn and no longer updated; its recall files cover 2013–2017. Current per-vehicle recall lookups go through the MOT History API. DVSA's Vehicle Recalls Service is for manufacturer submissions (API / daily SFTP CSV). — [gov.uk statistical data set](https://gov.uk/government/statistical-data-sets/vehicle-safety-defect-investigations-recalls-and-collision-investigations-data-for-great-britain); [DVSA recalls service docs](https://documentation.vehicle-recalls.api.gov.uk/recalls/vehicle-recalls-service/sftp/)
- I found no Egyptian, EU-wide (Safety Gate) or Australian bulk dataset in this pass. **Gap.**

### Inferences
- NHTSA data is a US federal government work and is generally public domain in the US. The metadata says only "public", so the notes should state "public, no license named". **The public-domain status is an inference, not verified on a terms page.**
- The data is US-market only, so model and engine/transmission variants may differ from Egyptian-market cars, such as a Lancer with a CVT. Matching needs make, model, year and powertrain, and the result is a weak prior, not a diagnosis.
- Complaints are self-reported and unverified (VOQ). They work as priors for "what owners of this model report", but they do not confirm faults. That fits the rule that a code alone does not prove a broken part.
- The partial 11-character VIN in complaints contains no full VIN, but narratives may contain personal text. Keep the data local per project rule 9.

### Gaps
- Exact current ZIP sizes of FLAT_CMPL, FLAT_RCL and MfrComms were not obtained.
- Investigations (INV) flat file fields were not fetched.
- I could not read NHTSA's terms or disclaimer page (403).
- The Canadian licence was not verified on a primary page.

## Are there published uses of NHTSA complaints or TSBs to build cause rankings for symptoms or DTCs?

### Takeaway
Yes for complaint text mining in general: clustering, failure-category classification, early warning, and finding similar TSBs. However, I found no published work that ranks root causes for a given DTC or symptom from NHTSA data. The closest are failure-category classification with an LLM (a Chalmers thesis), BERT/RoBERTa on about 500k complaints, and NLP similarity search over TSBs and recalls (KBR SmarTxT).

### Cited Findings
- Latent semantic analysis was applied to NHTSA fatal/injury complaints to extract clusters of vehicle problems and trends (Human Factors, 2014). — [Human Factors 2014](https://sage.cnpereading.com/doi/10.1177/0018720813519473); [abstract](https://read.qxmd.com/read/25277026/text-mining-to-decipher-free-response-consumer-complaints-insights-from-the-nhtsa-vehicle-owner-s-complaint-database)
- An ESV paper builds an unsupervised early-warning framework (Cohen's d indicator) on NHTSA complaints plus forum posts. It uses LLMs to summarize narratives and pairs 15,490 events. — [NHTSA ESV26-289](https://static.nhtsa.gov/esv/pdf/ESV/Proceedings/28/ESV26-289.pdf)
- KBR's SmarTxT is an NLP tool that finds defect trends and similar records in NHTSA TSB and recall text. — [KBR SmarTxT](https://www.kbr.com/en/document/4151)
- A Chalmers master's thesis used Claude v2 to classify NHTSA complaint fault descriptions into failure categories and compared it with traditional ML. It found the LLM accurate "up to a certain level of complexity". Whether DTCs were inputs is unknown. — [Chalmers thesis](https://odr.chalmers.se/items/b79a05af-5f92-4fc4-9ad2-49efbad7bd31)
- A study tested pre-trained language models (BERT/RoBERTa) as knowledge bases on 502,445 NHTSA complaints. — [arXiv 2012.02558](https://arxiv.org/pdf/2012.02558)
- Zhang et al. (Virginia Tech) built a probabilistic model of critical product defects from complaint text. Abrahams et al. did defect discovery from complaints. — [VT paper](https://vtechworks.lib.vt.edu/bitstream/handle/10919/64902/ZhamgQiaoTangFanFoxWang201603.pdf;sequence=1); [Abrahams defect research](https://mba.vt.edu/content/dam/mba_vt_edu/Abrahams-defect-research.pdf)
- A paper detects emerging reliability issues from complaint topics. — [arXiv 1607.07745](https://arxiv.org/pdf/1607.07745)
- Das et al. (TRR 2018) applied text mining and empirical Bayes data mining to 67,201 injury/fatality complaints. — [Das et al. TRR](https://subasish.github.io/ait_lab/pdfs/2018%20(A)%20Das%20TRR%20Vehicle%20Consumer%20Complaint%20Reports.pdf)
- Mehrotra and Roberts identified themes in owner complaints and fatality reports. — [TRID 1496773](https://trid.trb.org/view/1496773)

### Inferences
- A defensible project use is a per-model "reported component frequency" prior, such as COMPDESC counts by make/model/year/transmission. Mentions of the DTC string can be extracted from CDESCR and TSB Summary, since owners often quote codes. The output should be shown as "owners of similar US-market cars reported...", not as a diagnosis.
- Any learned ranking must split data by vehicle/complaint before evaluation (rule 5). It should also be shown separately from confirmed-diagnosis cases, because complaint labels are not verified root causes.

### Gaps
- I found no published method or benchmark for DTC-to-cause ranking from NHTSA data.
- I did not check whether these papers released code or labelled data.
