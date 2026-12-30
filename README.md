# Darwin Insurance Fraud Detection, version 3

A local proof of concept that ranks insurance claims for human review, using four agents. It is written entirely in Python: Streamlit, FastAPI, NetworkX, scikit-learn, Plotly and SQLite. Neo4j holds the claims graph when it is running; without it, a built-in graph does the same job.

## Setup
Use Python 3.11 or 3.12. In this folder, on Mac or Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows Command Prompt:

```cmd
py -3.11 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
```

## Start
```
python run.py
```

This starts the dashboard on http://localhost:8501. Press Ctrl+C to stop it. Add `--api` to start the scoring API on http://127.0.0.1:8000 too. The API has no login: it scores the file it is sent and cannot read saved data.

## Use
1. Create the first account. It is an expert, who can add other people on the **People** page.
2. On **Overview**, choose the dummy health claims or your own CSV, then click **Run agents**.
3. On **Cases**, read each case file and save your decision with a reason.
4. On **Documents**, read text, PDF or Word claim forms and compare them with the claims.
5. On **Ask**, ask about the claims. On **History**, save claims so later files are compared with them.
6. Experts can look for new **Patterns** and read the **Log**.

## The four agents
| Agent | Does | Stops when | Person in charge |
|---|---|---|---|
| 1. Detect | Scores and routes every claim, and picks a few ordinary ones for random checks | Fewer than 20 claims to compare; zero amounts and future dates go to a person | Team lead |
| 2. Case | Builds a case file and rechecks every fact against the data | A fact does not match, or there is no evidence | Investigator |
| 3. Answer | Answers a fixed set of question types from the claims data | The data has no answer; it refuses verdicts, decisions and personal traits | Investigator |
| 4. Pattern | Learns a rule from older confirmed results, tests it on newer ones and proposes it | Fewer than 60 confirmed results (15 of each kind), or the rule fails its test | Expert |

No agent approves, rejects, pays or accuses. An approved rule sends claims to review; it never changes a score. If an agent crashes, the error is logged and the claims go to the normal manual process.

The agents use fixed rules and statistics. Claude is optional and **off** by default. To turn it on, run `pip install anthropic`, then set `ANTHROPIC_API_KEY` and `DARWIN_LLM=on`. It then rewords case summaries and helps recognise question types. Claim IDs, amounts, dates and typed questions are sent to Anthropic when it is on. Any wording that adds a number or ID, or accuses someone, is thrown away. This option has only been tested with a stand-in, not a live key.

## Documents
Reads `.txt`, `.pdf` and `.docx` files up to 10 MB and 50 pages. It looks for labels such as `Claim ID`, `Patient ID`, `Hospital ID`, `Doctor ID`, `Witness ID`, `Total amount` and `Claim date`. Scanned pages are read with Tesseract and Poppler if both are installed on the computer; otherwise they are passed to a person. Scan reading makes mistakes, so check every value. Phone numbers, bank accounts and addresses are not read from documents yet. A person must confirm the values before they are used.

## Roles
| Role | Can use |
|---|---|
| Viewer | Totals and charts |
| Investigator | Also cases, documents, questions, history and decisions |
| Expert | Also patterns, the log and people |

Five wrong passwords lock an account for 5 minutes. Sessions end after 30 minutes without activity.

## Logs
- **Audit log** (in the database): every agent run, sign-in and decision, with who, when and the result. Each run also records the version of the rules and which graph was used. Entries and decisions cannot be edited through the app. Each entry is chained to the one before it, so later edits show up on the Log page. Someone with full access to the file could still rebuild the chain or remove the newest entries.
- **Technical log** (`data/logs/darwin.log`): errors for whoever maintains the app.

## Saved data
Claims, links and results are stored in `data/darwin.db`, which git ignores. To back it up, stop the app and copy that file. Set the `DARWIN_DB` environment variable to store it elsewhere.

To look at the data directly from Python:

```python
import sqlite3
import pandas as pd
print(pd.read_sql('SELECT * FROM fraud_results ORDER BY risk_score DESC LIMIT 10', sqlite3.connect('data/darwin.db')))
```

Moving from version 2: copy your old `data/darwin.db` into this version's `data` folder. The new columns are added when it opens.

## The claims graph
Each claim links to its claimant, provider, doctor, witness, agent and policy. Each claimant links to a phone, bank account and address. This finds groups that look unrelated, and each case file shows the path between the claims.

People at one address count once, so a family sharing an account is not suspicious. The rules look for strangers: three or more addresses behind one phone or account, or a chain of four or more people joined by two kinds of contact detail.

**Privacy:** phones, bank accounts and addresses are turned into codes as soon as a file is loaded. The real values are never saved. The codes depend on `data/secret.key`, which is created on first use. Back it up privately and never share it. If it is lost, new files will not match saved claims.

