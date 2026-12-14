"""Synthetic evidence-contract probes; these do not establish physical CAD fit.

The checker never receives expected verdicts. The comparison uses the same
frozen inputs for each profile and is a deterministic regression experiment,
not a native Harness² run or an independent model-quality evaluation.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "skills/harness2-portable-workflow/scripts/validate_geometry_receipt.py"
)
SPEC = importlib.util.spec_from_file_location("geometry_receipt", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def example(tmp_path: Path) -> tuple[dict, dict, Path]:
    """All identifiers and bytes are invented; the files are not CAD exports."""
    artifact = b"synthetic artifact bytes; not a CAD file\n"
    evidence = b'{"synthetic": true, "observed_clearance_mm": 1.0}\n'
    (tmp_path / "part.stl").write_bytes(artifact)
    (tmp_path / "checks.json").write_bytes(evidence)
    measurement = {
        "method": "ruler", "source_id": "photo-a", "reading_unit": "cm",
        "start": 2.0, "end": 7.0, "span_mm": 50.0,
        "interval_mm": [49.0, 51.0], "fit_clearance_mm": 1.0,
    }
    contract = {
        "schema_version": 1,
        "source_sha256": {"photo-a": "a" * 64, "settings": "b" * 64},
        "required_artifacts": ["carrier"],
        "artifact_frames": {"carrier": "print"},
        "required_measurements": ["body-length"],
        "measurement_constraints": {"body-length": copy.deepcopy(measurement)},
        "required_checks": ["fit", "connector-sweep", "print-pose"],
        "required_interference_pairs": [["carrier", "device"]],
        "allowed_interference_pairs": [],
        "max_unintended_overlap_mm3": 0.001,
    }
    receipt = {
        "schema_version": 1,
        "source_sha256": dict(contract["source_sha256"]),
        "artifacts": [{
            "id": "carrier", "path": "part.stl", "sha256": digest(artifact),
            "unit": "mm", "frame": "print",
            "assembly_to_print": [
                [1, 0, 0, 0], [0, 0, -1, 20], [0, 1, 0, 0], [0, 0, 0, 1]
            ],
        }],
        "measurements": [{"id": "body-length", **copy.deepcopy(measurement)}],
        "checks": [{
            "id": name, "status": "passed", "evidence_file": "checks.json",
            "evidence_sha256": digest(evidence),
        } for name in contract["required_checks"]],
        "interference": {
            "pairs": [{"a": "device", "b": "carrier", "status": "clear", "overlap_mm3": 0.0}],
            "unchecked": [], "budget_exceeded": False, "truncated": False,
        },
    }
    return contract, receipt, tmp_path


def findings(example: tuple[dict, dict, Path]) -> list[str]:
    return CHECKER.validate_receipt(*example)


def test_complete_receipt_is_accepted(example: tuple[dict, dict, Path]) -> None:
    assert findings(example) == []


@pytest.mark.parametrize("method", ["specification", "assumption"])
def test_nonruler_measurements_can_be_fixed_in_advance(
    example: tuple[dict, dict, Path], method: str,
) -> None:
    contract, receipt, root = example
    measurement = {
        "source_id": "settings", "method": method, "span_mm": 50.0,
        "interval_mm": [49.0, 51.0], "fit_clearance_mm": 1.0,
    }
    contract["measurement_constraints"]["body-length"] = copy.deepcopy(measurement)
    receipt["measurements"] = [{"id": "body-length", **measurement}]
    assert CHECKER.validate_receipt(contract, receipt, root) == []
    receipt["measurements"][0]["source_id"] = "photo-a"
    assert CHECKER.validate_receipt(contract, receipt, root)


@pytest.mark.parametrize("reverse", [False, True])
def test_ruler_span_uses_both_endpoints(example: tuple[dict, dict, Path], reverse: bool) -> None:
    row = example[1]["measurements"][0]
    row.update(reading_unit="mm", start=70 if reverse else 20, end=20 if reverse else 70)
    example[0]["measurement_constraints"]["body-length"] = {
        key: copy.deepcopy(value) for key, value in row.items() if key != "id"
    }
    assert findings(example) == []
    row["span_mm"] = 70
    assert any("span_mm" in value for value in findings(example))


@pytest.mark.parametrize("mutation", [
    "changed_source", "missing_source", "same_count_other_source",
    "missing_check", "duplicate_check", "failed_check", "pending_check",
    "wrong_artifact_hash", "wrong_evidence_hash", "missing_artifact",
    "duplicate_artifact", "unknown_source", "missing_measurement",
    "bad_units", "wrong_span", "bad_interval", "negative_clearance",
    "missing_frame", "reflected_print", "scaled_print", "nonfinite_print",
    "missing_pair", "duplicate_pair", "unchecked", "budget", "truncated",
    "collision", "undeclared_intent", "nonfinite_measurement", "boolean_number",
    "positive_overlap_reported_clear", "changed_frame", "huge_number",
    "rebound_measurement_source", "rebound_measurement_method", "coherent_changed_span",
    "shifted_readings", "widened_interval", "changed_clearance",
])
def test_invalid_evidence_is_rejected(example: tuple[dict, dict, Path], mutation: str) -> None:
    contract, receipt, root = example
    apply_mutation(receipt, mutation)
    assert CHECKER.validate_receipt(contract, receipt, root), mutation


def apply_mutation(receipt: dict, mutation: str) -> None:
    """Mutations are test inputs, kept outside the production checker."""
    if mutation == "changed_source":
        receipt["source_sha256"]["photo-a"] = "c" * 64
    elif mutation == "missing_source":
        del receipt["source_sha256"]["photo-a"]
    elif mutation == "same_count_other_source":
        receipt["source_sha256"]["photo-b"] = receipt["source_sha256"].pop("photo-a")
    elif mutation == "missing_check":
        receipt["checks"].pop()
    elif mutation == "duplicate_check":
        receipt["checks"][2] = dict(receipt["checks"][1])
    elif mutation in {"failed_check", "pending_check"}:
        receipt["checks"][0]["status"] = mutation.removesuffix("_check")
    elif mutation == "wrong_artifact_hash":
        receipt["artifacts"][0]["sha256"] = "d" * 64
    elif mutation == "wrong_evidence_hash":
        receipt["checks"][0]["evidence_sha256"] = "d" * 64
    elif mutation == "missing_artifact":
        receipt["artifacts"] = []
    elif mutation == "duplicate_artifact":
        receipt["artifacts"].append(dict(receipt["artifacts"][0]))
    elif mutation == "unknown_source":
        receipt["measurements"][0]["source_id"] = "photo-b"
    elif mutation == "missing_measurement":
        receipt["measurements"] = []
    elif mutation == "bad_units":
        receipt["measurements"][0]["reading_unit"] = "inches"
    elif mutation == "wrong_span":
        receipt["measurements"][0]["span_mm"] = 5.0
    elif mutation == "bad_interval":
        receipt["measurements"][0]["interval_mm"] = [50.5, 52.0]
    elif mutation == "negative_clearance":
        receipt["measurements"][0]["fit_clearance_mm"] = -1.0
    elif mutation == "missing_frame":
        receipt["artifacts"][0].pop("assembly_to_print")
    elif mutation == "reflected_print":
        receipt["artifacts"][0]["assembly_to_print"][0][0] = -1
    elif mutation == "scaled_print":
        receipt["artifacts"][0]["assembly_to_print"][0][0] = 2
    elif mutation == "nonfinite_print":
        receipt["artifacts"][0]["assembly_to_print"][0][3] = float("inf")
    elif mutation == "missing_pair":
        receipt["interference"]["pairs"] = []
    elif mutation == "duplicate_pair":
        receipt["interference"]["pairs"].append(dict(receipt["interference"]["pairs"][0]))
    elif mutation == "unchecked":
        receipt["interference"]["unchecked"] = [["carrier", "device"]]
    elif mutation in {"budget", "truncated"}:
        receipt["interference"]["budget_exceeded" if mutation == "budget" else "truncated"] = True
    elif mutation == "collision":
        receipt["interference"]["pairs"][0]["status"] = "collision"
    elif mutation == "undeclared_intent":
        receipt["interference"]["pairs"][0].update(status="intended", reason="assumed press fit")
    elif mutation == "nonfinite_measurement":
        receipt["measurements"][0]["span_mm"] = float("nan")
    elif mutation == "boolean_number":
        receipt["measurements"][0]["fit_clearance_mm"] = True
    elif mutation == "positive_overlap_reported_clear":
        receipt["interference"]["pairs"][0]["overlap_mm3"] = 1.0
    elif mutation == "changed_frame":
        receipt["artifacts"][0]["frame"] = "assembly"
    elif mutation == "huge_number":
        receipt["measurements"][0]["fit_clearance_mm"] = 10 ** 400
    elif mutation == "rebound_measurement_source":
        receipt["measurements"][0]["source_id"] = "settings"
    elif mutation == "rebound_measurement_method":
        receipt["measurements"][0]["method"] = "assumption"
    elif mutation == "coherent_changed_span":
        receipt["measurements"][0].update(end=72.0, span_mm=700.0, interval_mm=[699.0, 701.0])
    elif mutation == "shifted_readings":
        receipt["measurements"][0].update(start=12.0, end=17.0)
    elif mutation == "widened_interval":
        receipt["measurements"][0]["interval_mm"] = [1.0, 1000.0]
    elif mutation == "changed_clearance":
        receipt["measurements"][0]["fit_clearance_mm"] = 10.0
    else:
        raise AssertionError(mutation)


def test_intended_contact_must_be_in_frozen_contract(example: tuple[dict, dict, Path]) -> None:
    contract, receipt, root = example
    apply_mutation(receipt, "undeclared_intent")
    assert CHECKER.validate_receipt(contract, receipt, root)
    contract["allowed_interference_pairs"] = [{
        "a": "carrier", "b": "device", "reason": "assumed press fit", "max_overlap_mm3": 0.1,
    }]
    assert CHECKER.validate_receipt(contract, receipt, root) == []


@pytest.mark.parametrize("changes", [
    {"reason": "added after observing the collision"},
    {"overlap_mm3": 1e8},
    {"overlap_mm3": 0.10001},
])
def test_intended_contact_cannot_change_reason_or_exceed_limit(
    example: tuple[dict, dict, Path], changes: dict,
) -> None:
    contract, receipt, root = example
    contract["allowed_interference_pairs"] = [{
        "a": "carrier", "b": "device", "reason": "synthetic support contact", "max_overlap_mm3": 0.1,
    }]
    row = receipt["interference"]["pairs"][0]
    row.update(status="intended", reason="synthetic support contact", overlap_mm3=0.1)
    assert CHECKER.validate_receipt(contract, receipt, root) == []
    row.update(changes)
    assert CHECKER.validate_receipt(contract, receipt, root)


@pytest.mark.parametrize("constraint_change", [
    {"source_id": "missing-source"}, {"method": "ruler", "span_mm": 700.0},
    {"start": None}, {"interval_mm": [51.0, 49.0]}, {"fit_clearance_mm": True},
])
def test_invalid_measurement_constraints_are_rejected(
    example: tuple[dict, dict, Path], constraint_change: dict,
) -> None:
    contract, receipt, root = example
    contract["measurement_constraints"]["body-length"].update(constraint_change)
    assert CHECKER.validate_receipt(contract, receipt, root)


def test_measurement_constraint_ids_are_exact(example: tuple[dict, dict, Path]) -> None:
    contract, receipt, root = example
    contract["measurement_constraints"]["other-length"] = contract["measurement_constraints"].pop("body-length")
    assert CHECKER.validate_receipt(contract, receipt, root)


@pytest.mark.parametrize("allowance", [
    ["carrier", "device"],
    {"a": "carrier", "b": "device", "max_overlap_mm3": 0.1},
    {"a": "carrier", "b": "device", "reason": "support"},
    {"a": "carrier", "b": "device", "reason": "support", "max_overlap_mm3": -1.0},
    {"a": "carrier", "b": "device", "reason": "support", "max_overlap_mm3": float("inf")},
])
def test_incomplete_allowances_are_not_accepted(
    example: tuple[dict, dict, Path], allowance: dict | list,
) -> None:
    contract, receipt, root = example
    contract["allowed_interference_pairs"] = [allowance]
    assert CHECKER.validate_receipt(contract, receipt, root)


def test_changed_bytes_and_escape_path_are_rejected(example: tuple[dict, dict, Path]) -> None:
    contract, receipt, root = example
    (root / "part.stl").write_bytes(b"a later export\n")
    assert any("sha256" in value for value in CHECKER.validate_receipt(contract, receipt, root))
    receipt["artifacts"][0]["path"] = "../outside.stl"
    assert any("path" in value for value in CHECKER.validate_receipt(contract, receipt, root))


@pytest.mark.parametrize("bad_contract", [None, {}, {"schema_version": True}, {
    "schema_version": 1, "required_artifacts": [{}], "artifact_frames": {},
}])
def test_invalid_contract_has_no_implicit_defaults(example: tuple[dict, dict, Path], bad_contract: dict | None) -> None:
    _, receipt, root = example
    assert CHECKER.validate_receipt(bad_contract, receipt, root)


def test_frozen_control_probes(example: tuple[dict, dict, Path]) -> None:
    """Presence, general checks, geometric records and composition on fixed cases."""
    contract, receipt, root = example
    mutations = [None, "changed_source", "missing_check", "wrong_artifact_hash",
                 "bad_units", "wrong_span", "reflected_print", "unchecked", "undeclared_intent"]
    cases = []
    for mutation in mutations:
        candidate = copy.deepcopy(receipt)
        if mutation:
            apply_mutation(candidate, mutation)
        cases.append(candidate)
    frozen = digest(json.dumps(cases, sort_keys=True).encode())
    frozen_contract = digest(json.dumps(contract, sort_keys=True).encode())
    profiles = {
        "presence_control": lambda row: not all((root / item["path"]).is_file() for item in row["artifacts"]),
        "general": lambda row: bool(CHECKER.check_general(contract, row, root)),
        "geometry": lambda row: bool(CHECKER.check_geometry(contract, row)),
        "composed": lambda row: bool(CHECKER.validate_receipt(contract, row, root)),
    }
    outputs = {name: [not bool(check(row)) for row in cases] for name, check in profiles.items()}
    assert digest(json.dumps(cases, sort_keys=True).encode()) == frozen
    assert digest(json.dumps(contract, sort_keys=True).encode()) == frozen_contract
    expected = [True] + [False] * (len(cases) - 1)
    assert outputs["composed"] == expected
    assert outputs["presence_control"] == [True] * len(cases)
    summary = {
        "scope": "synthetic_evidence_contract_only",
        "native_run": "not_executed",
        "independent_proposals": False,
        "input_sha256": frozen,
        "contract_sha256": frozen_contract,
        "case_count": len(cases),
        "profiles": {name: {
            "false_accepts": sum(actual and not correct for actual, correct in zip(values, expected)),
            "false_rejects": sum(not actual and correct for actual, correct in zip(values, expected)),
        } for name, values in outputs.items()},
    }
    print(json.dumps(summary, sort_keys=True))


def test_cli_has_machine_readable_verdicts(example: tuple[dict, dict, Path]) -> None:
    contract, receipt, root = example
    (root / "contract.json").write_text(json.dumps(contract), encoding="utf-8")
    (root / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    command = [sys.executable, str(SCRIPT), str(root / "contract.json"),
               str(root / "receipt.json"), "--root", str(root)]
    passed = subprocess.run(command, capture_output=True, text=True, check=False)
    assert passed.returncode == 0
    assert json.loads(passed.stdout)["scope"] == "evidence_consistency_only"
    receipt["interference"]["budget_exceeded"] = True
    (root / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    failed = subprocess.run(command, capture_output=True, text=True, check=False)
    assert failed.returncode == 1
    assert json.loads(failed.stdout)["passed"] is False
    (root / "receipt.json").write_text("not json", encoding="utf-8")
    invalid = subprocess.run(command, capture_output=True, text=True, check=False)
    assert invalid.returncode == 2
    assert json.loads(invalid.stdout)["passed"] is False
    (root / "receipt.json").write_text('{"schema_version":1,"schema_version":2}', encoding="utf-8")
    duplicate = subprocess.run(command, capture_output=True, text=True, check=False)
    assert duplicate.returncode == 2
    assert "duplicate JSON key" in json.loads(duplicate.stdout)["errors"][0]


def test_cyclic_symlink_returns_json_input_error(example: tuple[dict, dict, Path]) -> None:
    contract, receipt, root = example
    (root / "cycle.stl").symlink_to("cycle.stl")
    receipt["artifacts"][0]["path"] = "cycle.stl"
    (root / "contract.json").write_text(json.dumps(contract), encoding="utf-8")
    (root / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
    result = subprocess.run([
        sys.executable, str(SCRIPT), str(root / "contract.json"),
        str(root / "receipt.json"), "--root", str(root),
    ], capture_output=True, text=True, check=False)
    assert result.returncode == 2
    output = json.loads(result.stdout)
    assert output["passed"] is False
    assert output["scope"] == "evidence_consistency_only"
    assert "cyclic" in output["errors"][0]
    assert "Traceback" not in result.stderr
