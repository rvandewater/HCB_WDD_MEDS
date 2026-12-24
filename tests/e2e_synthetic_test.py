"""End-to-end run of the packaged ETL over a tiny, fully synthetic input.

This writes a few made-up rows in the layout the spec reads and runs
`meds-extract-run spec=HCB-WDD` over them with downloading disabled. Driving it through the
registered name rather than a path makes this test cover the entry-point registration too. It leaves out
the spec's suMEDS enrichment stage (`skip_stages=[sumeds_enrich]`), which would otherwise fetch ontology
packs; `test_run_with_enrichment.py` runs it over the same input, offline. It checks the spec's
mechanics (column references, parsing, units), not that a real release still matches the spec: only a
run over the real files can do that, see "Summary statistics" in the README.
"""

from datetime import datetime, timedelta
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq
import pytest
from conftest import N_SUBJECTS, read_events
from meds import CodeMetadataSchema, DataSchema
from sumeds.testing import dataset_metadata, read_codes, run_cli

SPEC = "HCB-WDD"
RAW_VERSION = "1.0"


@pytest.fixture(scope="session")
def meds_output(tmp_path_factory, raw_dir: Path) -> Path:
    """The plain ETL: every stage but `sumeds_enrich`."""
    output_dir = tmp_path_factory.mktemp("plain") / "MEDS_cohort"
    run_cli(
        "meds-extract-run",
        f"spec={SPEC}",
        f"output_dir={output_dir}",
        "do_download=false",
        f"input_dir={raw_dir}",
        "skip_stages=[sumeds_enrich]",
    )
    return output_dir


def test_layout_and_identity(meds_output: Path):
    data_files = sorted((meds_output / "data").rglob("*.parquet"))
    assert data_files, f"no data shards under {meds_output / 'data'}"
    for fp in data_files:
        DataSchema.validate(pq.read_table(fp))
    dataset = dataset_metadata(meds_output)
    assert dataset["dataset_name"] == SPEC
    assert dataset["dataset_version"].startswith(f"{RAW_VERSION}:")
    assert (meds_output / "metadata" / "subject_splits.parquet").exists()


def test_events(meds_output: Path):
    data = read_events(meds_output)
    assert data["subject_id"].n_unique() == N_SUBJECTS
    assert set(data["code"]) == {
        "GENDER//M",
        "GENDER//F",
        "GENDER//UNK",
        "NATIONALITY//ES",
        "NATIONALITY//FR",
        "NATIONALITY//UNK",
        "MEDS_BIRTH",
        "MEDS_DEATH",
        "HOSPITAL_ADMISSION",
        "HOSPITAL_DISCHARGE",
        "AGE_AT_ADMISSION//18-79",
        "AGE_AT_ADMISSION//40-49",
        "AGE_AT_ADMISSION//50-59",
        "AGE_AT_ADMISSION//60-69",
        "AGE_AT_ADMISSION//90+",
        "AGE_AT_ADMISSION//UNK",
        "WARD_ADMISSION//MED",
        "WARD_ADMISSION//007",
        "WARD_DISCHARGE//MED",
        "WARD_DISCHARGE//007",
        "ICU_ADMISSION",
        "ICU_LENGTH_OF_STAY",
        "DIAGNOSIS//ICD10CM//I50.23",
        "DIAGNOSIS//ICD10CM//I10",
        "DIAGNOSIS//ICD10CM//I30-I5A",
        "DIAGNOSIS//ICD10CM//UNK",
        "LAB//FAKELAB1",
        "LAB//FAKELAB2",
        "VITAL//FC",
        "VITAL//TEMP",
        "VITAL//NEWS_2",
        "VITAL//DOLOR_ENO",
        "VITAL//DOLOR_ENO//ASLEEP",
        "VITAL//O2_DIS//MASK",
    }


def test_one_estimated_birth_per_patient_with_a_usable_band(meds_output: Path):
    births = read_events(meds_output).filter(pl.col("code") == "MEDS_BIRTH").sort("subject_id")

    def born(admission: datetime, age: float) -> datetime:
        return admission - timedelta(days=age * 365.25)

    assert births.select("subject_id", "time").rows() == [
        (1, born(datetime(2030, 1, 1, 8), 65)),  # the middle of 60-69
        (2, born(datetime(2031, 2, 1, 10), 90.5)),  # 90+, from the first of two episodes
        # Patient 4 is 40-49 and later 50-59: the first episode counts.
        *((p, born(datetime(2033, 1, 1, 10), 45)) for p in range(4, N_SUBJECTS)),
        # None for patient 3 (suppressed) and the last one (18-79).
    ]


