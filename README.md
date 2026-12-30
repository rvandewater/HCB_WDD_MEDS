# HCB-WDD MEDS Extraction ETL

[![PyPI - Version](https://img.shields.io/pypi/v/HCB-WDD-MEDS)](https://pypi.org/project/HCB-WDD-MEDS/)
[![tests](https://github.com/rvandewater/HCB_WDD_MEDS/actions/workflows/tests.yaml/badge.svg)](https://github.com/rvandewater/HCB_WDD_MEDS/actions/workflows/tests.yaml)
[![synthetic-etl](https://github.com/rvandewater/HCB_WDD_MEDS/actions/workflows/synthetic-etl.yaml/badge.svg)](https://github.com/rvandewater/HCB_WDD_MEDS/actions/workflows/synthetic-etl.yaml)
[![code-quality](https://github.com/rvandewater/HCB_WDD_MEDS/actions/workflows/code-quality-main.yaml/badge.svg)](https://github.com/rvandewater/HCB_WDD_MEDS/actions/workflows/code-quality-main.yaml)
![python](https://img.shields.io/badge/-Python_3.11--3.13-blue?logo=python&logoColor=white)
[![license](https://img.shields.io/badge/License-MIT-green.svg?labelColor=gray)](https://github.com/rvandewater/HCB_WDD_MEDS#license)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25602529.svg)](https://doi.org/10.5281/zenodo.25602529)

An ETL to extract the Hospital Clinic Barcelona Ward Deterioration Dataset (HCB-WDD) into the MEDS format. Built on [MEDS-Extract](https://github.com/mmcdermott/MEDS_extract), with
code metadata enriched by [suMEDS](https://github.com/rvandewater/suMEDS).

The [dataset](https://physionet.org/content/barcelona-ward-deterioration/1.0/) (v1.0) holds 22,146 general-ward
stays of 17,457 adults admitted to Hospital Clinic de Barcelona in 2022, with vital signs, labs and
diagnoses. It was made to study deterioration on the ward: unplanned ICU transfer or death in hospital.
It is credentialed: you need a PhysioNet account that has signed its data use agreement.

## Usage

```bash
pip install HCB-WDD-MEDS
meds-extract-run spec=HCB-WDD output_dir=$MEDS_OUTPUT_DIR
```

Raw data is downloaded from PhysioNet with the credentials in the environment variables
`DATASET_DOWNLOAD_USERNAME` and `DATASET_DOWNLOAD_PASSWORD`. To run on raw data you already have, add
`do_download=false input_dir=$RAW_INPUT_DIR`.
The output is a MEDS dataset (`data/` and `metadata/`, per the
[MEDS standard](https://medical-event-data-standard.github.io/)), with the dataset name and version
recorded in `metadata/dataset.json`.

## How this ETL is defined

The whole ETL is one MESSY file,
[`src/HCB_WDD_MEDS/event_configs.yaml`](src/HCB_WDD_MEDS/event_configs.yaml): `etl:` holds
the run settings and the post-stages, every other top-level key except `_defaults` and `sources` is a
raw table whose rows become MEDS events, and `sources:` says where the raw data lives. The
`MEDS_extract.pipelines` entry point in `pyproject.toml` registers it as `HCB-WDD`, and
MEDS-Extract's `meds-extract-run` does the rest. After the canonical stages, the spec runs, in this
order:

1. `sumeds_link_unit_siblings`: codes that differ only in their unit get the code without it as a parent;
2. `sumeds_normalize_units`: every `unit` in UCUM;
3. `sumeds_enrich`: vocabulary tags, titles and parents (see below).

## Events

| Code                              | Source                           | Time                   | Value          |
| --------------------------------- | -------------------------------- | ---------------------- | -------------- |
| `GENDER//<M, F, UNK>`             | `demographic.sex`                | none (static)          |                |
| `NATIONALITY//<ISO code, UNK>`    | `demographic.natio_ref`          | none (static)          |                |
| `MEDS_BIRTH`                      | `ward_stays.age_at_admission`    | see [Births](#births)  |                |
| `MEDS_DEATH`                      | `ward_stays.hosp_mortality_date` | see [Deaths](#deaths)  |                |
| `HOSPITAL_ADMISSION`              | `ward_stays.hosp_adm_date`       | admission              |                |
| `AGE_AT_ADMISSION//<band>`        | `ward_stays.age_at_admission`    | admission              |                |
| `WARD_ADMISSION//<unit>`          | `ward_stays.start_date`          | start of the ward stay |                |
| `WARD_DISCHARGE//<unit>`          | `ward_stays.end_date`            | end of the ward stay   |                |
| `ICU_ADMISSION`                   | `ward_stays.to_icu`              | end of the ward stay   |                |
| `ICU_LENGTH_OF_STAY`              | `ward_stays.icu_los`             | hospital discharge     | days           |
| `HOSPITAL_DISCHARGE`              | `ward_stays.hosp_disch_date`     | discharge              |                |
| `DIAGNOSIS//ICD10CM//<code, UNK>` | `diagnostics.icd10_code`         | hospital discharge     |                |
| `LAB//<item>`                     | `labs`                           | `extract_date`         | number or text |
| `VITAL//<item>`                   | `vitals`, numeric                | `result_date`          | number         |
| `VITAL//<item>//<value>`          | `vitals`, categorical            | `result_date`          |                |

Extension columns: `episode_ref` (the hospital admission), `stay_id` (the ward stay), and for diagnoses
`diag_id`, `diagnosis_class` (`P` principal, `S` secondary) and `poa` (present on admission: `Y`, `N`, or
`E` for exempt).

**Not extracted:** `demog_id` (an internal key), `care_level_type_ref` (always `WARD`), and
`next_care_level`, `hosp_los`, `hosp_mortality_bin` and `discharge_to_dead_interval`, which other events
already express and which would give away the outcome.

## Code metadata

Every code has a `description` in `metadata/codes.parquet`:

- **Labs:** the LOINC name and the local name, the `unit`, and a `LOINC//<code>` parent, all from
    `laboratory_dic`. About 95% of lab events have a LOINC parent. `N.D.` and `NA` are read as no unit.
- **Vitals:** English names written in the spec. The release does not state their units. The authors' code
    repository gives those of `FC`, `FR`, `TEMP`, `P_ART_S` and `PULSIOX`, and the authors confirmed those of
    `FIO2`, `O2_Q`, `GLIC_CAPIL`, `PESO` and `TALLA`. Only mmHg for `P_ART_D` and `P_ART_M` is inferred, from
    `P_ART_S`. Categorical values are translated by
    `vitals_values_dic`.
- **Diagnoses and wards:** `icd10_dic` (with `icd10_level`) and `ou_med_ref_dic`.
- Original-language labels are kept in `lab_descr`, `value_name_es` and `unit_name_ca`.
- Units are UCUM where suMEDS knows the spelling; 36 lab spellings are kept as recorded.

## Enriching code metadata with suMEDS

External-ontology work lives in [suMEDS](https://github.com/rvandewater/suMEDS), not in this ETL. The
package ships its rules,
[`src/HCB_WDD_MEDS/sumeds_rules.yaml`](src/HCB_WDD_MEDS/sumeds_rules.yaml), registered in
suMEDS's `sumeds.rules` entry-point group under the spec's name, `HCB-WDD`, so
`--rules HCB-WDD` works for any suMEDS command, and the spec's `sumeds_enrich` stage applies
them.

`metadata/dataset.json` says whether a build is enriched: `sumeds_enrichment.enriched` is `true` (with
the rules, pack source and coverage) or `false` (with the error and the `retry` command):

```bash
jq .sumeds_enrichment.enriched $MEDS_OUTPUT_DIR/metadata/dataset.json
```

Enrichment soft-fails: without internet access, say, the ETL still succeeds with
`metadata/codes.parquet` as MEDS-Extract wrote it. The warning, with the command that finishes the
enrichment, is in `$MEDS_OUTPUT_DIR/.logs/pipeline.log`. Running `meds-extract-run` again does not retry
the stage; `suMEDS-enrich` does:

```bash
suMEDS-enrich $MEDS_OUTPUT_DIR
# Air-gapped: from a copy of the sumeds-ontologies packs directory
suMEDS-enrich $MEDS_OUTPUT_DIR --ontology-source /path/to/sumeds-ontologies/ontologies --offline
# The plain, unenriched ETL
meds-extract-run spec=HCB-WDD output_dir=$MEDS_OUTPUT_DIR skip_stages=[sumeds_enrich]
# Make a failed enrichment fail the run
meds-extract-run spec=HCB-WDD output_dir=$MEDS_OUTPUT_DIR "overrides=['++stage_cfg.strict=true']"
```

Enrichment never overwrites what the ETL wrote: descriptions and `parent_codes` stay, and new parents
are appended.

The rules validate ICD-10-CM codes and categories against suMEDS's pack, and add the code, its ancestors and
the nearest ancestor that is in the dataset as parents. The release also generalises some diagnoses to
ranges such as `I30-I5A`; those are not ICD-10-CM codes and get no parents.

## Data notes

Read these before defining a task. Counts come from aggregate queries on v1.0. Notes marked † come from the
extraction and de-identification code that the authors published in 2025
([Clinical_Deterioration_models](https://github.com/xborrat/Clinical_Deterioration_models)); the released
version may differ from it. "The authors confirmed" refers to their answers to our questions by email in
December 2026.

### Births

- **`MEDS_BIRTH` is an estimate.** The release has no birth date and no exact age, only an age band per
    admission. The birth is the patient's first hospital admission minus the middle of the band (`60-69`
    gives 65 years), following the midpoint rule of
    [alignEHR#54](https://github.com/rvandewater/alignEHR/issues/54). It is off by up to about 5 years.
- **`90+` gives 90.5 years**, the youngest age it allows plus half a year. The true age can be much higher.
- **1,959 of the 17,457 patients have no `MEDS_BIRTH`**, because their band is suppressed (`*`) or wider than 10
    years, such as `18-79`. The middle of such a band would say nothing about the patient. They are not a
    random group, so do not drop them without a check. All patients are adults.
- Ages computed from `MEDS_BIRTH` take only eight values at the first admission. Treat age as a category, not
    as a continuous variable. `AGE_AT_ADMISSION//<band>` keeps the band of every admission as recorded; bands
    can overlap.
- **`MEDS_BIRTH` comes decades before the first admission.** Use `HOSPITAL_ADMISSION`, not a patient's first
    event, as the start of their record.

### Deaths

- **Only the date is known.** A death in hospital on the discharge date is placed at the discharge time, so
    it shares a timestamp with `HOSPITAL_DISCHARGE`. Every other death is placed at 23:59:59 of its date.
- **45 patients have events after `MEDS_DEATH`**, because the source dates their death before the recorded
    discharge. The authors confirmed that the discharge date is sometimes administrative and can differ from the
    date of death. The events are kept as recorded.
- **Deaths after discharge are included** (most of the 2,521). The authors confirmed that the dates come from
    hospital records and the regional health system, so they cover deaths outside the hospital, up to the data
    extraction in 2025. No `MEDS_DEATH` means no death recorded by then. The exact extraction date is not
    given, and the date shift hides how long each patient was followed, so there is no exact censoring time.
- To find deaths in hospital, look for `MEDS_DEATH` at or before `HOSPITAL_DISCHARGE`. The source's own flag,
    `hosp_mortality_bin`, also counts deaths up to one day after discharge†, so it marks a few more
    patients (760 in all).

### Time

- **Lab times are not when the result was known**, but probably when the sample was taken. The source system
    has a separate result time. The authors confirmed that it is not in the release, and plan no new release
    soon. A model that uses labs at their timestamp may see them before a clinician could.
- **Dates are shifted per patient by whole weeks**†. Intervals, weekdays and times of day are real; calendar
    years and dates are not.
- **Measurements stop at the end of 2022**, also for stays that continued into 2023. The authors meant to
    include data through the end of each episode, but in v1.0 at least 328 stays (1.5%) have no vitals or labs
    after that point, although they last a day or more longer. The stay, discharge and death events after it are present.
    Read a long gap at the end of a stay as missing data, not as a stable patient.
- **Diagnoses sit at discharge**, also those present on admission, because the release does not say when
    they were coded. Do not use them to predict during the stay.

### Cohort and content

- **ICU stays are not released.** There is no ICU discharge event, and measurements stop during an ICU stay.
- ICU transfers are rare: 107 stays of 96 patients.
- `UNK` in sex, nationality, age and diagnosis means suppressed for de-identification. Suppression
    targets rare combinations, so `UNK` is not missing at random.
- Censored labs such as `<5` have a `text_value` and no `numeric_value`.
- `NEWS_2` is a score computed from other vitals in this table.
- **One vital code can mix methods**†: `P_ART_S` holds invasive and cuff pressures, `TEMP` several body sites, and
    `FC` ECG, cuff and pulse rates.
- Exact duplicate rows (609 thousand vitals, about 1,300 labs) are kept once. For vitals, that merging may explain
    them. Implausible values are not removed.
- `ICU_LENGTH_OF_STAY` counts calendar days (midnights passed), not periods of 24 hours†.

## Testing

The release cannot be used in CI, so
[`tests/conftest.py`](tests/conftest.py) writes a tiny, fully synthetic input in its layout:

- [`tests/e2e_synthetic_test.py`](tests/e2e_synthetic_test.py) runs `meds-extract-run spec=HCB-WDD` over it without the enrichment stage and checks the output;
- [`tests/test_config.py`](tests/test_config.py) checks that the spec loads and that every event describes its codes;
- [`tests/test_sumeds_rules.py`](tests/test_sumeds_rules.py) and
    [`tests/test_run_with_enrichment.py`](tests/test_run_with_enrichment.py) are suMEDS's shared contract
    tests (`sumeds.testing.contracts`, see suMEDS's
    [Testing an ETL](https://github.com/rvandewater/suMEDS/blob/main/docs/testing.md)). They check the
    rules, the post-stage order, and the enrichment against a tiny local ontology source, offline,
    including its soft failure, `suMEDS-enrich` retry and `strict`.

The [Synthetic ETL workflow](.github/workflows/synthetic-etl.yaml) also generates raw files from the
spec with [MESSY-synth](https://pypi.org/project/MESSY-synth/) and runs the ETL over them. All of these
check the spec's mechanics, not its agreement with the real release; never commit raw data or MEDS output
derived from it.

```bash
uv sync --group dev
uv run pre-commit install
uv run pytest tests/ -v
uv run pre-commit run --all-files
```

## Summary statistics

`tests/regression/full_summary_stats.json` is a
[meds_summary_stats](https://github.com/Medical-Event-Data-Standard/meds_summary_stats) fingerprint of
the MEDS dataset this ETL builds from the full release: counts, code-vocabulary digests, value and time
distributions, code-metadata coverage, splits and schema. It names no code and reports no cell of fewer
than 20 subjects and no minimum or maximum, which is what makes it safe to commit. Its diff shows what
an ETL change did to the output. Regenerate it in every pull request that changes the output, from a
build of that branch:

```bash
# Build the release with this checkout, then summarize it
scripts/summary_stats.sh full --input-dir $RAW_INPUT_DIR
# Or summarize a build of this checkout you already have
scripts/summary_stats.sh full --meds-dir $MEDS_OUTPUT_DIR
```

Both print how the statistics changed against the committed baseline before overwriting it, and refuse
a build whose enrichment failed. Add `--compare` to check a build without writing anything; it exits 1
when [`tests/regression/policy.yaml`](tests/regression/policy.yaml) flags an error. The
[Summary stats workflow](.github/workflows/summary-stats.yaml) warns when a pull request changes `src/`
without regenerating the baseline.

## Releasing

Set up a [PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/) for this repository (see
[the template's instructions](https://github.com/Medical-Event-Data-Standard/ETL_MEDS_Template#pypi)),
then push a version tag (e.g. `git tag 0.1.0 && git push origin 0.1.0`): the release workflow builds,
publishes to PyPI and creates a signed GitHub release. Zenodo archives each
GitHub release ([`.zenodo.json`](.zenodo.json) holds its metadata); see [Citation](#citation).

This repository was generated from the
[ETL_MEDS_Template](https://github.com/Medical-Event-Data-Standard/ETL_MEDS_Template) copier template;
run `uvx copier update` (with a clean git tree) to pull in template improvements.

## Breaking changes

Each release that changes the output (codes, columns, values) gets an entry here, newest first: what
changed, from which version, and how to migrate (an old → new code mapping or regex).

### 0.2.0 (from 0.1.0)

- New event `MEDS_BIRTH`, an estimate from the age band, for the 15,498 patients with a usable band (see
    [Births](#births)). It is now their first event, so code that reads a patient's first event or the length of
    their record as the hospital stay must use `HOSPITAL_ADMISSION` instead. No other event changes. To get the
    0.1.0 output, drop the rows with the code `MEDS_BIRTH`.

## Citation

If you use this ETL, cite this software and the dataset you built with it.

**This ETL.** Every GitHub release of this repository is archived on [Zenodo](https://zenodo.org/); the DOI
[10.5281/zenodo.25602529](https://doi.org/10.5281/zenodo.25602529) covers all versions and always resolves to the
latest one. GitHub's *Cite this repository* button reads [`CITATION.cff`](CITATION.cff).

```bibtex
@software{vandewater2026hcbwddmeds,
  author = {van de Water, Robin},
  title = {{HCB-WDD-MEDS}: a {MEDS-Extract} {ETL} for the {Hospital} {Clinic} {Barcelona} {Ward} {Deterioration} {Dataset}},
  year = {2026},
  publisher = {Zenodo},
  doi = {10.5281/zenodo.25602529},
  url = {https://doi.org/10.5281/zenodo.25602529}
}
```

**HCB-WDD**, as its [PhysioNet page](https://physionet.org/content/barcelona-ward-deterioration/1.0/) asks: the
dataset and PhysioNet's standard citation. The page lists no separate paper.

- Borrat Frigola, X., Peñafiel Macías, P. A., Ros Alonso, J., Colomé Xicoy, L., Sanjuan, G., Muñoz Rojas, G., Frid, S. A., Marrero Garcia, R., Ferrando, C., & Armengol de la Hoz, M. Á. (2026). Hospital Clinic Barcelona Ward Deterioration Dataset (version 1.0). PhysioNet. RRID:SCR_007345. <https://doi.org/10.13026/34wm-z966>
- Pollard, T., Moody, B. E., Lehman, L., Gow, B., Fernandes, C., Xie, C., Johnson, A., Mark, R. G., & Heldt, T. (2026). PhysioNet as a global platform for biomedical research. Nature Health, 1(8), 792–795. <https://doi.org/10.1038/s44360-026-00096-z>

```bibtex
@misc{borratfrigola2026hcbwdd,
  author = {Borrat Frigola, X. and Pe{\~n}afiel Mac{\'i}as, P. A. and Ros Alonso, J. and Colom{\'e} Xicoy, L. and Sanjuan, G. and Mu{\~n}oz Rojas, G. and Frid, S. A. and Marrero Garcia, R. and Ferrando, C. and Armengol de la Hoz, M. {\'A}.},
  title = {Hospital Clinic Barcelona Ward Deterioration Dataset},
  howpublished = {PhysioNet},
  note = {Version 1.0. RRID:SCR\_007345},
  year = {2026},
  doi = {10.13026/34wm-z966},
  url = {https://doi.org/10.13026/34wm-z966}
}

@article{pollard2026physionet,
  author = {Pollard, Tom and Moody, Benjamin and Lehman, Li-wei and Gow, Brian and Fernandes, Chrystinne and Xie, Chen and Johnson, Alistair and Mark, Roger and Heldt, Thomas},
  title = {{PhysioNet} as a global platform for biomedical research},
  journal = {Nature Health},
  volume = {1},
  number = {8},
  pages = {792--795},
  year = {2026},
  doi = {10.1038/s44360-026-00096-z}
}
```
