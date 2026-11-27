# Public passenger-car OBD-II/CAN datasets with real (non-synthetic) labelled faults

Scope note: research done 27 Nov 2026 with about 21 web searches and fetches. "Verified" means read on the primary page (the dataset repo or paper). "Unverified" means seen only in a search snippet, a mirror, or a secondary paper. The search found **no public dataset of passenger cars driven on the road with workshop-confirmed real faults labelled over time**. Every candidate below misses at least one requirement: real car, real fault, confirmed root cause, label per window, several independent cars, or a clear licence.

Strictness legend used below: **[DTC]** = the label is only a trouble code. **[INJ-SW]** = the fault is injected in software, by scaling a signal. **[INJ-PHYS]** = a deliberate physical fault on a bench or test car. **[EXPERT]** = a human annotated the data, with no confirmed repair. **[SYNTH]** = synthetic or simulated data.

## Which datasets contain deliberately induced physical faults on real cars or engines, with recorded OBD/CAN data?

### Takeaway
The only well-documented public dataset with a deliberate physical fault is **LiU-ICE**, from an engine test bench at Linköping University. It has one physical fault, an intake-manifold leak. Its three sensor faults are injected in software. **EngineFaultDB** is a single spark-ignition engine in a lab with deliberately induced faults, but its class meanings and induction method are poorly documented. No public dataset was found of a real on-road passenger car with deliberately induced vacuum leak, misfire, thermostat, MAF/O2 degradation, alternator or low-battery faults.

### Cited Findings

