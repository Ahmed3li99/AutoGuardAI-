# Vehicle and Electronic-Module Catalogs for an Offline OBD-II Diagnosis App

Scope: sources that let an offline app identify a car from its VIN or a user selection (make, model, year, trim, engine, transmission, market) and know which modules and signals it has. Checked on 27 November 2026. "Unverified" marks anything not confirmed on a primary page.

Evidence types used below:
- **Primary page**: the source's own page or license file.
- **My test**: a live call I ran on 27 Nov 2026 against the public API, with the command recorded.
- **Search summary**: a search-engine digest, weaker evidence.

## VIN decoding: NHTSA vPIC (API and offline DB), ISO 3779 WMI lists, open WMI tables; can they decode cars sold in Egypt and the Middle East?

### Takeaway
vPIC is the only free, downloadable, full VIN decoder found. Its offline database is about 67 to 180 MB, but it only covers vehicles that manufacturers registered for the US market. For cars built for Egypt or Europe it returns nothing, or it can return a wrong US-market model. Open WMI tables (Wikibooks) can identify the maker and plant for almost every target brand, and that is the realistic offline baseline. For Egyptian-market cars, the model, engine and transmission must come from the user or from a locally curated table.

### Cited Findings

**vPIC offline database**
- vPIC offers a standalone database "intended for use by developers and researchers" who want a local database instead of the API, but it is "limited to VIN Decoding functionality only". Makes, models and variables still need the API. — [vPIC Standalone Databases](https://vpic.nhtsa.dot.gov/downloads)
- Files current on 27 Nov 2026 (all updated 11/14/2026):

  | File | Format | Size | Compatibility |
  |---|---|---|---|
  | `vPICList_lite_2026_11.bak.zip` | MS SQL Server backup | 180 MB | SQL Server 2019+ |
  | `vPICList_lite_2026_11.custom.zip` | PostgreSQL custom | 67.0 MB | PostgreSQL 17+ |
  | `vPICList_lite_2026_11.plain.zip` | PostgreSQL plain SQL | 72.8 MB | PostgreSQL 17+ |

  Both PostgreSQL files restore into a `vpic` schema, and the page recommends restoring with `--no-owner --no-privileges`. — [vPIC Standalone Databases](https://vpic.nhtsa.dot.gov/downloads)
- The FAQ shows "Version: 4.11 last updated on 11/14/2026". It documents a decode stored procedure (the example uses `vpic.spVinDecode`) and a batch limit of "Maximum limit of 100 VINs per execution". — [vPIC Downloads FAQ](https://vpic.nhtsa.dot.gov/Downloads/FAQ); the stored-procedure name comes from a [search summary of the same page](https://vpic.nhtsa.dot.gov/downloads)
- SQLite is not offered. The only formats are SQL Server and PostgreSQL, so an app bundling an embedded DB would need its own conversion step. — [vPIC Standalone Databases](https://vpic.nhtsa.dot.gov/downloads)

**vPIC API**
- Endpoints include DecodeVin, DecodeVinValues, DecodeVinExtended, DecodeVINValuesBatch (up to 50 VINs), DecodeWMI, GetWMIsForManufacturer, GetAllMakes, GetModelsForMakeYear and GetCanadianVehicleSpecifications. Outputs are XML, CSV and JSON. Traffic is rate-controlled. — [vPIC API](https://vpic.nhtsa.dot.gov/api/)
- "The vPIC Dataset is populated using the information submitted by the Motor Vehicle manufacturers through the 565 submittals" (49 CFR Part 565). — [vPIC API](https://vpic.nhtsa.dot.gov/api/); [49 CFR 565](https://www.ecfr.gov/current/title-49/subtitle-B/chapter-V/part-565)

**vPIC coverage limits**
- vPIC states that its data "represents vehicles intended for sale or importation into the United States". Searches for other vehicles give "a limited data result". vPIC is intended for model years 1981 and later. Error code 7 means "Manufacturer is not registered with NHTSA for sale or importation in the U.S." — [vPIC FAQ, via search summary](https://vpic.nhtsa.dot.gov/api/home/index/faq); [About vPIC](https://vpic.nhtsa.dot.gov/About) (wording taken from the search summary; the page itself was not fetched)

**My test: vPIC WMI lookups for target brands**

Command: `GET https://vpic.nhtsa.dot.gov/api/vehicles/DecodeWMI/{WMI}?format=json`, run on 27 Nov 2026.

| Result | WMIs |
|---|---|
| Found | KNA (Kia), KMH (Hyundai), VF3 (Peugeot), VF1 (Renault), KL1 (GM Korea / Chevrolet), JTD (Toyota), NMT (Toyota Turkey), JA3 and JA4 (Mitsubishi, US-export codes) |
| Zero results | JMB and JMY (Mitsubishi Europe; South America and Middle East), JMF, MMB (Mitsubishi Thailand), TMB (Škoda), UU1 (Dacia), SJN (Nissan UK), TMA, VF7 (Citroën), KNE (Kia Europe export) |

- **My test: a non-US VIN pattern decodes to a wrong car.** I decoded an invented partial Peugeot VIN `VF3DD9HJ*G` with modelyear=2016 through DecodeVinValues. It returned Make PEUGEOT, Model "405", ModelYear 1986 and engine ZN3J 2.8 L, with error codes 4, 6, 12 and 14 (incomplete VIN, model-year mismatch, multiple matches). This was a synthetic VIN, not a real car, so it only shows that partial matching on non-US VINs can produce confident-looking but wrong output.
- **My test: a US-market VIN pattern decodes correctly.** The pattern `5NPDH4AE*EH` (Hyundai built in the US, 2014) decoded to Elantra 2014, 1.8 L, engine model "DOHC MPI NU", gasoline, plant USA.

**vPIC license**
- No license or terms are stated on the API, downloads or FAQ pages. — [vPIC API](https://vpic.nhtsa.dot.gov/api/); [vPIC Downloads](https://vpic.nhtsa.dot.gov/downloads)
- The NHTSA website-policies page returned HTTP 403, so the license is **unverified**. — [NHTSA Website Policies](https://www.nhtsa.gov/about-nhtsa/website-policies)

**Open WMI tables**
- The Wikibooks WMI table lists codes for the target makes:
  - Mitsubishi: JMB (Europe LHD), JMY (LHD for "South America & Middle East"), MMB (Thailand)
  - Hyundai: KMH, MAL (India), NLH (Turkey)
  - Kia: KNA, KNE (Europe export)
  - Toyota: JTD, NMT (Turkey), SB1 (UK)
  - Nissan: SJN (UK), MDH (India), VSK (Spain)
  - GM Korea / Chevrolet: KL1, KLA
  - Renault and Dacia: UU1 (Dacia Romania), VF1
  - Škoda: TMB
  - Peugeot: VF3

  — [Wikibooks: WMI](https://en.wikibooks.org/wiki/Vehicle_Identification_Numbers_(VIN_codes)/World_Manufacturer_Identifier_(WMI))
- The same table assigns country code "CA-CB = Egypt". The only Egyptian WMIs it lists are buses: CA3 (MCV bus) and DDY (Geyushi Motors bus). — [Wikibooks: WMI](https://en.wikibooks.org/wiki/Vehicle_Identification_Numbers_(VIN_codes)/World_Manufacturer_Identifier_(WMI))
- The Wikibooks page license was not read; the fetched text was cut before the footer. Wikibooks normally uses CC BY-SA, but this is **unverified**.
- Official WMI assignment is done by SAE under ISO 3779 and SAE J1044, and the official list is not free. — [SAE WMI/VIN information](https://sae.org/standardsdev/groundvehicle/vin.htm); [ISO 3779](https://www.iso.org/standard/45844.html) (search snippets; not fetched)

### Inferences
- For Egyptian-market cars, vPIC cannot be the main decoder. Lancer imported under JMY returned zero WMI results. Locally assembled cars, such as the Nissan Sunny, may carry WMIs vPIC never received (unverified). A wrong-model decode is worse than none. If vPIC is used, the app should accept a result only when no vPIC error codes come back (ErrorCode 0, unverified) and the WMI is a US-registered one.
- A practical offline design:
  1. Use a bundled WMI table (Wikibooks-derived, with attribution) for make and plant country.
  2. Read the model-year character (position 10).
  3. Ask the user for model, engine and transmission, or match against a small curated Egypt table.
  4. Optionally read Mode 09 PIDs (VIN and calibration IDs) from the car to confirm. This is standard OBD; no source on its coverage was checked in this run.
- The VIN check digit (position 9) is mandatory only for North-American VINs, so failing it should not be treated as a bad VIN for imports. This is general knowledge and was not verified in this run.

### Gaps
- vPIC/NHTSA terms of use could not be read (HTTP 403). Whether the downloadable DB may be redistributed inside an app is **unverified**.
- No real Egyptian-market VINs (Lancer, Sunny, Elantra, Cerato and others) were available to test, so actual vPIC behaviour on them is untested. Only WMI-level lookups and a synthetic pattern were tried.
- No open dataset of WMIs for Egyptian assembly plants (for example GB Auto, Nissan Egypt, GM Egypt) was found.

## Make, model, engine and transmission catalogs: EPA fueleconomy.gov, CarQuery, GitHub databases, Wikidata. Which include engine and transmission codes?

### Takeaway
EPA fueleconomy.gov is the cleanest bulk download. It is free with a requested credit line and gives displacement, cylinders, transmission type and an engine descriptor, but it covers US-market vehicles only and has no manufacturer engine codes (such as 4B11 or HR15DE). The best non-US-oriented open option is the autoevolution-scraped GitHub dataset (124 brands, about 30k engine options). It has no stated license, so it is risky to ship. Wikidata is CC0 but sparse: about 35% of car-model items have an engine link. No free source found reliably gives OEM engine codes plus transmission codes for Egyptian-market trims.

### Cited Findings

**EPA fueleconomy.gov**
- Downloads:
  - Combined dataset for model years 1984–2026 as zipped CSV, unzipped CSV or zipped XML.
  - Per-year files for 1978–2027, with 2027 preliminary.
  - Guides from 1974.

  — [fueleconomy.gov download](https://www.fueleconomy.gov/feg/download.shtml)
- Documented vehicle fields include year, make, model, baseModel, mfrCode, VClass, cylinders, displ, drive, engId, eng_dscr, trany, trans_dscr, sCharger, tCharger, startStop, fuelType, fuelType1 and fuelType2. `engId` is an "EPA model type index", not an OEM engine code. No code lists are given for `trany` or `eng_dscr`. — [fueleconomy.gov web services](https://www.fueleconomy.gov/feg/ws/index.shtml)
- **Terms**:
  - The government "will not assert its rights in the documents against you" unless a page says otherwise.
  - The requested credit for data is "Courtesy of FuelEconomy.gov, U.S. Dept. of Energy."
  - Vehicle photos belong to the manufacturers.
  - The data comes with no warranty.
  - The disclaimer is effective 11/19/2026.

  — [fueleconomy.gov disclaimer](https://www.fueleconomy.gov/feg/disclaimer.shtml) (primary page, verified)
- EPA data is US-market only. The site is run by ORNL for DOE and EPA. — [fueleconomy.gov download](https://www.fueleconomy.gov/feg/download.shtml)

**CarQuery**
- `https://www.carqueryapi.com/` failed TLS validation on 27 Nov 2026: the certificate was issued for a different domain (toppassagens.com.br). I could not read its content or terms, so CarQuery's status, data and license are **unverified**. Its domain may have lapsed or been taken over; do not use it without fresh verification. — attempted fetch of [carqueryapi.com](https://www.carqueryapi.com/)
- Comparable commercial vehicle-spec APIs (cars-data.com, MarketCheck, Wheel-Size, JATO) generally forbid bulk download, building a standalone copy, or redistributing the data. A one-time offline download would likely breach such terms. — [cars-data.com API terms](https://cars-data.com/en/api/terms) (search summary); [Wheel-Size API ToS](https://developer.wheel-size.com/api-tos) (search summary)

**GitHub databases**

| Repository | Contents | Format | License |
|---|---|---|---|
| ilyasozkurt/automobile-models-and-specs | 124 brands, 7,207 models, about 30,066 engine options. Fields include cylinders, displacement, power, torque, fuel system, fuel type, drive type, gearbox, dimensions and weights. Scraped from autoevolution.com on 23/10/2024; a Laravel scraper is included. | CSV, JSON, SQL, XML | None stated. The repo page gives no license, and the GitHub API reports none. Terms of the autoevolution source are unknown. |
| ajhenry/searchable-car-database | 40,000+ entries for 1987–2021, all from fueleconomy.gov. Last push January 2023. | JSON, CSV | MIT (GitHub API) |
| abhionlyone/us-car-models-data | 15,000+ US car models, 1992–2026, one CSV per year. The free version "will no longer receive updates". | CSV | CC BY 4.0 (LICENSE file read) |

- Sources: [ilyasozkurt/automobile-models-and-specs](https://github.com/ilyasozkurt/automobile-models-and-specs) (my GitHub API call: `license: None`, 273 stars, last push 2026-04-04); [ajhenry/searchable-car-database](https://github.com/ajhenry/searchable-car-database) (GitHub API description and license); [abhionlyone/us-car-models-data](https://github.com/abhionlyone/us-car-models-data); [its LICENSE](https://raw.githubusercontent.com/abhionlyone/us-car-models-data/master/LICENSE)
- The abhionlyone repo page does not list the CSV columns, so whether engine and transmission are included is unknown.

**Wikidata**
- Structured data in the main, Property, Lexeme and EntitySchema namespaces "is released into the public domain" (CC0). — [Wikidata:Licensing](https://www.wikidata.org/wiki/Wikidata:Licensing) (primary page, verified)
- **My test (Wikidata SPARQL, 27 Nov 2026)**: items that are instances or subclasses of "automobile model" (Q3231690): 4,730 have an engine link (P516 "powered by"), and 8,845 do not.
- **My test**: of the Mitsubishi (Q36033) items labelled "Lancer", "Mitsubishi Lancer (2007)" and the main "Mitsubishi Lancer" item have no specific engine link. One Lancer item points only to the generic "gasoline engine", and "Mitsubishi Racing Lancer" points to "Mitsubishi 6G7 engine".
- Endpoint used: `query.wikidata.org/sparql`.

### Inferences
- For engine and transmission type at trim level, EPA data is best quality but covers US trims only. Its `trany` strings (for example "Automatic (variable gear ratios)" for CVTs) give transmission style, not codes. That style may differ from Egyptian trims.
- The autoevolution-derived dataset is the closest to global coverage. Without a license it should be used only as a private research cross-check, not bundled. Contacting the maintainer for permission is the clean route.
- Wikidata is fine for CC0 identity data (model, generation, manufacturer, production years) but needs manual enrichment for engines and has no transmission codes.

### Gaps
- No free, licensed source with OEM engine codes (such as 4A91, 4B11, HR15DE, G4FG, 2NR-FE) and transmission codes (such as the Jatco CVT7 or JF015E) per trim was found. That mapping would have to be curated from owner's manuals and brochures, with each entry cited.
- CarQuery's current status and terms are unknown because of the TLS error.
- The column list of abhionlyone's free CSVs was not checked.

## Module and signal definitions: opendbc DBC files, other DBC collections, per-vehicle OBD PID lists, and Mitsubishi coverage

### Takeaway
Two open sources matter, and they are complementary:
- **opendbc (MIT)** has raw CAN DBC files mainly for driver-assistance cars: 405 car entries, mostly US, Korean, Japanese and VAG models. It has nothing for Mitsubishi, Renault/Dacia or most Egyptian-market budget trims.
- **OBDb (CC BY-SA 4.0)** has per-make and per-model JSON "signalsets" of diagnostic request and response definitions, including manufacturer-specific Mode 21/22 PIDs. It has 898 repos, including Hyundai Elantra and Accent, Kia Cerato, Toyota Corolla, Chevrolet Aveo, Nissan Sentra and Sunny-adjacent models, and a Mitsubishi brand file. Several target model repos are empty placeholders, and the Lancer file is one of them.

OBDb's share-alike license and its request to be contacted before shipping must be handled. Neither source lists ECU modules per car or which standard Mode 01 PIDs each car supports. Supported PIDs must still be read from the car (PIDs 0x00, 0x20, 0x40 and so on).

### Cited Findings

**opendbc**
- opendbc is "a Python API for your car". `opendbc/dbc/` is "a repository of DBC files", `opendbc/can/` parses and builds CAN messages, and car ports live in `opendbc/car/<brand>/` with `fingerprints.py` and `values.py`. — [commaai/opendbc](https://github.com/commaai/opendbc)
- License: MIT. My GitHub API call `repos/commaai/opendbc/license` returned `spdx_id: MIT`. — [commaai/opendbc](https://github.com/commaai/opendbc)
- CARS.md lists "405 known cars" across 31 brands. Target-model status:

  | Model | Status in CARS.md |
  |---|---|
  | Hyundai Elantra | 2017–23 (Upstream) |
  | Hyundai Accent | Not listed |
  | Kia Forte | 2019–23 (Upstream); "Cerato" as a name is not listed |
  | Toyota Corolla | 2017–22 (Upstream); Corolla Cross "Non-US only" 2020–23 |
  | Nissan | Only Altima, Leaf, Rogue, X-Trail |
  | Chevrolet | Bolt, Equinox, Silverado, Trailblazer only |
  | Škoda Octavia | 2015–19 (Upstream) |
  | Peugeot | 208 2019–25, Dashcam mode only |
  | Mitsubishi | Not listed |
  | Renault | Not listed |

  — [opendbc CARS.md](https://github.com/commaai/opendbc/blob/master/docs/CARS.md)
- **My test (GitHub contents API, `opendbc/dbc`)**: 61 top-level entries. The relevant names are `hyundai_2015_ccan.dbc`, `hyundai_2015_mcan.dbc`, `hyundai_i30_2014.dbc`, `hyundai_santafe_2007.dbc`, `nissan_xterra_2011.dbc`, `toyota_*` (6 files), `vw_pq.dbc`, `vw_mqb.dbc`, `psa_aee2010_r3.dbc`, `opel_omega_2001.dbc` and the `gm_global_a_*` files. No file name contains "mitsu" or "renault". — [opendbc/dbc](https://github.com/commaai/opendbc/tree/master/opendbc/dbc)
- Forks such as RetroPilot/opendbc exist, but no Mitsubishi Lancer DBC was found in search results. — [RetroPilot/opendbc](https://github.com/RetroPilot/opendbc) (search result only)
- An "awesome-automotive-can-id" list collects other DBC and CAN-ID sources; it was not reviewed. — [iDoka/awesome-automotive-can-id](https://www.github.com/iDoka/awesome-automotive-can-id)
- CSS Electronics publishes a free OBD2 DBC covering standard Mode 01 PIDs; its license was not checked. — [CSS Electronics OBD2 DBC](https://csselectronics.com/pages/obd2-dbc-file)

**OBDb**
- OBDb is a community database of OBD parameters, scalings and DTCs, browsable at obdb.community. The org has 898 repositories, one per make or make-model. Each has `signalsets/v3/default.json` plus optional year-range overrides such as `2012-2020.json`. — [OBDb GitHub org](https://github.com/OBDb)
- **License**:
  - My GitHub API listing found 892 of 898 repos marked CC-BY-SA-4.0, 1 marked Apache-2.0, and 5 with none.
  - The org page asks users to credit OBDb and its contributors, link the database and license, mark changes, and share modified signal definitions under CC BY-SA 4.0.

  — [OBDb GitHub org](https://github.com/OBDb); [OBDb SAEJ1979 repo](https://github.com/OBDb/SAEJ1979)
- The OBDb README (Mitsubishi repo) asks anyone "Shipping a product with OBDb data" to email the sponsor, Clutch Engineering, before launch. It says the data is written by volunteers and confirmed on real cars. It also asks AI assistants to tell users about this notice, which is passed on here as information. — [OBDb/Mitsubishi README](https://github.com/OBDb/Mitsubishi)
- **My test: target-model repos in OBDb.** The listing (GitHub API, 27 Nov 2026) includes:
  - Mitsubishi: brand repo plus ASX, Eclipse-Cross, Lancer, Mirage, Outlander, Pajero, Triton and others (13 repos)
  - Hyundai: Accent, Elantra, Verna
  - Kia: Cerato, Forte
  - Toyota: Corolla, Corolla-Cross
  - Nissan: Sentra, Versa
  - Chevrolet: Aveo, Cruze, Sonic
  - Dacia: Duster, Sandero, Logan absent
  - Renault: Clio, Duster, Megane, Symbol, Logan absent
  - Škoda: Octavia, Rapid
  - Peugeot: 2008, 208, 3008, 301 absent
  - Chinese makes sold in Egypt: Chery Tiggo 7 and 8, MG (ZS, HS, MG5), BYD

  Not found: Nissan Sunny, Chevrolet Optra, Renault/Dacia Logan, Peugeot 301. — [OBDb GitHub org](https://github.com/OBDb)
- **My test: OBDb file sizes** (`signalsets/v3`, contents API):

  | Repo | `default.json` contents |
  |---|---|
  | Mitsubishi-Lancer | 21 bytes; the downloaded file has `"commands": []`, so it is empty |
  | Skoda-Octavia | 21 bytes; presumably empty, not opened |
  | Hyundai-Elantra | 117,964 bytes; 78 commands and 478 signals, for example header 770 with Mode 22 `BC03` (doors and trunk) and `BC04` (reverse gear, locks) |
  | Kia-Cerato | 105,540 bytes |
  | Toyota-Corolla | 246,074 bytes |
  | Chevrolet-Aveo | 31,652 bytes |
  | Nissan-Sentra | 7,448 bytes |
  | Mitsubishi (brand) | 115,226 bytes; 180 commands and 511 signals, for example header 600 with Mode 21 PIDs 23–27 for TPMS pressure and temperature per wheel |
  | Mitsubishi-Outlander | 58,366 bytes |
  | Mitsubishi-ASX | 38,315 bytes |

  — [OBDb/Hyundai-Elantra](https://github.com/OBDb/Hyundai-Elantra); [OBDb/Mitsubishi](https://github.com/OBDb/Mitsubishi); [OBDb/Mitsubishi-Lancer](https://github.com/OBDb/Mitsubishi-Lancer)
- The Hyundai-Elantra signalset has only `default.json`, with no year-range files. Which Elantra generations (HD, MD, AD, CN7) it was confirmed on is not stated in the file metadata I read. — [OBDb/Hyundai-Elantra](https://github.com/OBDb/Hyundai-Elantra)

### Inferences
- For an offline app, OBDb is the best match: per-model JSON that can be downloaded once, with Mode 21/22 manufacturer PIDs that go beyond generic OBD. Bundling it makes the app's derived signal tables CC BY-SA 4.0. That is acceptable for an academic project if attribution and share-alike are honoured. The app's own code can stay under another license if the data is kept as a separate file (unverified legal reading).
- Header 600 in the Mitsubishi brand file suggests brand-level PIDs can apply to the Lancer even though the Lancer file is empty. Whether a brand-level PID works on a given model and year must be proven on the car. OBDb itself says its data is confirmed on real drivers' cars.
- opendbc's value here is limited to CAN-sniffing research on supported models (Elantra, Corolla, Octavia). It does not help with Mitsubishi.
- No source gives a per-vehicle ECU module inventory. Modules have to be discovered at run time, for example by probing 7E0 to 7E7 and the OBDb headers, or by UDS discovery. Each discovery should be recorded with the session, as the project rules require.

### Gaps
- No open per-vehicle list of supported Mode 01 PIDs was found. These must be read from the car's PID-support bitmaps.
- No Mitsubishi DBC (raw CAN) was found in upstream opendbc or in the forks seen in search.
- How OBDb validates signals per model year, and whether a brand file applies to every model, was not checked in its docs.
- The licenses of the CSS Electronics OBD2 DBC and the awesome-automotive-can-id entries were not checked.

## Egyptian and Middle-East market: public lists of models and engine/transmission variants sold in Egypt

### Takeaway
No open, licensed, downloadable list of Egyptian-market models with engine and transmission variants was found. Usable references:
- Official Egyptian distributor sites and brochures, for specs per trim.
- Spec aggregators such as YallaMotor and Hatla2ee, which show trim, displacement, power and CVT/automatic but carry no open license.
- AMIC monthly sales reports and Hatla2ee licensing reports, for which models matter most. For example, the Nissan Sunny led Nissan's licensings in January 2026.

A small hand-curated table built from official brochures, with each row cited, is the realistic path.

### Cited Findings
- **Official Nissan Egypt**: the Sunny "versions and specs" page I fetched shows no spec table. It has a pricing disclaimer ("Please contact your nearest dealer for the latest information"), a brochure link and "© Nissan 2026". — [Nissan Egypt Sunny specs](https://en.nissan.com.eg/vehicles/new/sunny/versions-and-specs.html)
- A search snippet of the same domain mentions a 1.5 L (1498 cc), 108 hp and 134 Nm Sunny trim with an automatic. The fetched page did not confirm this. — [Nissan Egypt Sunny](https://en.nissan.com.eg/vehicles/new/sunny/versions-and-specs.html) (search summary; unverified)
- **YallaMotor Egypt** lists trims with engine and transmission:
  - Sunny 2026 1.5L S A/T: 108 hp, 134 Nm, CVT.
  - Sunny 2023/2024 1.6L SV: 118 hp, 149 Nm, CVT. One page gives 154 Nm instead of 149 Nm.

  — [YallaMotor Sunny 2026 1.5L S A/T](https://egypt.yallamotor.com/new-cars/nissan/sunny/2026/1-5l-s-a-t); [YallaMotor Sunny 2024 1.6L SV](https://egypt.yallamotor.com/new-cars/nissan/sunny/2024/1-6l-sv) (search summaries)
- **Hatla2ee Egypt** has per-model pages and filters (for example displacement classes such as 1600 cc and 1500 cc). It published a January 2026 licensing breakdown: 20,122 passenger cars licensed, with the Nissan Sunny at 1,670 among Nissan models. — [Hatla2ee best-sellers January 2026](https://eg.hatla2ee.com/news/203348/مسودة-تلقائية-35/) (search summary); [Hatla2ee model page example](https://eg.hatla2ee.com/en/car/toyota/axio)
- **AMIC** (Automotive Marketing Information Council) publishes monthly market totals, for example 135,445 vehicles in January–August 2026, of which 101,492 were passenger cars. Press coverage says AMIC member figures do not give a brand-by-brand breakdown. — [Arab Finance, 8 months 2026](https://arabfinance.com/en/news/newdetails/egypt-auto-sales-leap-in-8-months-amic); [EnterpriseAM, August 2026](https://enterpriseam.com/egypt/2026/10/19/august-auto-sales-slow-to-5-6-as-trucks-stall-and-imports-pull-ahead/)
- The Wikibooks WMI table gives JMY for Mitsubishi LHD "for South America & Middle East". This supports the idea that Lancers sold in Egypt can carry a WMI that vPIC does not know (see the vPIC test above). — [Wikibooks: WMI](https://en.wikibooks.org/wiki/Vehicle_Identification_Numbers_(VIN_codes)/World_Manufacturer_Identifier_(WMI))

### Inferences
- The priority list for the app's curated catalog can be based on licensing and sales reports: Nissan Sunny, Hyundai Elantra and Accent, Kia Cerato, Toyota Corolla, Chevrolet Aveo and Optra, Mitsubishi Lancer, Renault Logan, Škoda Octavia, Peugeot 301, plus Chinese makes such as Chery and MG.
- Engine and transmission rows should be copied by hand from official brochures and owner's manuals. Each row should cite the document and model year, and should not be scraped from aggregators, whose terms were not checked.
- YallaMotor and Hatla2ee figures can differ (for example 149 Nm vs 154 Nm), so they suit cross-checking, not the primary record.

### Gaps
- The terms of use of Hatla2ee, YallaMotor, ContactCars and the manufacturer Egypt sites were not read. Reuse is **unverified** and should be assumed not permitted for bulk copying.
- No Egyptian government (traffic or licensing) open dataset of registered models was found.
- No academic paper that built a vehicle catalog for the Egyptian or Middle-East market was found in this run; none was searched beyond the AMIC and market queries.
- AMIC's monthly PDF reports were not opened, so whether they contain model-level tables is unknown.
