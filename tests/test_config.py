"""Offline checks of the packaged MESSY spec.

``MessyConfig.load`` resolves the registered ``MEDS_extract.pipelines`` entry point to the packaged spec
and compiles every event block (``sources:`` interpolations stay unresolved, so no credentials are
needed). This proves the entry point is wired, the YAML ships as package data and the spec parses.
"""

from pathlib import Path

import yaml
from MEDS_extract.config import MessyConfig

SPEC = "HCB-WDD"
CONFIG_FP = Path(__file__).parents[1] / "src" / "HCB_WDD_MEDS" / "event_configs.yaml"
NOT_TABLES = {"etl", "sources", "_defaults"}


def test_registered_spec_loads():
    config = MessyConfig.load(SPEC)
    assert config.dataset_name == SPEC
    assert set(config.table_prefixes) == {"demographic", "ward_stays", "diagnostics", "labs", "vitals"}


def test_every_event_describes_its_codes():
    """Every event block describes its codes, from its own columns or from a dictionary."""
    raw = yaml.safe_load(CONFIG_FP.read_text())
    undescribed = [
        f"{table}/{name}"
        for table, blocks in raw.items()
        if table not in NOT_TABLES
        for name, block in blocks.items()
        if not name.startswith("_") and not any("description" in m for m in block["_metadata"].values())
    ]
    assert not undescribed, f"event blocks without a description: {undescribed}"
