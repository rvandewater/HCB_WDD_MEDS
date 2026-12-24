"""A tiny synthetic HCB-WDD-shaped input, shared by the tests.

Every value is made up.
"""

from pathlib import Path

import polars as pl
import pytest

N_SUBJECTS = 10  # MEDS-Extract needs at least one subject in each of the train, tuning and held-out splits

# Patient 1 has two stays in one episode, the first ending in the ICU, and dies at discharge. Patient 2 has
# two episodes and dies after the second. Patient 3 dies the day before the recorded discharge. Patients 1, 2
# and 4 to 9 have an age band that gives a birth; those of patients 3 (suppressed) and 10 (wide) do not.
# Patient 4 moves to the next band between two episodes.
_STAY_COLUMNS = (
    "stay_id,episode_ref,start_date,end_date,care_level_type_ref,ou_med_ref,seq_num,next_care_level,to_icu,"
    "icu_los,hosp_adm_date,hosp_disch_date,hosp_los,hosp_mortality_bin,hosp_mortality_date,"
    "discharge_to_dead_interval,patient_ref,age_at_admission"
)
_STAYS = [
    "S1,E1,2030-01-01 10:00:00,2030-01-03 10:00:00,WARD,MED,1,ICU,1,2,2030-01-01 08:00:00,"
    "2030-01-09 12:00:00,8,1,2030-01-09,0,1,60-69",
    "S1B,E1,2030-01-05 10:00:00,2030-01-09 12:00:00,WARD,007,2,,0,,2030-01-01 08:00:00,"
    "2030-01-09 12:00:00,8,1,2030-01-09,0,1,60-69",
    "S2,E2,2031-02-01 10:00:00,2031-02-04 10:00:00,WARD,MED,1,,0,,2031-02-01 10:00:00,"
    "2031-02-04 10:00:00,3,0,2031-05-01,86,2,90+",
    "S2B,E2B,2031-03-01 10:00:00,2031-03-04 10:00:00,WARD,MED,1,,0,,2031-03-01 10:00:00,"
    "2031-03-04 10:00:00,3,0,2031-05-01,58,2,90+",
    "S3,E3,2032-02-01 10:00:00,2032-02-04 10:00:00,WARD,MED,1,,0,,2032-02-01 10:00:00,"
    "2032-02-04 10:00:00,3,1,2032-02-03,-1,3,*",
    *(
        f"S{p},E{p},2033-01-01 10:00:00,2033-01-02 10:00:00,WARD,MED,1,,0,,2033-01-01 10:00:00,"
        f"2033-01-02 10:00:00,1,0,,,{p},{'18-79' if p == N_SUBJECTS else '40-49'}"
        for p in range(4, N_SUBJECTS + 1)
    ),
    "S4B,E4B,2033-06-01 10:00:00,2033-06-02 10:00:00,WARD,MED,1,,0,,2033-06-01 10:00:00,"
    "2033-06-02 10:00:00,1,0,,,4,50-59",
]

TABLES = {
    "demographic": [
        "patient_ref,sex,demog_id,natio_ref",
        "1,1,D1,ES",
        "2,2,D2,*",
        "3,*,D3,FR",
        *(f"{p},1,D{p},ES" for p in range(4, N_SUBJECTS + 1)),
    ],
    "ward_stays": [_STAY_COLUMNS, *_STAYS],
    "diagnostics": [
        "episode_ref,class,poa,diag_id,icd10_code",
        "E1,P,Y,G1,I50.23",
        "E1,S,N,G2,",
        "E2,P,Y,G3,I30-I5A",
        "E3,P,E,G4,I10",
    ],
    "icd10_dic": [
        "icd10_code,level,description",
        "I50.23,code,Made-up heart title",
        "I30-I5A,block,Made-up block title",
        "I10,category,Made-up pressure title",
    ],
    "labs": [
        "stay_id,lab_sap_ref,result_num,result_txt,extract_date",
        "S1,FAKELAB1,1.1,,2030-01-01 11:00:00",
        "S1,FAKELAB1,1.1,,2030-01-01 11:00:00",
        "S2,FAKELAB1,,<0.2,2031-02-01 11:00:00",
        "S3,FAKELAB2,,made-up text,2032-02-01 11:00:00",
    ],
    "laboratory_dic": [
        "lab_sap_ref,lab_descr,units,loinc_code,loinc_name",
        "FAKELAB1,Prova u,mg/dL,2160-0,Made-up creatinine name",
        "FAKELAB2,Prova dos,N.D.,none,",
    ],
    "vitals": [
        "stay_id,result_date,result_num,result_txt,rc_sap_ref",
        "S1,2030-01-01 11:00:00,80,,FC",
        "S1,2030-01-01 11:00:00,80,,FC",
        "S1,2030-01-01 11:00:00,36.5,,TEMP",
        "S1,2030-01-01 11:00:00,,3,DOLOR_ENO",
        "S2,2031-02-01 11:00:00,,ASLEEP,DOLOR_ENO",
        "S2,2031-02-01 11:00:00,,MASK,O2_DIS",
        "S2,2031-02-01 11:00:00,2,,NEWS_2",
    ],
    "vitals_values_dic": [
        "rc_sap_ref,result_txt,descr,English",
        "DOLOR_ENO,3,tres,three",
        "DOLOR_ENO,ASLEEP,dormido,asleep",
        "O2_DIS,MASK,mascarilla,mask",
    ],
    "ou_med_ref_dic": ["ou_med_ref,descr,English", "MED,Medicina,Medicine", "007,Cirurgia,Surgery"],
}


def write_synthetic_input(root: Path) -> None:
    """The made-up raw tables, as CSV files under `root`."""
    root.mkdir(parents=True, exist_ok=True)
    for name, lines in TABLES.items():
        (root / f"{name}.csv").write_text("\n".join(lines) + "\n")


def read_events(meds_dir: Path) -> pl.DataFrame:
    """Every event of a MEDS dataset."""
    return pl.concat([pl.read_parquet(fp) for fp in (meds_dir / "data").rglob("*.parquet")])


@pytest.fixture(scope="session")
def raw_dir(tmp_path_factory) -> Path:
    raw = tmp_path_factory.mktemp("raw")
    write_synthetic_input(raw)
    return raw