**LiU-ICE (Linköping University, Vehicular Systems: Jung, Frisk, Krysander)**
- Engine test bench, not a vehicle. "Data has been collected from an internal combustion engine test bench operated in both nominal and faulty modes." The arXiv paper is 2408.13269 (2024), and the page links a CC BY-NC-SA 4.0 badge that appears to cover the paper. — [arXiv abs](https://arxiv.org/abs/2408.13269)
- The engine is four-cylinder and turbocharged. Data is sampled at 20 Hz and stored as CSV. Each dataset is one driving cycle with one fault scenario, and the fault is introduced about 120 s in. — [TuLAUT/LiU-ICE summary via search](https://tulaut.github.io/ds_liuice) (snippet; unverified on primary)
- Fault list from the competition page (verified):
  - f_iml, an intake-manifold leakage. It is **physical**: a valve connected to the intake manifold is opened. **[INJ-PHYS]**
  - f_pic, f_pim and f_waf, multiplicative faults in the intercooler-pressure, intake-manifold-pressure and air-mass-flow sensors. These are **software**: the ECU multiplies the measured signal by (1+f). **[INJ-SW]**
  - f_x, an unknown-fault class. — [IFAC Safeprocess 2024 / DX competition page](https://vehsys.gitlab-pages.liu.se/diagnostic_competition/)
- Signals: 8 sensors (intercooler pressure and temperature, intake-manifold pressure, air-filter mass flow, throttle position, engine speed, ambient pressure and temperature) and 2 actuator commands (requested injected fuel mass, wastegate position). The training cycle is WLTP. — [competition page](https://vehsys.gitlab-pages.liu.se/diagnostic_competition/)
- Labels are per dataset (one fault scenario each), plus the fault start time (about 120 s). That gives per-sample ground truth: no fault before the start, fault after it. Systems output a detection flag and an isolation ranking for each sample. — [competition page](https://vehsys.gitlab-pages.liu.se/diagnostic_competition/)
- The page gives inconsistent dataset counts: "eight datasets" for training in one place, and 3 nominal plus 38 fault-scenario datasets in another. — [competition page](https://vehsys.gitlab-pages.liu.se/diagnostic_competition/)
- The engine make, model and fuel are not stated on the pages that were read. The full paper PDF returned 403. — [arXiv abs](https://arxiv.org/abs/2408.13269)
- Data licence: **not stated** on the competition page, which only asks users to cite Jung et al. The evaluation code is at https://gitlab.com/daner29/dxc25liu-ice. — [competition page](https://vehsys.gitlab-pages.liu.se/diagnostic_competition/)
- The benchmark was reused in DX Competition 2025, together with SLIDe and LUMEN. — [search result: DX 2025 benchmark PDF](https://elib.dlr.de/219953/1/DX2025benchmark.pdf) (snippet)

**EngineFaultDB (Vergara, Ramos, Rivera-Campoverde, Rivas-Echeverria; Ecuadorian universities UPS/PUCE; IEEE Access 2023, DOI 10.1109/ACCESS.2023.3331316)**
- One C14NE spark-ignition engine (petrol), with data collected "under controlled laboratory conditions". The IEEE abstract describes "deliberate induction of engine failure". — [IEEE Xplore record via search](https://ieeexplore.ieee.org/document/10311597) (snippet)
- The dataset has 55,999 rows and 14 variables: MAP, TPS, force, power, RPM, fuel consumption (L/h and L/100 km), speed, CO, HC, CO2, O2, lambda and AFR. Instruments were an NGA 6000 gas analyser and an NI USB-6008 DAQ. — [GitHub Leo-Thomas/EngineFaultDB](https://github.com/Leo-Thomas/EngineFaultDB) (verified)
- The classes are "Fault type 0–3" (16,000 / 10,998 / 15,000 / 14,001 rows). The **repo gives no class names and no induction method.** — [GitHub](https://github.com/Leo-Thomas/EngineFaultDB)
- A secondary paper names classes such as "rich mixture" and "lean mixture". This mapping is unverified on the primary source. — [Time-EAPCR-T, arXiv 2503.12534](https://arxiv.org/pdf/2503.12534) (snippet)
- Licence: the repo says **GPL-3.0**, and the paper reportedly says "freely available for academic use". The two sources differ in wording. — [GitHub](https://github.com/Leo-Thomas/EngineFaultDB); [search snippet](https://ieeexplore.ieee.org/document/10311597)
- Sampling rate is not stated. Labels are per row. Exhaust-gas-analyser channels (CO, HC, CO2, O2) are **not standard OBD PIDs**. — [GitHub](https://github.com/Leo-Thomas/EngineFaultDB)

**Single-car experiments, not released datasets**
- A preprint on a low-cost cloud OBD-II system describes a technician deliberately creating a vacuum leak and a clogged filter on one 2014 petrol sedan. The leak was flagged through high long-term fuel trim and lower MAP. The study reports 96.4% agreement with technician-confirmed fault codes. **No dataset release was found, and peer-review status is unknown.** — [ResearchGate](https://www.researchgate.net/publication/414130137_A_LOW-COST_CLOUD-BASED_VEHICLE_DIAGNOSTIC_SYSTEM_USING_OBD-II_DATA_FOR_REAL-TIME_FAULT_MONITORING) (snippet only)
- The Edge Impulse tutorial records OBD data over a drive cycle with and without a small controlled intake leak. It is a method or tutorial, not a benchmark. It also warns that unplugging the MAF or MAP sensor causes limp mode and contaminates the data. — [Edge Impulse docs](https://docs.edgeimpulse.com/tutorials/end-to-end/obd-automotive-data) (snippet)
- Patent filings describe vehicle tests that induce misfire by cutting fuel injection to a cylinder. No public data was found. — [USPTO 10816438](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/10816438) (snippet)

### Inferences
- LiU-ICE gives the most trustworthy labels, because the fault type, magnitude and onset time are known by design. It still has **one engine on a bench, three of its four faults are software scaling, and it has no vehicle-speed or road context**. It cannot support a test "on independent cars". It is useful for checking air-path residual and leak-detection logic, and the leak, MAP and MAF fault classes map conceptually to OBD PIDs 0x0B (MAP) and 0x10 (MAF).
- EngineFaultDB is one engine, uses gas-analyser channels, and has undocumented class semantics. Rows from one continuous lab session per class make random train/test splits leak heavily. A score above 0.90 on it says little about generalising to other cars.

### Gaps
- No public dataset of on-road passenger cars with physically induced thermostat-stuck, alternator/charging, low-battery, O2-sensor-ageing or ignition-misfire faults was found. Searches of Mendeley, IEEE DataPort and Zenodo returned no match.
- The LiU-ICE engine make, model and fuel, the exact fault magnitudes and the data licence were not confirmed, because the full paper PDF returned 403.
- The EngineFaultDB class names and fault-induction procedure were not confirmed from the primary paper.

## Which fleet or telematics datasets pair sensor logs with later repair or warranty records?

### Takeaway
No public **passenger-car** dataset pairing telematics with repair or warranty records was found. The closest real-fault fleet dataset is **EngineAD**, from McGill and Preteckt. It covers 25 commercial trucks, uses expert annotation informed by maintenance reports, and is "available upon request". Scania Component X is trucks and is already excluded. Kaggle "maintenance telemetry" sets are synthetic.

### Cited Findings
- **EngineAD (Hojjati, Roth, Woods, Sills, Armanfard; McGill/MILA and Preteckt Inc., arXiv 2603.25955, 2026)**
  - Data: 25 commercial trucks of the same make and model, logged for about six months (August to February). It has 13 engine CAN signals at 1 Hz in 300-s segments.
  - Labels: technicians analysed the sensor traces **and maintenance reports**, then marked each segment normal or abnormal ("patterns indicative of potential defects that may precede engine failure"). The paper does not mention DTCs or confirmed repairs. Labels are binary and per 5-minute segment. **[EXPERT]**
  - Access: "available upon request" through github.com/Armanfard-Lab/EngineAD. No data licence is stated; the paper itself is CC BY 4.0.
  - Quoted context: "very few publicly available datasets contain engine anomalies for vehicles."
  - Source: [arXiv 2603.25955](https://arxiv.org/html/2603.25955) (verified)
- **PHM 2024 paper (Rochester Institute of Technology)**: engine-fault detection for infrequently driven ground vehicles. It started from 828 vehicles and trained autoencoders on 8 vehicles with known faults. Data was SAE J1939 CAN at 1 Hz, which is a heavy-vehicle standard. No public release was confirmed. — [PHM Society paper](https://papers.phmsociety.org/index.php/phmconf/article/download/3899/phmc_24_3899) (snippet)
- The Kaggle "Vehicle Maintenance Telemetry Data" is "synthetically generated" under CC0. **[SYNTH]** — [Kaggle](https://www.kaggle.com/datasets/tejalaveti2306/vehicle-maintenance-telemetry-data) (snippet)
- The Kaggle "Vehicle Service and Repair Dataset" has service history but no sensor data. — [Kaggle](https://www.kaggle.com/datasets/neerugattivikram/vehicle-service-and-repair-dataset-for-analysis) (snippet)
- Studies that combine telematics with warranty claims, such as early prediction of quality issues and warranty-claim prediction from diagnostic data, use OEM data with no public release found. — [Semantic Scholar PDF](https://pdfs.semanticscholar.org/9550/c6e7200eee8d6114bc5c9ff6df407f938c97.pdf); [Torgunov et al.](https://www.semanticscholar.org/paper/Vehicle-Warranty-Claim-Prediction-from-Diagnostic-Torgunov-Trundle/6387d0035ff5e675d6e11425ff498e355e74662b) (snippets)
- The Zenodo "Automotive Faults Dataset for Diagnostic and Maintenance Systems" holds structured fault, symptom, procedure and outcome records, about 298 kB. It is a knowledge base, **not sensor logs**. — [Zenodo 15626055](https://zenodo.org/records/15626055) (snippet)

### Inferences
- Real repair-linked sensor data stays with OEMs and fleets. EngineAD is the nearest public analogue, but it is commercial trucks, access-gated, and labelled by expert judgement, not by confirmed repair. It does not fit a passenger-car acceptance test.

### Gaps
- NHTSA complaint and recall databases were not checked. They have no sensor logs in any case.
- The EngineAD truck make, fuel and exact signal list are not stated in the paper.

## Which engine test-bench datasets exist, and how transferable are they to on-road OBD?

### Takeaway
LiU-ICE (turbocharged 4-cylinder, 20 Hz air path) and EngineFaultDB (C14NE spark-ignition engine, lab) are the two bench or lab sources found. IEEE DataPort's "DEFault" diesel set consists of feature vectors with added noise, not raw OBD logs. Transfer to on-road OBD is weak for all of them, because of one engine, different channels and sampling rates, no traffic or road context, and controlled cycles.

### Cited Findings
- **LiU-ICE** runs at 20 Hz with air-path signals, and it includes ambient pressure and temperature plus actuator commands that a generic OBD dongle does not expose (wastegate request, injected-fuel request). Its intercooler pressure and temperature are also not standard Mode 01 PIDs on most cars. — [competition page](https://vehsys.gitlab-pages.liu.se/diagnostic_competition/)
- **EngineFaultDB** includes CO, HC, CO2 and O2 from an exhaust gas analyser and force or power from a dyno. These are not available from OBD-II. — [GitHub](https://github.com/Leo-Thomas/EngineFaultDB)
- **DEFault (IEEE DataPort)** has "3500 different fault scenarios for 4 distinct operational conditions", with feature vectors from failure signals at 60/30/15/0 dB of white Gaussian noise added. It is diesel, and no OBD or CAN link was found. Whether its faults are simulated or measured is **unverified**. — [IEEE DataPort](https://ieee-dataport.org/documents/diesel-engine-faults-features-dataset-default) (snippet)
- An LiU follow-up on probabilistic diagnosis (Mohammadi, Krysander, Jung, Frisk, arXiv 2509.18810, 2025) reportedly uses "data collected in a workshop environment under various drive cycles and fault conditions". The abstract names no dataset and gives no data link. — [arXiv abs](https://arxiv.org/abs/2509.18810); [search snippet](https://arxiv.org/pdf/2509.18810)

### Inferences
- Bench datasets can validate a physics or residual-based detector for a specific fault mechanism, for example that a leak shifts the MAF/MAP relation. They cannot prove Precision, Recall and F1 above 0.90 "on independent cars", because there is one unit and its sensor suite differs from OBD.

### Gaps
- No public bench dataset for alternator, battery or thermostat faults on a passenger-car engine was found.

## Are there datasets of real DTC events with sensor context and confirmed root cause?

### Takeaway
**DieselOBD** has real DTCs with OBD context, but the DTCs were only "manually documented" per vehicle, with no workshop root-cause confirmation. The label is per vehicle or experiment, and 3 of its 8 cars had no DTCs. No public dataset was found that pairs DTC events with a **confirmed root cause**.

### Cited Findings
- **DieselOBD / OBD-Dataset (Lounis et al.)** has 8 diesel vehicles: SsangYong Rodius 2016, Peugeot 308 2015, Peugeot Expert 2014, Chevrolet Captiva 2011, Kia Sportage 2017, Citroën Berlingo 2014, Peugeot 2008 2022 and Ford Fiesta 2013. It has 11 PIDs: LOAD_PCT, ECT, MAP, RPM, VSS, IAT, MAF, FRP, BARO, VPWR and AAT.
  - Labels: DTCs were "manually documented". 3 vehicles had no active DTCs and 5 had DTCs. The `label` column "may be used to indicate healthy/faulty status depending on the specific experiment". **[DTC]**
  - Unknowns and licence: sampling rate and size are not stated. Licence is CC BY 4.0.
  - Source: [GitHub](https://github.com/AbouAbdallah-Lounis/OBD-Dataset) (verified)
- **carOBD** is 1 Hz logs of normal use with **no fault labels**. It lacks MAF, O2 voltage, fuel pressure, misfire count and oil pressure. — [GitHub project notes](https://github.com/Sashankdeva/AI-BASED-CAR-FAULT-DIAGNOSIS) (snippet; secondary)
- Self-reported project notes say: "No publicly available dataset labels real faults", and that no public dataset of real labelled OBD-II engine faults existed, so faults were injected synthetically. These notes are anecdotal and not authoritative. — [GitHub](https://github.com/Sashankdeva/AI-BASED-CAR-FAULT-DIAGNOSIS) (snippet)
- The Kaggle "Engine Failure Detection Dataset" is described as synthetic. **[SYNTH]** — [Kaggle ziya07](https://www.kaggle.com/datasets/ziya07/engine-failure-detection-dataset) (snippet)

### Inferences
- A DTC shows that the ECU's own monitor tripped. It does not confirm the root cause, and it gives no fault onset time. Training on DTC flags teaches a model to reproduce ECU monitors, not to diagnose. DieselOBD with per-vehicle tags and 8 cars cannot support per-window Precision and Recall on independent cars.

### Gaps
- No dataset was found that adds freeze-frame data or Mode 06 monitor results with workshop repair notes.

## What do survey papers (2020–2026) say about the availability of real labelled faults?

### Takeaway
The sources consistently describe a gap. Public in-vehicle CAN datasets target intrusion detection, and real-vehicle fault data are "very few". Most benchmarks use synthetic anomalies or controlled testbeds. No dedicated survey of automotive fault-diagnosis datasets was found.

### Cited Findings
- Özdemir et al., "A Survey of Anomaly Detection in In-Vehicle Networks" (arXiv 2409.07505, 2024), says: "As such, there is a lack of CAN bus data reflecting fault conditions specifically on in-vehicle networks."
  - Every CAN dataset in its Table III is an intrusion dataset: OTIDS, the 4TU Automotive CAN Bus Intrusion set, UTU (truck), Survival Analysis, CAN Signal Extraction & Translation, Car Hacking, SynCAN (synthetic) and ROAD.
  - Source: [arXiv HTML](https://arxiv.org/html/2409.07505) (verified)
- EngineAD's authors write that "very few publicly available datasets contain engine anomalies for vehicles". They add that "Most existing benchmarks either rely on synthetic anomalies injected into otherwise normal data streams" or use controlled testbeds. — [arXiv 2603.25955](https://arxiv.org/html/2603.25955)
- Real-vehicle CAN datasets on Zenodo are attack-labelled, not fault-labelled:
  - ROAD has 33 attack captures (about 30 min) and 12 ambient captures (about 3 h). — [Zenodo search result](https://pmc.ncbi.nlm.nih.gov/articles/PMC10802965/) (snippet)
  - GEM-CAN is about 143K frames of DoS and tampering on a GEM e6. — [Zenodo 19161139](https://zenodo.org/records/19161139) (snippet)
- An audio-based engine-fault study notes that building fault-labelled datasets is hard because of variation across engines and operating conditions. — [PMC11598687](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11598687/) (snippet)
- A 2023 review counts nine PHM Society and IEEE Reliability Society data challenges between 2018 and 2023, and none is automotive in the snippets seen. Older PHM challenges include the 2009 gearbox, not cars. — [arXiv 2312.16810](https://arxiv.org/html/2312.16810v2); [NASA DASHlink](https://c3.ndc.nasa.gov/dashlink/resources/997) (snippets)

### Inferences (verdict for the AutoGuard acceptance test: Precision, Recall and F1 above 0.90 on independent cars)

| Candidate | Vehicles | Fault origin | Label confirmation | Granularity | Licence | Fit for the >0.90 test on independent cars |
|---|---|---|---|---|---|---|
| LiU-ICE | 1 bench engine (4-cyl turbo; make and fuel not confirmed) | 1 physical leak; 3 software-scaled sensor faults | By design (known onset and magnitude) | Per dataset plus onset, so effectively per sample | Not stated (paper CC BY-NC-SA) | **No**: one engine, no cars. Good only for checking mechanisms. |
| EngineFaultDB | 1 C14NE petrol engine, lab | Deliberately induced; method undocumented | By design; class names undocumented | Per row | GPL-3.0 (repo) / "academic use" (paper) | **No**: one engine, non-OBD channels, leakage-prone splits. |
| DieselOBD | 8 diesel cars, 6 makes | Real, naturally occurring | Only a DTC, "manually documented" | Per vehicle or experiment | CC BY 4.0 | **No**: DTC labels, too few cars, no root cause. |
| EngineAD | 25 trucks of one model | Real, naturally occurring | Expert annotation using maintenance reports | Per 5-min segment | On request; not stated | **No / out of scope**: commercial trucks, gated access, labels from expert judgement. |
| Scania Component X | Trucks | Real | Repair records | Per vehicle | — | Out of scope (given). |
| DEFault, Kaggle engine and telemetry sets | — | Synthetic or feature vectors | — | — | various | **No**. |

- Overall: **no public dataset found can serve as an independent-car acceptance test with trustworthy real-fault labels for passenger cars.** Passing the >0.90 criterion credibly would most likely require the project's own controlled recordings: several cars, deliberate physical faults with documented onset and a workshop note, then a vehicle-level split. LiU-ICE could be used only as a secondary benchmark for leak and sensor-bias detection. Any score on it must be reported separately as bench or injected data.

### Gaps
- No peer-reviewed survey dedicated to automotive fault-diagnosis datasets (2020–2026) was located in this pass. The survey cited is about CAN anomaly detection.
- The licences of LiU-ICE and EngineAD data are unverified. The EngineFaultDB licence conflicts between the repo and the paper.
- The full texts of the LiU-ICE paper and the EngineFaultDB paper were not read (403, or only snippets).
