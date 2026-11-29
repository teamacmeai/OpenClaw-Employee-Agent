"""Tests that the day_facts fixtures satisfy the day_facts JSON Schema and Pydantic DayFacts model."""

import json
from pathlib import Path
import pytest
from jsonschema import Draft202012Validator

from app.schemas.day_facts import DayFacts

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_PATH = REPO_ROOT / "fixtures" / "day_facts_samples.json"
SCHEMA_PATH = REPO_ROOT / "contracts" / "day_facts.schema.json"

SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
FIXTURES = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
SAMPLES = FIXTURES["samples"]
SAMPLE_IDS = [f"seed_{s['seed']}" for s in SAMPLES]


def test_day_facts_schema_is_valid() -> None:
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("sample", SAMPLES, ids=SAMPLE_IDS)
def test_day_facts_sample_matches_schema_and_model(sample: dict) -> None:
    expected = sample["expected_facts"]
    Draft202012Validator(SCHEMA).validate(expected)
    model = DayFacts.model_validate(expected)
    assert model.schema_version == "1.0"
    assert model.employee == expected["employee"]
    assert model.date == expected["date"]
    assert model.active_sec == expected["active_sec"]
    assert model.idle_sec == expected["idle_sec"]
