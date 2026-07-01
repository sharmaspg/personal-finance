"""Render every Streamlit page headlessly via AppTest and assert none throw.

Run:  py scripts/ui_test.py
Points the app at the smoke-test database (which has sample data) so pages that
require data actually exercise their charts/tables.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Reuse the smoke-test DB if present (has sample data); else fall back to default.
smoke_db = Path(tempfile.gettempdir()) / "financer_smoketest.db"
if smoke_db.exists():
    os.environ["FINANCER_DB"] = str(smoke_db)

from streamlit.testing.v1 import AppTest  # noqa: E402

PAGES = ["app.py", "pages/1_Monthly.py", "pages/2_Trends.py",
         "pages/3_Recurring.py", "pages/4_Rules.py", "pages/5_Transactions.py",
         "pages/6_Accounts.py"]

failures = 0
for rel in PAGES:
    path = ROOT / rel
    try:
        at = AppTest.from_file(str(path), default_timeout=30).run()
        if at.exception:
            failures += 1
            print(f"FAIL  {rel}")
            for exc in at.exception:
                print(f"      {exc.type}: {exc.value}")
        else:
            n_charts = len(at.get("plotly_chart")) if hasattr(at, "get") else 0
            print(f"ok    {rel}  (elements: {len(at.markdown)} markdown, {len(at.dataframe)} tables)")
    except Exception as exc:  # noqa: BLE001
        failures += 1
        print(f"ERROR {rel}: {type(exc).__name__}: {exc}")

print("\n" + ("ALL PAGES RENDERED" if failures == 0 else f"{failures} PAGE(S) FAILED"))
sys.exit(1 if failures else 0)
