"""Every requirement in docs/REQUIREMENTS.md is in the traceability matrix, and every test it names exists."""
import ast
import csv
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_traceability_matrix_is_complete():
    with (ROOT / "docs" / "traceability.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    traced = {r["requirement"] for r in rows}
    stated = set(re.findall(r"^\| (REQ-[A-Z]+-\d+) \|", (ROOT / "docs" / "REQUIREMENTS.md").read_text(), re.M))
    assert stated and stated == traced
    vv = (ROOT / "docs" / "VV_PLAN.md").read_text()
    for row in rows:
        for ref in row["tests"].split(";"):
            if "::" in ref:
                file, name = ref.split("::")
                tree = ast.parse((ROOT / "tests" / file).read_text())
                assert name in {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}, ref
            else:
                assert f"**{ref}**" in vv, f"{ref} is not described in VV_PLAN.md"
