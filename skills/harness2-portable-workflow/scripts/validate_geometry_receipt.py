"""Check a frozen evidence contract, not CAD geometry or physical fitness.

Only the Python standard library is required. Relative artifact and evidence
paths resolve inside --root. A passing receipt means its records are complete
and internally consistent; the underlying CAD/physical checks remain separate.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any


SHA256 = re.compile(r"[0-9a-f]{64}\Z")
NUMERIC_TOLERANCE = 1e-6
MEASUREMENT_FIELDS = ("source_id", "method", "span_mm", "interval_mm", "fit_clearance_mm")
RULER_FIELDS = ("reading_unit", "start", "end")


def is_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def names(values: Any, label: str, errors: list[str], *, nonempty: bool = True) -> set[str]:
    if not isinstance(values, list) or (nonempty and not values):
        errors.append(f"{label}: expected a {'nonempty ' if nonempty else ''}list")
        return set()
    if any(not isinstance(value, str) or not value.strip() for value in values):
        errors.append(f"{label}: expected nonempty string IDs")
        return set()
    if len(set(values)) != len(values):
        errors.append(f"{label}: duplicate IDs")
    return set(values)


def rows_by_id(values: Any, label: str, errors: list[str]) -> dict[str, dict]:
    if not isinstance(values, list):
        errors.append(f"{label}: expected a list")
        return {}
    rows: dict[str, dict] = {}
    for row in values:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
            errors.append(f"{label}: row needs a nonempty id")
            continue
        if row["id"] in rows:
            errors.append(f"{label}: duplicate id {row['id']}")
        rows[row["id"]] = row
    return rows


def pairs(values: Any, label: str, errors: list[str]) -> set[tuple[str, str]]:
    if not isinstance(values, list):
        errors.append(f"{label}: expected a list")
        return set()
    result: set[tuple[str, str]] = set()
    for value in values:
        if (not isinstance(value, list) or len(value) != 2
                or any(not isinstance(item, str) or not item.strip() for item in value)
                or value[0] == value[1]):
            errors.append(f"{label}: expected two distinct body IDs per pair")
            continue
        pair = tuple(sorted(value))
        if pair in result:
            errors.append(f"{label}: duplicate pair {pair}")
        result.add(pair)
    return result


def interference_allowances(values: Any, errors: list[str]) -> dict[tuple[str, str], dict]:
    """Read limits fixed before a run; pair membership alone grants no allowance."""
    label = "contract.allowed_interference_pairs"
    if not isinstance(values, list) or any(not isinstance(row, dict) for row in values):
        errors.append(f"{label}: expected objects with a, b, reason, and max_overlap_mm3")
        return {}
    valid_pairs = pairs([[row.get("a"), row.get("b")] for row in values], label, errors)
    result = {}
    for row in values:
        if not isinstance(row.get("a"), str) or not isinstance(row.get("b"), str):
            continue
        pair = tuple(sorted((row["a"], row["b"])))
        if pair not in valid_pairs:
            continue
        if not isinstance(row.get("reason"), str) or not row["reason"].strip():
            errors.append(f"{label} {pair}: a reason must be fixed in advance")
        limit = row.get("max_overlap_mm3")
        if not is_number(limit) or limit < 0:
            errors.append(f"{label} {pair}: max_overlap_mm3 must be finite and nonnegative")
        result[pair] = row
    return result


def check_contract(contract: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(contract, dict):
        return ["contract: expected an object"]
    if type(contract.get("schema_version")) is not int or contract["schema_version"] != 1:
        errors.append("contract.schema_version: expected 1")
    sources = contract.get("source_sha256")
    if (not isinstance(sources, dict) or not sources
            or any(not isinstance(key, str) or not key.strip()
                   or not isinstance(value, str) or not SHA256.fullmatch(value)
                   for key, value in sources.items())):
        errors.append("contract.source_sha256: expected nonempty ID-to-SHA256 mapping")
    required_ids = {
        key: names(contract.get(key), "contract." + key, errors)
        for key in ("required_artifacts", "required_measurements", "required_checks")
    }
    constraints = contract.get("measurement_constraints")
    if (not isinstance(constraints, dict)
            or set(constraints) != required_ids["required_measurements"]
            or any(not isinstance(row, dict) for row in constraints.values())):
        errors.append("contract.measurement_constraints: specify a record for every required measurement ID")
    elif isinstance(sources, dict):
        for name, row in constraints.items():
            check_measurement(row, sources, errors, label=f"contract.measurement_constraints {name}")
    required = pairs(contract.get("required_interference_pairs"), "contract.required_interference_pairs", errors)
    allowed = interference_allowances(contract.get("allowed_interference_pairs"), errors)
    if not set(allowed) <= required:
        errors.append("contract.allowed_interference_pairs: contains an unrequired pair")
    frames = contract.get("artifact_frames")
    if (not isinstance(frames, dict)
            or set(frames) != required_ids["required_artifacts"]
            or any(frame not in ("assembly", "print") for frame in frames.values())):
        errors.append("contract.artifact_frames: specify assembly or print for every artifact")
    tolerance = contract.get("max_unintended_overlap_mm3")
    if not is_number(tolerance) or tolerance < 0:
        errors.append("contract.max_unintended_overlap_mm3: expected a finite nonnegative number")
    return errors


def check_file(root: Path, path: Any, expected_hash: Any, label: str, errors: list[str]) -> None:
    if not isinstance(path, str) or not path or Path(path).is_absolute():
        errors.append(f"{label}: path must be relative to --root")
        return
    if not isinstance(expected_hash, str) or not SHA256.fullmatch(expected_hash):
        errors.append(f"{label}: invalid sha256")
        return
    try:
        target = (root / path).resolve(strict=True)
        target.relative_to(root.resolve(strict=True))
        actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    except (OSError, ValueError, RuntimeError) as error:
        # Python versions differ: resolve() can signal a loop as RuntimeError
        # or OSError(ELOOP). Both are malformed inputs, not a receipt verdict.
        if isinstance(error, RuntimeError) or getattr(error, "errno", None) == errno.ELOOP:
            raise ValueError(f"{label}: cannot resolve cyclic symlink") from error
        errors.append(f"{label}: path is missing, unreadable, or outside --root")
        return
    if actual_hash != expected_hash:
        errors.append(f"{label}: sha256 differs from the saved bytes")


def check_general(contract: Any, receipt: Any, root: Path) -> list[str]:
    """Check input identity, required coverage and saved evidence bytes."""
    errors = check_contract(contract)
    if errors:
        return errors
    if not isinstance(receipt, dict):
        return ["receipt: expected an object"]
    if type(receipt.get("schema_version")) is not int or receipt["schema_version"] != 1:
        errors.append("receipt.schema_version: expected 1")
    if receipt.get("source_sha256") != contract["source_sha256"]:
        errors.append("source_sha256: input IDs or hashes differ from the frozen contract")
    for key, required_key in (("artifacts", "required_artifacts"), ("checks", "required_checks")):
        rows = rows_by_id(receipt.get(key), key, errors)
        if set(rows) != set(contract[required_key]):
            errors.append(f"{key}: IDs differ from {required_key}")
        for name, row in rows.items():
            if key == "artifacts":
                check_file(root, row.get("path"), row.get("sha256"), f"artifact {name}", errors)
            else:
                if row.get("status") != "passed":
                    errors.append(f"check {name}: not passed")
                check_file(root, row.get("evidence_file"), row.get("evidence_sha256"),
                           f"check {name}", errors)
    return errors


def proper_rigid_transform(matrix: Any) -> bool:
    if (not isinstance(matrix, list) or len(matrix) != 4
            or any(not isinstance(row, list) or len(row) != 4 for row in matrix)
            or any(not is_number(value) for row in matrix for value in row)):
        return False
    if any(abs(a - b) > NUMERIC_TOLERANCE for a, b in zip(matrix[3], [0, 0, 0, 1])):
        return False
    rotation = [row[:3] for row in matrix[:3]]
    for i in range(3):
        for j in range(3):
            if abs(sum(rotation[i][k] * rotation[j][k] for k in range(3)) - (i == j)) > NUMERIC_TOLERANCE:
                return False
    a, b, c = rotation
    determinant = a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
    return abs(determinant - 1.0) <= NUMERIC_TOLERANCE


def check_measurement(row: dict, sources: dict, errors: list[str], *, label: str) -> None:
    if not isinstance(row.get("source_id"), str) or row["source_id"] not in sources:
        errors.append(f"{label}: unknown source_id")
    method, span, interval, clearance = (row.get(key) for key in (
        "method", "span_mm", "interval_mm", "fit_clearance_mm"))
    if method not in ("ruler", "specification", "assumption"):
        errors.append(f"{label}: unsupported method")
    if not is_number(span) or span <= 0:
        errors.append(f"{label}: span_mm must be positive and finite")
    if (not isinstance(interval, list) or len(interval) != 2
            or any(not is_number(value) for value in interval)
            or interval[0] <= 0 or interval[0] > interval[1]
            or not is_number(span) or not interval[0] <= span <= interval[1]):
        errors.append(f"{label}: interval_mm must contain span_mm")
    if not is_number(clearance) or clearance < 0:
        errors.append(f"{label}: fit_clearance_mm must be separately recorded and nonnegative")
    if method == "ruler":
        unit, start, end = (row.get(key) for key in ("reading_unit", "start", "end"))
        if unit not in ("mm", "cm") or not is_number(start) or not is_number(end):
            errors.append(f"{label}: ruler needs finite start/end and mm or cm reading_unit")
        elif is_number(span) and abs(abs(end - start) * (10 if unit == "cm" else 1) - span) > NUMERIC_TOLERANCE:
            errors.append(f"{label}: span_mm differs from the endpoint difference")


def check_geometry(contract: Any, receipt: Any) -> list[str]:
    """Check geometric evidence metadata; no CAD kernel is invoked."""
    errors = check_contract(contract)
    if errors:
        return errors
    if not isinstance(receipt, dict):
        return ["receipt: expected an object"]
    measurements = rows_by_id(receipt.get("measurements"), "measurements", errors)
    if set(measurements) != set(contract["required_measurements"]):
        errors.append("measurements: IDs differ from required_measurements")
    for name, row in measurements.items():
        label = f"measurement {name}"
        check_measurement(row, contract["source_sha256"], errors, label=label)
        expected = contract["measurement_constraints"].get(name)
        if expected is not None:
            fields = MEASUREMENT_FIELDS + (RULER_FIELDS if expected["method"] == "ruler" else ())
            for field in fields:
                if row.get(field) != expected[field]:
                    errors.append(f"{label}: {field} differs from the frozen measurement constraint")
    artifacts = rows_by_id(receipt.get("artifacts"), "artifacts", errors)
    for name, row in artifacts.items():
        if row.get("unit") != "mm" or row.get("frame") != contract["artifact_frames"].get(name):
            errors.append(f"artifact {name}: unit or coordinate frame differs from the contract")
        if row.get("frame") == "print" and not proper_rigid_transform(row.get("assembly_to_print")):
            errors.append(f"artifact {name}: assembly_to_print must be a proper rigid 4x4 transform")
    report = receipt.get("interference")
    if not isinstance(report, dict):
        return errors + ["interference: missing report"]
    if report.get("unchecked") != [] or report.get("budget_exceeded") is not False or report.get("truncated") is not False:
        errors.append("interference: unchecked, budget_exceeded, truncated, or missing completion flags")
    rows = report.get("pairs")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return errors + ["interference.pairs: expected result objects"]
    actual = pairs([[row.get("a"), row.get("b")] for row in rows], "interference.pairs", errors)
    required = {tuple(sorted(pair)) for pair in contract["required_interference_pairs"]}
    allowed = interference_allowances(contract["allowed_interference_pairs"], errors)
    if actual != required:
        errors.append("interference.pairs: checked IDs differ from the frozen pair set")
    for row in rows:
        if not isinstance(row.get("a"), str) or not isinstance(row.get("b"), str):
            continue
        pair, status, overlap = tuple(sorted((row["a"], row["b"]))), row.get("status"), row.get("overlap_mm3")
        if not is_number(overlap) or overlap < 0:
            errors.append(f"interference {pair}: overlap_mm3 must be finite and nonnegative")
        elif status == "clear":
            if overlap > contract["max_unintended_overlap_mm3"]:
                errors.append(f"interference {pair}: measured overlap exceeds the frozen tolerance")
        elif status == "intended":
            allowance = allowed.get(pair)
            if allowance is None:
                errors.append(f"interference {pair}: intended overlap lacks prior allowance")
            else:
                if row.get("reason") != allowance["reason"]:
                    errors.append(f"interference {pair}: reason differs from the frozen allowance")
                if overlap > allowance["max_overlap_mm3"]:
                    errors.append(f"interference {pair}: measured overlap exceeds the frozen intended limit")
        else:
            errors.append(f"interference {pair}: collision, failure or unknown status")
    return errors


def validate_receipt(contract: Any, receipt: Any, root: Path) -> list[str]:
    return list(dict.fromkeys(check_general(contract, receipt, root) + check_geometry(contract, receipt)))


def load_json(path: Path) -> Any:
    def unique_object(items: list[tuple[str, Any]]) -> dict:
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    def invalid_constant(value: str) -> None:
        raise ValueError(f"nonfinite JSON number: {value}")

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                      parse_constant=invalid_constant)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        errors = validate_receipt(load_json(args.contract), load_json(args.receipt), args.root)
    except (OSError, ValueError, TypeError) as error:
        print(json.dumps({"passed": False, "scope": "evidence_consistency_only", "errors": [str(error)]}))
        return 2
    print(json.dumps({"passed": not errors, "scope": "evidence_consistency_only", "errors": errors}))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
