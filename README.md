# 💰 personal-financer

A **local-first** finance tracker. Drop in your bank & credit-card statements
(CSV, Excel or PDF) at the end of each month and get a dashboard of where your
money goes: top expenses, category breakdowns, multi-month trends, and automatic
detection of recurring charges / subscriptions.

Your data never leaves your machine — everything is parsed locally and stored in
a single SQLite file (`data/finance.db`).

---

## Features

- **Multi-format import** — CSV / Excel with smart column + header auto-detection
  (handles statements with preamble/footer rows), plus PDF parsing via table
  extraction.
- **Auto-detected bank & account type** — on upload, the app identifies the
  **bank** (by IFSC prefix or name), the **account type** (Savings vs Credit
  Card), and the **account/card last-4** from the statement metadata. You confirm
  or correct before importing. Signatures live in `config/banks.yaml`.
- **Multiple accounts & banks** — combine many savings accounts and credit cards;
  duplicate rows are skipped automatically on re-import.
- **Editable categorization** — keyword/regex rules in `config/categories.yaml`,
  tunable from the dashboard's **Rules** page.
- **Dashboard pages**
  - **Home** — upload statements (with auto-detected bank/type) + at-a-glance overview.
  - **Monthly** — one month in detail: by category, top merchants, biggest expenses.
  - **Trends** — expenses vs income and category mix across months.
  - **Recurring** — subscriptions, EMIs and regular bills, with estimated monthly cost.
  - **Accounts** — savings vs credit-card spend, expenses by bank, and expenses by
    individual credit card, each with category breakdowns.
  - **Transactions** — search/filter (by bank, type, category…), fix categories
    inline, export, manage data.

---

## Quick start

```powershell
# 1. Create the environment and install dependencies
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. (optional) generate sample statements to explore the dashboard
.\.venv\Scripts\python.exe scripts\make_sample_data.py

# 3. Run the app
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then open <http://localhost:8501>. To try it instantly, drag the two files from
`sample_data/` onto the upload box.

> On macOS/Linux use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`.

---

## Monthly workflow

1. Export statements from each bank/card (CSV is the most reliable format).
2. Open the app → **Home** → upload the files.
3. For each file, give it an **account name** and confirm the detected columns.
   - For a single "Amount" column, set whether **positive means money in or out**
     (bank exports are usually *money in*; some credit-card exports are *money out*).
4. Click **Import**. Re-importing the same file is safe — duplicates are skipped.
5. Explore **Monthly**, **Trends** and **Recurring**.
6. Anything showing as *Uncategorized*? Add a keyword on the **Rules** page.

---

## Importing your bank's format

Most CSVs are auto-detected. If a bank uses unusual headers:

- Map the columns manually on the upload page, **or**
- Add a reusable preset in [`config/sources.yaml`](config/sources.yaml) and pick
  it from the "Column preset" dropdown.

**PDF note:** PDF statements have no standard layout, so extraction is
best-effort (it looks for `date … description … amount` lines). Always review the
preview before importing. Prefer CSV where your bank offers it.

---

## Categorization rules

Rules live in [`config/categories.yaml`](config/categories.yaml) as
`Category: [keywords]`. The first matching category (top to bottom) wins. Use a
plain substring, or prefix with `re:` for a regex:

```yaml
Food & Dining:
  - swiggy
  - "re:uber\\s?eats"
```

Edit them from the **Rules** page (with a live tester and a list of your
uncategorized merchants), then click **Save & re-categorize**.

---

## Project layout

```
app.py                  # Streamlit home (upload + detection + overview)
pages/                  # Monthly, Trends, Recurring, Rules, Transactions, Accounts
financer/
  db.py                 # SQLite storage (bank / account_type / account_ref columns)
  detect.py             # bank + account-type + card-number detection
  categorize.py         # keyword/regex categorizer
  normalize.py          # merchant cleanup + dedupe hashing
  analytics.py          # summaries, breakdowns, trends, by-bank/by-card slices
  recurring.py          # subscription / recurring detection
  parsing/              # csv_parser, pdf_parser, import pipeline
  ui.py                 # shared Streamlit helpers
config/
  categories.yaml       # your categorization rules
  banks.yaml            # bank IFSC/name signatures + account-type keywords
  sources.yaml          # optional CSV column presets
scripts/
  make_sample_data.py   # generate demo statements
  smoke_test.py         # end-to-end pipeline test
  ui_test.py            # headless render test for every page
  test_detection.py     # bank / type / card detection test
  test_real_files.py    # parse a real statement in CSV/XLS/PDF and cross-check
data/finance.db         # your transactions (git-ignored)
```

---

## Tests

```powershell
.\.venv\Scripts\python.exe scripts\smoke_test.py   # parse → import → analytics (uses a temp DB)
.\.venv\Scripts\python.exe scripts\ui_test.py      # render every page headlessly
```

---

## Data & privacy

- All data stays local in `data/finance.db`.
- `.gitignore` excludes `data/`, statements, and any `*.csv`/`*.pdf`/`*.xlsx`
  so you never accidentally commit financial documents.
- The amount convention is *negative = money out (expense)*, *positive = money in*.

## Deploying (Docker / cloud)

The app ships as a single container that bundles the code plus a seed of your
database and rules. Build and run:

```bash
docker build -t personal-financer:latest .
docker run -d -p 8501:8501 -v financer_data:/app/data personal-financer:latest
# or: docker compose up -d --build
```

Mount a persistent disk at **`/app/data`** so imports and rule edits survive
redeploys, and protect access with your platform's auth or the built-in
`APP_PASSWORD` gate. Full instructions — persistent disks per platform, access
control, backups, and moving to Postgres — are in [`DEPLOY.md`](DEPLOY.md).
