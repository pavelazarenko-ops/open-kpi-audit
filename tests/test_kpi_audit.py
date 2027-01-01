from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from kpi_audit import audit, markdown

HEADER = "period,branch,metric,plan,actual,forecast\n"


class AuditTests(unittest.TestCase):
    def check(self, csv):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "input.csv"
            path.write_text(csv, encoding="utf-8")
            return audit(path)

    def test_weighted_and_separate_metrics(self):
        r = self.check(HEADER + "W1,A,Orders,100,90,100\nW1,B,Orders,300,150,210\nW1,A,Revenue,50,50,50\n")
        self.assertEqual(r["metric_summary"][0]["actual_pct"], Decimal("60.00"))
        self.assertEqual(r["metric_summary"][1]["metric"] if "metric" in r["metric_summary"][1] else r["metric_summary"][1]["key"][1], "Revenue")

    def test_audit_missing_forecast(self):
        r = self.check(HEADER + "W1,A,Orders,100,80,\nW1,B,Orders,100,90,100\n")
        self.assertIsNone(r["metric_summary"][0]["forecast"])
        self.assertEqual(r["metric_summary"][0]["actual_pct"], Decimal("85.00"))
        self.assertIn("missing_amount", {i["code"] for i in r["issues"]})

    def test_duplicates_exclude_both(self):
        r = self.check(HEADER + "W1,A,Orders,100,10,110\nW1,A,Orders,100,10,110\nW1,B,Orders,50,40,46\n")
        self.assertEqual(r["excluded_rows"], 2)
        self.assertEqual(r["metric_summary"][0]["plan"], 50)

    def test_zero_and_invalid(self):
        r = self.check(HEADER + "W1,A,Orders,0,5,4\nW1,B,Orders,Infinity,1,2\n")
        self.assertEqual(r["excluded_rows"], 1)
        self.assertIsNone(r["metric_summary"][0]["actual_pct"])
        self.assertTrue({"zero_plan", "invalid_amount", "forecast_below_actual"} <= {i["code"] for i in r["issues"]})

    def test_semicolon_decimal_comma(self):
        r = self.check("period;branch;metric;plan;actual;forecast\nW1;A;Revenue;100,50;50,25;90,1\n")
        self.assertEqual(r["metric_summary"][0]["actual_pct"], Decimal("50.00"))
        self.assertIn("50.00", markdown(r))

    def test_missing_required_headers(self):
        with self.assertRaises(ValueError):
            self.check("branch,plan\nA,10\n")

    def test_missing_and_duplicate(self):
        r = self.check(HEADER + "W1,,Orders,10,5,5\nW1,A,Orders,10,-1,3\nW2,A,Orders,100,90,100\n")
        self.assertEqual(r["excluded_rows"], 2)
        self.assertEqual(r["metric_summary"][0]["key"], ["W2", "Orders"])


if __name__ == "__main__":
    unittest.main()