def test_one_death_per_patient_at_the_documented_time(meds_output: Path):
    deaths = read_events(meds_output).filter(pl.col("code") == "MEDS_DEATH").sort("subject_id")
    assert deaths.select("subject_id", "time").rows() == [
        (1, datetime(2030, 1, 9, 12)),  # in hospital, on the discharge date: the discharge time
        (2, datetime(2031, 5, 1, 23, 59, 59)),  # after discharge: the end of the date, once for two episodes
        (3, datetime(2032, 2, 3, 23, 59, 59)),  # in hospital, before the recorded discharge
    ]


def test_episode_events_are_not_repeated_per_stay(meds_output: Path):
    one = read_events(meds_output).filter(pl.col("subject_id") == 1)
    counts = dict(one.group_by("code").len().iter_rows())
    assert counts["HOSPITAL_ADMISSION"] == counts["HOSPITAL_DISCHARGE"] == 1
    assert counts["AGE_AT_ADMISSION//60-69"] == counts["ICU_ADMISSION"] == 1
    # Exact duplicate measurements are kept once.
    assert counts["VITAL//FC"] == counts["LAB//FAKELAB1"] == 1


def test_outcomes_and_diagnoses_are_not_known_early(meds_output: Path):
    one = read_events(meds_output).filter(pl.col("subject_id") == 1)
    times = dict(one.select("code", "time").iter_rows())
    discharge = datetime(2030, 1, 9, 12)
    assert times["ICU_ADMISSION"] == datetime(2030, 1, 3, 10)
    assert times["ICU_LENGTH_OF_STAY"] == times["DIAGNOSIS//ICD10CM//I50.23"] == discharge
    assert times["DIAGNOSIS//ICD10CM//UNK"] == discharge
    # No column that gives the outcome away rides along with earlier events.
    leaky = {"to_icu", "next_care_level", "icu_los", "hosp_los", "hosp_mortality_bin", "hosp_mortality_date"}
    assert not leaky & set(one.columns)


def test_values(meds_output: Path):
    data = read_events(meds_output)
    values = {
        (s, c): (n, t)
        for s, c, n, t in data.select("subject_id", "code", "numeric_value", "text_value").iter_rows()
    }
    assert values[1, "LAB//FAKELAB1"] == (pytest.approx(1.1), None)
    assert values[2, "LAB//FAKELAB1"] == (None, "<0.2")  # censored: no number
    assert values[1, "VITAL//DOLOR_ENO"] == (3, None)
    assert values[2, "VITAL//DOLOR_ENO//ASLEEP"] == (None, None)


def test_code_metadata(meds_output: Path):
    CodeMetadataSchema.validate(pq.read_table(meds_output / "metadata" / "codes.parquet"))
    rows = read_codes(meds_output)
    observed = set(read_events(meds_output)["code"])
    assert not [code for code in observed if not rows[code]["description"]]
    assert rows["LAB//FAKELAB1"]["description"] == "Made-up creatinine name (Prova u)"
    assert rows["LAB//FAKELAB1"]["parent_codes"] == ["LOINC//2160-0"]
    assert rows["LAB//FAKELAB1"]["unit"] == "mg/dL"
    assert rows["LAB//FAKELAB2"]["description"] == "Prova dos"
    assert rows["LAB//FAKELAB2"]["unit"] is None
    assert rows["LAB//FAKELAB2"]["parent_codes"] is None
    assert rows["VITAL//FC"]["unit"] == "{beats}/min"
    assert rows["VITAL//NEWS_2"]["unit"] is None
    assert "mask" in rows["VITAL//O2_DIS//MASK"]["description"]
    assert "Surgery" in rows["WARD_ADMISSION//007"]["description"]
    assert rows["DIAGNOSIS//ICD10CM//I30-I5A"]["description"] == "Made-up block title"
    assert "suppressed" in rows["DIAGNOSIS//ICD10CM//UNK"]["description"]
