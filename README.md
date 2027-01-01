# Open KPI Audit

A small, offline, open-source CLI for validating periodic plan/actual/forecast reports for teams with multiple branches. It uses the Python standard library, works with CSV and TSV exports, and never uploads your data.

## Quick start

Requires Python 3.10 or newer.

```sh
python3 kpi_audit.py examples/sample.csv -o audit.md
python3 kpi_audit.py examples/sample.csv --format json -o audit.json
python3 -m unittest discover -s tests
```

Export a spreadsheet as UTF-8 CSV (comma, semicolon or tab separator), using the exact headers below:

| period | branch | metric | plan | actual | forecast |
|---|---|---|---:|---:|---:|
| 2027-W01 | North | Orders | 100 | 92 | 105 |
| 2027-W01 | South | Orders | 200 | 160 | 195 |

Use a total-period forecast, not a remaining-period forecast. Use one consistent unit for each metric. Amounts must be nonnegative and finite. Blank numbers remain missing; they are never silently converted to zero. Decimal commas are supported in semicolon-delimited or correctly quoted CSV files.

## What it detects

- Missing identifiers or numeric values
- Invalid amounts, zero plans and extra fields
- Duplicate period/branch/metric records (all duplicate rows are excluded)
- Forecast below actual
- Actual attainment below an adjustable threshold (default 90%)

Reports include both branch-level results and weighted totals per period and metric: `sum(actual) / sum(plan) * 100`. Unlike an average of individual percentages, this respects different plan sizes. Different metrics are never added together. A missing value in a group makes that field's total unavailable, rather than reporting a misleading partial total.

Use `--strict` for an exit status of 2 when any issues are found; normal execution returns 0, an input or I/O error returns 1. The JSON report represents numeric amounts as precise decimal strings. The report includes record positions (not physical line numbers for multiline CSV cells).

## Русский

Open KPI Audit — локальный инструмент контроля отчётности по плану, факту и прогнозу. Он выявляет пропуски, несовпадения и дубли, рассчитывает взвешенный процент выполнения плана по филиалам, периодам и показателям и формирует Markdown- или JSON-отчёт. Экспортируйте исходные данные в CSV с указанными выше заголовками. Пример содержит только синтетические данные.

## Development

This is the initial version (0.1.0). Contributions, reproducible bug reports and feature requests are welcome. Use synthetic examples in public issues; do not upload business or personal data.

Next steps for future contributors: optional XLSX import, configurable column mapping, reconciliation against independent forecast sources, and HTML reports.

## License

MIT, see LICENSE.
