# Public multi-vehicle driving datasets with engine RPM and vehicle speed (candidate unseen test set)

Research date: 27 November 2026. Verification legend: **[V]** read on the primary page in this session; **[S]** search-result summary only, primary page not opened; **[U]** unverified / not found; **[T]** prior model knowledge, not checked in this session, treat as a hypothesis.

Environment note: every `nrel.gov` and `outage.nrel.gov` fetch failed with `getaddrinfo ENOTFOUND`. NREL/TSDC facts below come from search snippets and OSTI records only.

## Candidate table

| Dataset | URL | Owner | Distinct vehicles (petrol passenger cars) | Hours / trips | Rate | RPM | Speed | Coolant | 0x42 voltage | Throttle | MAP | DTC | MIL | Vehicle id | License / access | Size | 60+ unseen petrol cars at ~1 Hz? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LEVIN Vehicle Telematics | github.com/YunSolutions/levin-openData | Yuñ Solutions (Pune, India) | ~30 four-wheelers [V]; fuel type not stated [U] | ~4 months [V] | OBD 1 Hz, accel 25 Hz [V] | yes [V] | yes [V] | yes [V] | "battery voltage" listed; whether it is PID 0x42 is [U] | yes [V] | yes [V] | yes [V] | not mentioned [U] | device identifier in metadata [V]; column name [U] | CC BY-NC-SA [V]; open download via mega.nz / Google Drive | not stated [U] | No on its own (about 30 cars; the petrol share is unknown) |
| KIT Automotive OBD-II Dataset | radar.kit.edu/radar/en/dataset/bCtGxdTklQlfQcAq (DOI 10.35097/1130) | Marc Weber, KIT | not stated [V]; vehicle count [U] | file count not stated | not stated [U] | yes [V] | yes [V] | yes [V] | no (not in the 10 signals) [V] | yes [V] | yes [V] | no [V] | no [V] | file names encode route/road label [V]; brand/model field [S] | CC BY 4.0 [V]; open download | 11.6 MB [V] | No (one author, small archive) |
| CHTS 2010-2012 Vehicle OBD (TSDC) | nrel.gov/.../tsdc-california-travel-survey; OSTI DOI 10.15483/1924686 | Caltrans; hosted by NREL TSDC | 2,233 OBD vehicles [S]; household vehicles, so likely mostly petrol [inference] | 11,263 vehicle-days [S] | 1 Hz (listed as GPS frequency) [S] | [U] | GPS speed yes [S]; OBD speed [U] | [U] | [U] | [U] | [U] | [U] | [U] | vehicle-level table [S] | TSDC: public cleansed downloads plus a secure portal for approved users; applications reviewed by a committee [S]; OBD access tier [U] | [U] | Possibly the only US source at that scale. Depends on RPM being in the OBD table and on TSDC approval |
| commaCarSegments | huggingface.co/datasets/commaai/commaCarSegments | comma.ai | 230 platforms per the stats; text says "over 300" vehicles [V]; ICE share [U] (many hybrids/EVs among openpilot cars [T]) | 3,148 h, 188,883 segments (~60 s each, computed) [V] | raw CAN in rlogs, full bus rate; downsample needed | engineRpm in openpilot carState for some brands [T] | yes (CAN) [T] | brand-dependent [T] | no OBD PIDs (raw CAN, not OBD-II) [T] | brand-dependent [T] | [U] | no [T] | [U] | `<device_id>` directory [V]; device ≠ vehicle guaranteed [U] | MIT [V]; open download | 299 GB [V] | Possibly, by count of devices. Needs opendbc decoding per platform; RPM coverage and petrol share unverified; not an OBD-II PID source |
| comma2k19 | github.com/commaai/comma2k19 | comma.ai | 2 (RAV4, Civic) [V] | 33 h [V] | not stated | not mentioned [V] | yes [V] | no | no | no | no | no | no | dongle ids [V] | MIT [V] | ~100 GB [V] | No |
| eVED | github.com/zhangsl2013/eVED | Univ. of Michigan / Chalmers | same VED trips (GPS recalibration plus map attributes) [V] | VED | VED | VED | VED | — | — | — | — | — | — | VED ids | Apache-2.0 label [V]; Bitbucket download | [U] | No: derived from VED, which the team has already seen |
| NREL Fleet DNA | (NREL; page unreachable) | NREL | ~1,700 vocational vehicles (trucks) [S]; not passenger cars | 11.5 M miles [S] | 1 Hz CAN (J1939 engine speed) [S] | yes (J1939) [S] | yes [S] | [U] | — | [U] | [U] | [U] | [U] | [U] | TSDC-style access [S] | [U] | No (commercial trucks, not passenger cars) |
| POLIDriving | mdpi.com/2076-3417/14/14/6300 | Marcillo et al., *Applied Sciences* 2024 | 1 vehicle per one source; 3 or 5 drivers (sources disagree) [S] | ~18 h (15 h real + 3 h synthetic) [S] | [U] | Veepeak OBD scanner used; RPM [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | [U] | No |
| ReCAN | data.mendeley.com/datasets/76knkx3fzv | Politecnico di Milano | 2 cars + 3 trucks [S] | 36 M frames [S] | raw CAN | needs reverse engineering | same | — | — | — | — | — | — | [U] | [U] | [U] | No |
| UAH-DriveSet | robesafe.uah.es/personal/eduardo.romera/uahdriveset | Univ. of Alcalá | 6 vehicles (gasoline, diesel, electric) [S] | short routes | smartphone | RPM not mentioned [S] | GPS | — | — | — | — | — | — | driver id | [U] | [U] | No (smartphone sensors, not OBD) |
| ORNL Driver Identification | osti.gov/biblio/2513388 | ORNL / Colorado State | 1 truck (Kenworth T270), 50 drivers [V] | [U] | [U] | CAN [V], RPM [U] | [U] | — | — | — | — | — | — | driver | research-only terms on download [V] | [U] | No |

## Besides VED, which datasets have dozens or hundreds of cars with RPM and speed?

### Takeaway
Only two sources found reach the 60+ scale: the CHTS 2010-2012 Vehicle OBD table hosted by NREL TSDC (2,233 vehicles at 1 Hz, RPM not confirmed, restricted access) and comma.ai's commaCarSegments (hundreds of devices and platforms, raw CAN, MIT, RPM per platform unverified). LEVIN is the only openly downloadable OBD-II source with dozens of cars (~30) and a verified RPM, speed and 1 Hz rate.

### Cited Findings
- LEVIN: "approximately 30 4-wheelers" over "a 4 month period", OBD at 1 Hz and accelerometer at 25 Hz; the README lists engine RPM, OBD speed, coolant temperature, throttle position, MAP, engine load, intake air temperature, MAF, timing advance, battery voltage and DTCs. A device identifier is listed among the metadata. The data are a sample of the company's fleet data. Data last updated 10 February 2018; India-based company in Pune — [LEVIN repo](https://github.com/YunSolutions/levin-openData)
- LEVIN downloads: a single CSV, a second CSV with more OBD parameters (mega.nz), a SQLite3 database and a ZIP of per-file CSVs (Google Drive) — [LEVIN repo](https://github.com/YunSolutions/levin-openData)
- KIT Automotive OBD-II Dataset: ten signals (coolant temperature, MAP, RPM, vehicle speed, intake air temperature, MAF, absolute throttle, ambient temperature, accelerator pedal D/E). Recorded with a PLX KIWI 3 dongle and the iOS app OBD Auto Doctor. File names encode start/end location by German number-plate code and a road-condition label. 11.6 MB, CC BY 4.0, DOI 10.35097/1130, produced 2018, published 2023. No vehicle count is given — [KIT RADAR](https://radar.kit.edu/radar/en/dataset/bCtGxdTklQlfQcAq); [TIB mirror](https://service.tib.eu/ldmservice/vdataset/rdr-doi-10-35097-1130)
- CHTS 2010-2012: on-board diagnostic sensors "gathered data directly from a vehicle's engine"; in-vehicle GPS on 2,910 vehicles — [OSTI record DOI 10.15483/1924686](https://www.osti.gov/dataexplorer/biblio/dataset/1924686)
- CHTS data dictionary snippet: Vehicle OBD, 2,233 vehicles, 11,263 days of travel, frequency 1 Hz — [Caltrans data dictionary (search snippet; fetch failed)](https://outage.nrel.gov/transportation/secure-transportation-data/assets/pdfs/caltrans_data_dictionary.pdf)
- CHTS final report has section 5.4 "OBD Data Collection and Processing" (contents not retrieved) — [CHTS report (search snippet)](https://outage.nrel.gov/transportation/secure-transportation-data/assets/pdfs/calif_household_travel_survey.pdf)
- commaCarSegments: raw CAN bus data from openpilot users driving over 300 production vehicles; 230 platforms; 188,883 segments; 3,148 hours; 299 GB; license "mit"; per-device `<device_id>` directories; rlog.zst read with openpilot LogReader; decoding points to opendbc — [Hugging Face card](https://huggingface.co/datasets/commaai/commaCarSegments)
- comma2k19: 33 hours on California highway 280, two cars (RAV4 for chunks 1-2, Civic for the rest), CAN speed, steering and wheel speeds plus raw CAN; RPM not mentioned; ~100 GB; MIT — [comma2k19 repo](https://github.com/commaai/comma2k19)
- eVED extends VED by recalibrating its GPS and adding map attributes (speed limits, intersections, signals); Apache-2.0 label; hosted on Bitbucket — [eVED repo](https://github.com/zhangsl2013/eVED)
- NREL Fleet DNA: 1 Hz engine CAN, GPS and component data from about 1,700 vocational vehicles (11.5 M miles); engine speed defined per J1939 SPN 190 — [NREL Fleet DNA documents (search snippets)](https://nrel.gov/docs/fy20osti/71474.pdf)
- POLIDriving: OBD-II (Veepeak OBDCheck BLE), GNSS, IMU and cameras; ~18 h, >61,000 observations, 32 attributes. Sources disagree on drivers (five real drivers plus synthetic data vs three drivers on one vehicle) — [MDPI Applied Sciences 14(14):6300](https://www.mdpi.com/2076-3417/14/14/6300)
- ReCAN: raw CAN from two personal cars and three commercial trucks, 36 M frames — [Mendeley Data 76knkx3fzv](https://data.mendeley.com/datasets/76knkx3fzv)
- UAH-DriveSet: smartphone sensors (accelerometer, GPS, camera), six drivers and vehicles including gasoline, diesel and electric; no evidence of OBD RPM — [arXiv 2111.04794 (search snippet)](https://arxiv.org/pdf/2111.04794)
- ORNL Driver Identification Dataset: 50 drivers on one 2014 Kenworth T270 Class 6 truck; CAN, GPS, IMU and heart rate; research-only use terms — [OSTI 2513388](https://www.osti.gov/biblio/2513388)

### Inferences
- The CHTS OBD table is the closest match to the target (thousands of ordinary Californian household vehicles at 1 Hz, collected 2010-2012, unrelated to VED or carOBD). Whether it contains engine RPM is the deciding unknown. The OBD loggers read the engine port, so RPM is plausible but not shown.
- commaCarSegments can probably supply 60+ distinct devices, but it is raw CAN, not standard OBD-II PIDs. RPM must be decoded per platform with opendbc DBC files. Segments are about one minute long and the fleet includes many hybrids and EVs [T], so the petrol filter and per-car duration need to be checked. A device can move between cars, so `device_id` is a proxy for a vehicle, not proof of one.
- LEVIN is India-based, so its fleet may include many diesel cars. The fuel type has to be checked before it counts toward "petrol" cars.
- Fleet DNA, ReCAN, the ORNL dataset, comma2k19, UAH-DriveSet and POLIDriving do not contribute meaningfully to a 60-petrol-car set.
- eVED shares VED's vehicles and trips, so it is already "seen" and must be excluded.

### Gaps
- CHTS OBD variable list (RPM, coolant, voltage, DTC/MIL), the access tier for the OBD table, and the data-use agreement text. Every NREL page failed DNS resolution in this session. Next step: open the Caltrans data dictionary and section 5.4 of the CHTS final report from a normal browser, or email tsdc@nrel.gov.
- LEVIN fuel mix, the actual device-id column name, file sizes, and whether "battery voltage" is PID 0x42 or an external measurement. These need inspection of the downloaded CSV headers.
- KIT dataset vehicle count and sampling rate: not stated on RADAR or TIB. Inspect file names inside the 11.6 MB archive.
- commaCarSegments: which platforms expose engine RPM, the ICE share, and hours per device. The contents of `database.json` (7.23 MB) were not read.
- HCRL car-hacking datasets: not covered by the searches. Prior knowledge [T] says they come from a few Korean cars (e.g., Hyundai YF Sonata, Kia Soul, Chevrolet Spark), raw CAN for intrusion detection. Not verified.
- Kaggle OBD collections, Chinese telematics (e.g., NEV platforms) and European naturalistic driving releases (UDRIVE, SHRP2-type studies): not surfaced by these searches. SHRP2 and UDRIVE are known [T] to need data-use agreements and to have restricted CAN access; not verified.

## Can several smaller sources be combined to reach 60+ independent cars?

### Takeaway
Not from openly downloadable OBD-II sources alone. LEVIN (~30) plus KIT (count unknown, probably very few) plus POLIDriving (1) plus the single-car sets stays well below 60 verified petrol cars. Reaching 60+ requires CHTS (approval plus RPM confirmation) or commaCarSegments (CAN decoding plus an ICE filter).

### Cited Findings
- LEVIN: ~30 cars — [LEVIN repo](https://github.com/YunSolutions/levin-openData)
- KIT: count not stated, 11.6 MB total — [KIT RADAR](https://radar.kit.edu/radar/en/dataset/bCtGxdTklQlfQcAq)
- POLIDriving: one vehicle per one source — [MDPI](https://www.mdpi.com/2076-3417/14/14/6300)
- UAH-DriveSet: 6 vehicles, no OBD RPM — [arXiv 2111.04794](https://arxiv.org/pdf/2111.04794)
- comma2k19: 2 cars — [comma2k19 repo](https://github.com/commaai/comma2k19)

### Inferences
- An open combination would give roughly 30-35 cars at best, with heterogeneous loggers (LEVIN's fleet device, KIT's KIWI 3 with OBD Auto Doctor) and unknown fuel mix. That is below the 60-car target and needs per-source checks of preprocessing parity (AGENTS.md rule 5).
- A realistic plan: (1) LEVIN as the open, non-commercial core after a fuel-type audit; (2) apply to TSDC for the CHTS OBD table if RPM is confirmed; (3) treat commaCarSegments as a CAN-derived secondary test set reported separately, since it is not OBD-II PIDs.

### Gaps
- No verified count of petrol cars in any of the candidates.
- Whether the CHTS approval timeline fits a graduation-project schedule: unknown.

## Which are obtainable without a commercial agreement and suitable for academic, non-commercial use?

### Takeaway
LEVIN (CC BY-NC-SA, non-commercial share-alike), KIT (CC BY 4.0), commaCarSegments and comma2k19 (MIT) are openly downloadable and fit academic use. CHTS/TSDC and the ORNL dataset require an application or research-use terms, not a commercial agreement.

### Cited Findings
- LEVIN: "licensed under Creative Commons BY-NC-SA License" — [LEVIN repo](https://github.com/YunSolutions/levin-openData)
- KIT: CC BY 4.0 Attribution — [KIT RADAR](https://radar.kit.edu/radar/en/dataset/bCtGxdTklQlfQcAq); [TIB](https://service.tib.eu/ldmservice/vdataset/rdr-doi-10-35097-1130)
- commaCarSegments: license "mit" — [Hugging Face](https://huggingface.co/datasets/commaai/commaCarSegments)
- comma2k19: MIT — [comma2k19 repo](https://github.com/commaai/comma2k19)
- eVED: Apache-2.0 label (excluded anyway as VED-derived) — [eVED repo](https://github.com/zhangsl2013/eVED)
- TSDC: public cleansed datasets plus a secure portal for approved users; applications reviewed by an advisory committee; users are asked to notify tsdc@nrel.gov when publishing — [NREL TSDC documents (search snippets)](https://nrel.gov/docs/fy20osti/71474.pdf)
- ORNL Driver ID: download requires agreeing to research-only, no-re-identification terms — [OSTI 2513388](https://www.osti.gov/biblio/2513388)

### Inferences
- The share-alike clause in CC BY-NC-SA would apply to any redistributed derivative of the LEVIN data (for example, published processed windows). Keeping derived LEVIN files local avoids that obligation.
- MIT-licensed comma data has the fewest legal constraints but the most engineering cost (CAN decoding) and the weakest match to OBD-II PIDs such as 0x42.

### Gaps
- The full text of the TSDC data-use agreement and whether non-US student applicants are accepted: not retrieved (NREL unreachable).
- The POLIDriving, ReCAN and UAH-DriveSet licenses: not verified.
