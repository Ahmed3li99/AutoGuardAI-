# Similar projects to an offline, read-only OBD-II diagnosis assistant, and the datasets they use

Scope note: researched 27 Nov 2026 with web search and fetches of primary pages (16 tool calls). Several publisher pages (Springer, MDPI) blocked the fetch, so details from them are taken from search snippets and are marked "unverified". Already-known datasets (carOBD, VED, DieselOBD, APMonitor Ford/Chrysler, KIT 10.35097/1130, LEVIN) are only mentioned where others re-use them.

## Q1. Open-source ELM327/OBD-II apps and libraries with reusable PID tables, DTC tables or vehicle profiles, and their licenses

### Takeaway
OBDb is the only open source found that publishes per-vehicle profiles at scale (JSON signal sets, organised by make/model, CC BY-SA 4.0, a share-alike licence). The main apps and libraries (python-OBD under GPL-2.0, AndrOBD under GPL-3.0) are copyleft. The only explicitly permissive DTC tables found are small or stale (OBDex, said to be CC0/MIT but the sidebar disagrees; dtcdb, MIT, last updated 2013). The openpilot ecosystem (opendbc, commaCarSegments, both MIT) covers raw CAN, not OBD-II PIDs or DTCs.

### Cited Findings
- **OBDb** (https://github.com/OBDb): "Community documentation for on-board diagnostics (OBD) parameters, scalings, and diagnostic trouble codes (DTCs)". It is sponsored by Clutch Engineering and its Pelican app is the frontend. The org lists 898 repositories; how many of them are vehicle profiles is not stated. Vehicle repos hold JSON signal sets under `signalsets/v3/` (`default.json` plus year-range overrides such as `2012-2020.json`). It has a `SAEJ1979` repo for standard PIDs and a `.schemas` repo. The documentation and vehicle repos are CC BY-SA 4.0, and modified signal definitions must be shared under the same licence. The code licence is not stated on the org page. The page asks anyone shipping a product with OBDb data to contact the maintainers first, because volunteer values "can be wrong". — [OBDb GitHub org](https://github.com/OBDb)
- **python-OBD** (https://github.com/brendan-w/python-OBD): GPL-2.0. The repo front page names only a few Mode 01 commands and links to external docs. The Releases section is empty on the page. Whether there is a DTC description table (e.g. `codes.py`) was not confirmed from the page: unverified. — [python-OBD](https://github.com/brendan-w/python-OBD)
- **AndrOBD** (https://github.com/fr3ts0n/AndrOBD): GPL-3.0, on F-Droid. It offers customisable "PID data items" and "data conversions", and fault-code descriptions translated through Weblate. Plugins include MQTT publisher, GpsProvider and SensorProvider; no vehicle-specific plugins are listed. It records, saves and loads live data and exports CSV. — [AndrOBD](https://github.com/fr3ts0n/AndrOBD)
- **OBDex** (https://github.com/foerbsnavi/OBDex): about 9,533 generic DTC entries plus PID files as static JSON. The description says the data is CC0 and the tooling MIT, but the GitHub sidebar showed the licence as "Unknown", so this is unverified. There are no manufacturer-specific codes. — [search listing for OBDex](https://github.com/foerbsnavi/OBDex)
- **dtcdb** (todrobbins/dtcdb): CSV DTC list, MIT, last push 2013. — [ecosyste.ms entry](https://awesome.ecosyste.ms/projects/github.com%2Ftodrobbins%2Fdtcdb)
- **dtc-and-vin-data** (peyo): JSON DTCs (generic plus some Toyota, Honda and GM codes) and WMI/VIN data. No licence was shown and it is marked in progress. — [peyo/dtc-and-vin-data](https://www.github.com/peyo/dtc-and-vin-data)
- **OBDIICodes** (fabiovila): DTCs as JSON and a C header. Licence not shown in the results: unverified. — [relatedrepos listing](https://relatedrepos.com/gh/fabiovila/OBDIICodes)
- **opendbc** (https://github.com/commaai/opendbc): MIT. It holds DBC files (`opendbc/dbc/`), a CAN parse/build library, and `fingerprints.py` ("database of ECU firmware versions for identifying car models"). The page mentions no OBD-II PIDs and no DTC tables. — [opendbc](https://github.com/commaai/opendbc)
- **commaCarSegments** (https://huggingface.co/datasets/commaai/commaCarSegments): MIT. Raw CAN from openpilot users: 188,883 segments, about 3,148 h, about 299 GB. The page is inconsistent on vehicle coverage: the platform table lists 230 platforms, while the intro says "over 300 different production vehicles". No fault labels are mentioned. — [commaCarSegments on Hugging Face](https://huggingface.co/datasets/commaai/commaCarSegments)
- Commercial, not reusable: MOTOR DTC data (XML/JSON/BSON via REST, paid) — [MOTOR](https://motor.com/products-services/data-products/diagnostic-trouble-codes). MechanicDB DTC plus repair-cost lookup is commercial; the vendor says a free 90-code sample exists on GitHub and Kaggle (not verified) — [Apify listing](https://apify.com/dataengineered/obd2-dtc-code-repair-lookup).

### Inferences
- For a non-commercial academic app, OBDb signal sets are the most useful reusable vehicle-profile source. CC BY-SA 4.0 requires attribution and share-alike for any modified definitions, and the maintainers warn that values may be wrong, so each one needs checking against a real log (AGENTS.md rule 1).
- Copying tables from python-OBD (GPL-2.0) or AndrOBD (GPL-3.0) into the app would bring copyleft obligations; reading them as references is safer.
- opendbc and commaCarSegments matter only if the project ever reads raw CAN. The app uses ELM327 OBD-II requests, so their direct value is low. opendbc's firmware fingerprints are a different kind of vehicle identity than a VIN.

### Gaps
- OBDb: number of vehicle profiles, whether DTC files exist per vehicle, and the code licence. Not visible on the org page; individual repos were not opened.
- OBDex: the real licence file contents. GitHub showed "Unknown".
- python-OBD: whether a DTC description table ships in the package. Not shown on the repo front page.
- No open "Car Scanner-like" or "OBD Auto Doctor alternative" app with a published vehicle-profile catalog was found beyond AndrOBD and OBDb/Pelican. The Pelican app's own licence was not checked.

## Q2. Published papers (2018-2026) on OBD-II / CAN anomaly detection or fault diagnosis for passenger cars using public data with many vehicles

### Takeaway
No public dataset was found that labels real (non-injected) faults across many passenger cars. The public multi-vehicle datasets are either driving/energy logs without fault labels (VED, already known, about 383 cars), or CAN intrusion sets with injected attacks and only a few vehicles. A 2025 Sensors review of OBD-II ML shows most studies use 1 to 5 vehicles, mostly private data. The largest fleets in that review are heavy trucks with emissions data, not passenger-car faults.

### Cited Findings
- **VED (already known).** The original arXiv paper says "383 personal cars" in Ann Arbor. That differs from the 384 in our notes, so it needs checking against the repo. — [VED arXiv 1905.02081](https://arxiv.org/pdf/1905.02081)
- **Sensors 2025 review**, "A Review of OBD-II-Based Machine Learning Applications for Sustainable, Efficient, Secure, and Safe Vehicle Driving". Studies it covers, with their vehicle counts: Yen 2021, 3 cars (Mazda 3, Mitsubishi Lancer, Toyota Vios). Abediasl 2024, 4 fleet vehicles. Eissa 2023, 2 Nissan Leaf models with 20 drivers. Kabir 2023, 1 car. Rykala 2023, 1 car. Rivera-Campoverde 2024, 3 vehicles. Wang 2024, 5 light-duty gasoline vehicles. Larger fleets are heavy trucks: Fan 2024, 162 trucks; Wang 2024, 3,792 trucks; Li 2024, 21 N3 vehicles. In the portion read, the only public dataset with a URL was the Rettore vehicular trace (2 petrol cars, rettore.com.br/public_data/vehicular-trace/). The only fault-like study was Ge 2023: malfunctioning or tampered SCR on 4 heavy-duty diesel vehicles, and whether the faults were induced is not stated. No visible study says it splits train and test by vehicle. Li 2024 reports that about 43% of tested vehicles gave unreliable OBD NOx data. — [PMC12251678](https://pmc.ncbi.nlm.nih.gov/articles/PMC12251678/) (only the first 100k of 252k characters were read)
- **can-train-and-test** (arXiv 2308.04972): CAN data from four vehicles made by two manufacturers, with nine **injected** attacks (from DoS to gear spoofing to standstill). Attacks are equivalent across vehicles so that generalisation to other models can be tested. No real faults are mentioned. Dataset URL and licence are not shown on the abstract page. — [arXiv 2308.04972](https://arxiv.org/pdf/2308.04972)
- **Electronics 2025, 14(22):4488**, "Development and Validation of an Explainable Hybrid Deep Learning Model for Multiple-Fault Diagnosis in Intelligent Automotive Electronic Systems". According to the search snippet, it has 36,847 fault samples over 12 fault types, built partly from **fault-injection tests** on physical vehicles of multiple brands and models. Data availability, vehicle count and split could not be verified because MDPI returned 403. — [doi 10.3390/electronics14224488](https://doi.org/10.3390/electronics14224488)
- **Springer 2025** (Information Retrieval Journal, s10791-025-09823-8), "Automated vehicle fault diagnosis and report generation using hybrid machine learning with multi-step RAG approach". It predicts DTCs from engine parameters with RF, SVM, DT and gradient boosting (XGBoost best), then generates a report with GPT-4o. According to a search snippet it uses a Kaggle dataset "OBDII-DS3" (owner cephasax). Not verified: the paper page redirected to a login, and the Kaggle dataset was not found in two searches. Vehicle count, real vs injected labels and split are unknown. — [Springer link](https://link.springer.com/article/10.1007/s10791-025-09823-8)
- **NEW: Edge Impulse "OBDII ELM Bluetooth Dataset"** (public project 767694). Signals: RPM, pedal input %, MAF g/s and NOx ppm at 2 Hz, logged through ELM327 Bluetooth. Two labels, `airleak_nox` and `healthy`. 230 labelled samples, about 40 min in total, BSD 3-Clause Clear. Neither the vehicle model and count nor whether the air leak was real or induced is stated. It is linked to a 2024 IECON paper by E. Jordan et al. (not opened). — [Edge Impulse project](https://studio.edgeimpulse.com/public/767694/live)
- **NEW: CAN-Modes** (IEEE DataPort): OBD CSV and DBC-decoded files from real cars in different driving situations. Vehicle count and licence were not read. — [IEEE DataPort automotive-security keyword page](https://ieee-dataport.org/keywords/automotive-security)
- **Re-use of known datasets.** A GitHub project, AI-BASED-CAR-FAULT-DIAGNOSIS, uses carOBD as 1 Hz logs of normal driving with no fault labels and **injects** faults onto real trips. It says no public dataset labels real faults. — [Sashankdeva/AI-BASED-CAR-FAULT-DIAGNOSIS](https://github.com/Sashankdeva/AI-BASED-CAR-FAULT-DIAGNOSIS). DieselOBD (already known) is re-listed by search as real diesel vehicles logged with an ANCEL ELITE 610, with DTCs, a "limited" number of vehicles, and binary and multi-label fault diagnosis. — [AbouAbdallah-Lounis/OBD-Dataset](https://github.com/AbouAbdallah-Lounis/OBD-Dataset)
- Another 2025-26 study (ResearchGate, "A low-cost cloud-based vehicle diagnostic system using OBD-II data") was evaluated on data from 2 real vehicles. — [ResearchGate](https://www.researchgate.net/publication/414130137_A_LOW-COST_CLOUD-BASED_VEHICLE_DIAGNOSTIC_SYSTEM_USING_OBD-II_DATA_FOR_REAL-TIME_FAULT_MONITORING)

### Inferences
- The project's own planned evaluation (split by vehicle and session, injected faults reported separately from confirmed ones; AGENTS.md rule 5) is stricter than most of the published work found.
- VED and commaCarSegments are the only public sources with hundreds of vehicles. Neither has fault labels, so they can support "normal range" or false-alarm estimates across vehicles but not fault-detection accuracy.
- The Edge Impulse air-leak set is the only public ELM327-sourced set found with a fault label. It is tiny and its fault origin is unknown, so at most it is a smoke test.

### Gaps
- The OBDII-DS3 Kaggle dataset, the 4488 paper's data availability, and the IECON 2024 Jordan et al. paper could not be opened (login wall, 403, or not searched).
- The remaining 60% of the Sensors review, including its dataset-gap section, was not read.
- No paper was found that uses VED for fault or anomaly detection with a held-out-vehicle split. One search turned up no such paper.

## Q3. Projects combining DTCs, sensor data and owner complaints to rank causes, and their knowledge sources

### Takeaway
Recent work (2025-26) pairs knowledge graphs or RAG with LLMs for automotive diagnosis. Their knowledge comes from diagnostic dialogues, maintenance documents or OEM fault data, which seem to be private. No public benchmark was found that maps owner complaints plus DTCs plus sensor data to verified causes. NHTSA/ODI complaint narratives are the main public complaint text, but their labels are filer-chosen components, not expert diagnoses.

### Cited Findings
- **Electronics 2025, 14(21):4180**, "An Automotive Fault Diagnosis Framework Based on Knowledge Graphs and Large Language Models". It builds a knowledge graph from cleaned automotive fault-diagnosis dialogues with "fault–symptom–solution" relations. It offers a knowledge-base retrieval mode and an LLM retrieval mode, and identifies key parameters after a fault match to form an initial state table. Whether the source dialogues are public was not verified. — [doi 10.3390/electronics14214180](https://doi.org/10.3390/electronics14214180)
- **Applied Sciences 2025, 15(7):4034**: a RAG system (ChatGLM3-6B plus knowledge graph) for new-energy-vehicle fault information retrieval, covering 122 fault categories. Data source availability was not verified. — [doi 10.3390/app15074034](https://doi.org/10.3390/app15074034)
- **ScienceDirect 2026, GIE-AFD**: an LLM extracts entities and relations from maintenance documents to build a fault-diagnosis knowledge graph for automotive parts, with a prototype (InduKG) evaluated in production. — [ScienceDirect S2950550X2600049X](https://www.sciencedirect.com/science/article/pii/S2950550X2600049X)
- **Springer 2025** (see Q2): DTC prediction followed by a GPT-4o RAG report. — [Springer](https://link.springer.com/article/10.1007/s10791-025-09823-8)
- **arXiv 2608.11277**: knowledge-graph-guided RAG LLMs for root-cause analysis in automotive hardware-in-the-loop validation. This is a test-bench setting, not field cars. Title only, from search. — [arXiv 2608.11277](https://arxiv.org/html/2608.11277v1)
- **Complaint text sources**:
  - Viellieber and Aßenmacher (arXiv 2012.02558, 2020) probe BERT-style models as knowledge bases on the NHTSA ODI Complaints data set. They report Precision@1 above 60% for most models and Precision@10 up to about 90%. No code or data link is given. — [arXiv 2012.02558](https://arxiv.org/abs/2012.02558)
  - Several GitHub projects classify NHTSA complaints by component (TF-IDF vs fine-tuned encoder vs zero-shot LLM, on random and time splits). They note that the "owner's category" is what the filer picked, not an expert diagnosis, and that accuracy drops on newer complaints. — [Shashank-2902/complaint-classifier](https://github.com/Shashank-2902/complaint-classifier); [KerenyiKrisz/nhtsa-complaint-clustering](https://github.com/KerenyiKrisz/nhtsa-complaint-clustering) (84,000 complaints, 68 clusters, fully offline); [mrrishit909/complaint-sorter](https://github.com/mrrishit909/complaint-sorter)
  - ADAS cause-and-effect analysis comparing the literature with complaint data. — [arXiv 2208.00249](https://arxiv.org/pdf/2208.00249)
- A Electronics multi-fault paper (see Q2) and patents (USPTO 11170585, "Vehicle fault diagnosis ... based on augmented DFMEA data"; USPTO 12417658, "Vehicle fault prediction") use DFMEA or OEM data. These are proprietary knowledge sources. — [USPTO 11170585](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/11170585); [USPTO 12417658](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/12417658)

### Inferences
- A complaint-to-cause component would have to build its own small, documented knowledge base (generic SAE J2012 code meanings plus cited references). The published KG/LLM systems rely on private OEM or workshop corpora.
- NHTSA complaints could give realistic symptom wording (US vehicles, US-government data, generally public domain; licence not checked here), but not ground-truth causes.

### Gaps
- None of the KG/LLM papers could be opened in full (MDPI 403). Their data availability, vehicle coverage and evaluation are unverified.
- No public dataset was found that links a real repair outcome (confirmed cause) to DTCs, PIDs and an owner complaint for the same vehicle.

## Q4. Evaluation practice: split by vehicle, held-out cars, real vs injected faults

### Takeaway
Most studies report pooled metrics with random or unstated splits, use 1 to 5 vehicles, and evaluate on injected or simulated faults. Held-out-vehicle evaluation was found only as an intended use of a CAN intrusion dataset (can-train-and-test), not as standard practice for OBD-II fault diagnosis.

### Cited Findings
- In the visible part of the Sensors 2025 review, no study says it splits by vehicle, and most report aggregate metrics only. The review criticises studies for using small vehicle subsets and simulations rather than real OBD-II deployments. — [PMC12251678](https://pmc.ncbi.nlm.nih.gov/articles/PMC12251678/)
- can-train-and-test makes attacks equivalent across 4 vehicles so that an IDS can be tested on other models and manufacturers, but the abstract defines no fixed split. — [arXiv 2308.04972](https://arxiv.org/pdf/2308.04972)
- Fault-diagnosis datasets with "real-vehicle" claims rely on fault injection: the Electronics 4488 paper (snippet), and the carOBD-based GitHub project, which injects faults onto real trips. — [doi 10.3390/electronics14224488](https://doi.org/10.3390/electronics14224488); [Sashankdeva/AI-BASED-CAR-FAULT-DIAGNOSIS](https://github.com/Sashankdeva/AI-BASED-CAR-FAULT-DIAGNOSIS)
- NHTSA complaint classifiers compare random and time splits and report the drop on newer data (about 5 points accuracy, about 7 points macro-F1 in one project). This is a temporal held-out practice for complaint text. — [Shashank-2902/complaint-classifier](https://github.com/Shashank-2902/complaint-classifier)
- One vehicle time-series study in the results used a random split. Which study it was is not identified in the snippet: unverified. — search result summary for VED/anomaly query

### Inferences
- Splitting by vehicle and session, and reporting injected and confirmed faults separately, would be a real methodological difference from the literature found. It is also the only way to make claims that transfer to a new car in Egypt.

### Gaps
- Split details for the Springer, Electronics 4488/4180 and Applied Sciences papers could not be verified because their full text was inaccessible.
