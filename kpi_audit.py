"""Validate and summarize plan/actual/forecast CSV files without sending data anywhere."""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

COLUMNS = ("period", "branch", "metric", "plan", "actual", "forecast")
NUMBERS = ("plan", "actual", "forecast")
Key = tuple[str, str, str]


def number(raw: str | None) -> Decimal | None:
    if raw is None or not raw.strip():
        return None
    normalized = raw.strip().replace(",", ".")
    value = Decimal(normalized)
    if not value.is_finite() or value < 0:
        raise InvalidOperation("Expected a finite, nonnegative amount")
    return value


def audit(path: Path, threshold: Decimal = Decimal("90")) -> dict[str, Any]:
    if not threshold.is_finite() or not 0 <= threshold <= 100:
        raise ValueError("Threshold must be between 0 and 100")
    rows: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    keys: Counter[Key] = Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        sample = stream.read(8192)
        stream.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(stream, dialect=dialect)
        if reader.fieldnames is None or any(c not in reader.fieldnames for c in COLUMNS):
            raise ValueError("Required CSV headers: " + ", ".join(COLUMNS))
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("Duplicate CSV headers")
        for line, raw in enumerate(reader, 2):
            key = tuple((raw.get(c) or "").strip() for c in COLUMNS[:3])
            if not any(raw.values()):
                continue
            row = {"line": line, "period": key[0], "branch": key[1], "metric": key[2]}
            def issue(code: str, message: str) -> None:
                issues.append({"line": line, "key": list(key), "code": code, "message": message})
            valid = all(key) and None not in raw
            if not all(key):
                issue("missing_key", "Period, branch and metric are required")
            if None in raw:
                issue("extra_cells", "Row contains more cells than the header")
            for field in NUMBERS:
                try:
                    row[field] = number(raw.get(field))
                except (InvalidOperation, AttributeError):
                    row[field] = None
                    valid = False
                    issue("invalid_amount", f"{field}: expected a finite nonnegative number")
                else:
                    if row[field] is None:
                        issue("missing_amount", f"{field}: missing")
            if row["plan"] == 0:
                issue("zero_plan", "Plan is zero; attainment percentage is undefined")
            if row["actual"] is not None and row["forecast"] is not None and row["forecast"] < row["actual"]:
                issue("forecast_below_actual", "Forecast is below actual")
            if row["plan"] and row["actual"] is not None and row["actual"] * 100 < row["plan"] * threshold:
                issue("below_threshold", f"Actual attainment is below {threshold}%")
            if all(key):
                keys[key] += 1
            row["valid"] = valid
            row["key"] = key
            rows.append(row)
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    branch_groups: dict[Key, list[dict[str, Any]]] = defaultdict(list)
    excluded = 0
    for row in rows:
        key = row["key"]
        if keys[key] > 1:
            issues.append({"line": row["line"], "key": list(key), "code": "duplicate_key",
                           "message": "Repeated period/branch/metric; all duplicate rows excluded"})
        if not row["valid"] or keys[key] > 1:
            excluded += 1
            continue
        groups[(key[0], key[2])].append(row)
        branch_groups[key].append(row)

    def summarize(grouped):
        results = []
        for key, items in sorted(grouped.items()):
            totals = {}
            for field in NUMBERS:
                values = [row[field] for row in items]
                # Partial totals would make performance ratios misleading.
                totals[field] = sum(values, Decimal(0)) if all(value is not None for value in values) else None
            def ratio(numerator):
                return None if not totals["plan"] or totals[numerator] is None else (
                    totals[numerator] * 100 / totals["plan"]).quantize(Decimal("0.01"))
            results.append({"key": list(key), "rows": len(items), **totals,
                            "actual_pct": ratio("actual"), "forecast_pct": ratio("forecast")})
        return results

    return {"threshold": threshold, "input_rows": len(rows), "excluded_rows": excluded,
            "metric_summary": summarize(groups), "branch_summary": summarize(branch_groups),
            "issues": sorted(issues, key=lambda i: (i["line"], i["code"]))}


def fmt(value):
    return "—" if value is None else format(value, "f") if isinstance(value, Decimal) else str(value)


def cell(value):
    return fmt(value).replace("|", "\\|").replace("\n", " ").replace("\r", " ")


def markdown(result):
    lines = ["# KPI audit", "", f"Input rows: {result['input_rows']} · Excluded rows: {result['excluded_rows']} · "
             f"Issues: {len(result['issues'])} · Actual threshold: {result['threshold']}%", "",
             "Incomplete sums and percentages are displayed as —. Different metrics are never added together."]
    for title, name, keys in [("Metric totals by period", "metric_summary", ["Period", "Metric"]),
                              ("Branch breakdown", "branch_summary", ["Period", "Branch", "Metric"])]:
        lines.extend(["", "## " + title, "", "| " + " | ".join(keys + ["Plan", "Actual", "Forecast", "Actual %", "Forecast %"]) + " |",
                      "| " + " | ".join(["---"] * (len(keys) + 5)) + " |"])
        for row in result[name]:
            vals = row["key"] + [row[f] for f in [*NUMBERS, "actual_pct", "forecast_pct"]]
            lines.append("| " + " | ".join(cell(x) for x in vals) + " |")
    lines.extend(["", "## Issues", "", "| CSV record | Key | Code | Message |", "| --- | --- | --- | --- |"])
    for issue in result["issues"]:
        lines.append("| " + " | ".join(cell(x) for x in [issue["line"], " / ".join(issue["key"]), issue["code"], issue["message"]]) + " |")
    if not result["issues"]:
        lines.append("| — | — | — | No issues detected |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 CSV/TSV file")
    parser.add_argument("-o", "--output", type=Path, help="Output file; default: stdout")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--threshold", type=Decimal, default=Decimal("90"), help="Flag actual attainment below this percentage (0–100)")
    parser.add_argument("--strict", action="store_true", help="Exit 2 if audit issues exist")
    opts = parser.parse_args()
    try:
        if opts.output is not None and opts.input.resolve() == opts.output.resolve():
            raise ValueError("Output must not overwrite input")
        result = audit(opts.input, opts.threshold)
        content = markdown(result) if opts.format == "markdown" else json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n"
        if opts.output:
            opts.output.write_text(content, encoding="utf-8")
        else:
            print(content, end="")
    except (ValueError, InvalidOperation, OSError, UnicodeError, csv.Error) as err:
        parser.exit(1, f"Error: {err}\n")
    return 2 if opts.strict and result["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