### Turn on Neo4j
1. Install Docker Desktop.
2. In this folder, set three values. In Windows Command Prompt:
   ```
   set NEO4J_PASSWORD=ChooseYourOwn123
   set NEO4J_USER=neo4j
   set NEO4J_URI=bolt://localhost:7687
   ```
   On Mac or Linux, use `export` instead of `set`.
3. Run `docker compose up -d`, wait about a minute, then run `python run.py` in the same window.
4. Run the agents. The sidebar should say **Claims graph: Neo4j**. To see the graph, open http://localhost:7474.

Each run adds its claims to Neo4j. Darwin compares Neo4j's links with its own. If Neo4j is off, fails or disagrees, it shows a warning and uses the built-in graph. Neo4j has been tested with a stand-in and a syntax checker, **not yet with a live server**.

## How claims are scored
| Evidence | Points | What it means |
|---|---|---|
| Links | 0 to 50 | A doctor and witness together too often inside one provider; strangers sharing a phone or bank account; or a hidden chain. Weaker points for a one-doctor provider, or a claimant and doctor sharing 3 or more claims |
| Records | 0 to 40 | A bill sent twice, one person in two hospitals at once, or a treatment that is rare for the diagnosis |
| Agent | 0 to 30 | One insurance agent behind most of a linked group, or behind several early claims at one provider |
| Time | 0 or 20 | At least 4 claims, and at least half of a group, fall within 30 days (files covering 90 days or more) |
| Money | 0 or 20 | Amount over 3 times the typical amount at other providers, for the same procedure when `procedure_code` is present |
| Policy | 0 or 20 | Claim before, or within 30 days after, the policy start |
| Anomaly | 0 to 10 | How unusual the claim looks to an Isolation Forest |

65 and above is High, 35 to below 65 is Medium, and anything lower is Low. No single kind of evidence can reach High. Every claim lists its reasons. A score of 100 does not mean a 100% chance of fraud. The points are chosen by judgement, not learned from real cases.

**Known gap:** an honest one-doctor clinic with a regular witness looks like a small ring from IDs alone, so it is often Medium.

## Optional claim columns
A CSV needs `claim_id`, `claimant_id`, `provider_id`, `doctor_id`, `amount` and `claim_date`. Everything below is optional, and blank values are allowed. The more contact details there are, the more links Darwin can find.

| Column | Use |
|---|---|
| `witness_id` | Doctor and witness pairs |
| `phone`, `bank_account`, `address` | Links between strangers, and hidden chains |
| `agent_id` | Agents behind linked groups or early claims |
| `policy_id` | Stored in the graph |
| `policy_start_date` | Early claims |
| `admission_date`, `discharge_date` | One person in two hospitals at once |
| `diagnosis_code`, `procedure_code` | Rare treatments and high amounts |

Dates must use one format for the whole column: `YYYY-MM-DD`, or day first as `DD/MM/YYYY` or `DD-MM-YYYY`.

## Measure accuracy against known outcomes
Create an `outcomes.csv` with `claim_id,is_fraud` (1 or 0) for past claims, then run:

```
python evaluate.py claims.csv outcomes.csv
```

This reports how many of the top 50 and 100 ranked claims were fraud. Include ordinary claims as well as investigated ones, or the result will be misleading. The bundled sample contains an obvious planted group, so a good result on it says nothing about real accuracy.

## Dummy data and stress tests
`data/dummy` holds 1,143 invented claims with 10 kinds of planted fraud, plus documents, questions and answer keys. See its README.

- `python evaluate_dummy.py` shows which planted cases are found.
- `python benchmark.py` tests invented hospitals and rings without contact details.

Use both to catch mistakes after changing the scoring. Neither is evidence of real accuracy.

## Where the AI is
| File | Technique |
|---|---|
| `app/core.py` | Isolation Forest (machine learning) and the final score |
| `app/evidence.py` | Rule-based evidence and reasons (not machine learning) |
| `app/graph_engine.py` | Neo4j and built-in claims graph (not machine learning) |
| `app/graph_analytics.py` | Rule-based graph and cluster analysis (not machine learning) |
| `app/agents/` | The four agents (rules and statistics; optional Claude wording) |

There is no Graph Neural Network. It needs many confirmed results to learn from.

## Tests
```
python -m pytest
python evaluate_agents.py
```

The second command prints a scorecard for each agent on invented data.

## Security and limitations
This is still a demo. It has logins, roles and a log, but the database is not encrypted (apart from scrambled contact details), there is no HTTPS, and nobody has done a security review. Keep it on one computer and do not use real customer data yet. Risk scores are rankings and cannot prove fraud.
