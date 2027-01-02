# Conversation Emotion Timeline

Upload a conversation transcript and see how each speaker's emotions change over the conversation.
Built for human-robot interaction (HRI) research: after a user study with a social robot such as
Furhat, load the session transcript to find where participants got frustrated, surprised or happy,
and how that lines up with what the robot said.

Everything runs in the browser. The transcript never leaves your computer, which matters for
study data.

**Try it live:** [huggingface.co/spaces/Aro231/conversation-emotion-timeline](https://huggingface.co/spaces/Aro231/conversation-emotion-timeline)

## What it does

- Reads a transcript in `Speaker: text` format (timestamps like `[00:01:23]` optional) or a CSV
  with `speaker,text` columns.
- Labels every turn with one of seven emotions (Ekman's six basic emotions plus neutral) using my
  [emotion-in-dialogue](https://github.com/dioarooj/emotion-in-dialogue) model, with the previous
  two turns as context, the same way the model was trained.
- Shows an **emotion timeline**: one lane per speaker, one bar per turn. Bar colour is the most
  likely emotion, bar height is how emotional the turn is (the probability it is not neutral).
  Hover a bar to read the turn, click it to jump to it in the table.
- Shows a **per-speaker summary** of how often each emotion appears.
- Measures **emotion dynamics** for each speaker: *inertia* (does the speaker stay in their own
  emotional state from one turn to their next?) and *contagion* (does the speaker pick up the other
  person's state from the turn before?). These measures are validated against human labels; see below.
- Exports a **CSV** with every emotion's probability for every turn, ready for R, pandas or a
  spreadsheet, so sessions and study conditions can be compared.

## The model

DistilRoBERTa fine-tuned on DailyDialog, 78% accuracy on the DailyDialog test set. It is hosted on
the Hugging Face Hub as [Aro231/emotion-in-dialogue](https://huggingface.co/Aro231/emotion-in-dialogue)
and runs in the browser through [Transformers.js](https://huggingface.co/docs/transformers.js) as an
8-bit quantised ONNX file (about 80 MB, downloaded once and then cached).

Limitations: the model reads only the words, not tone of voice or facial expression. It was trained
on written everyday dialogue, so spoken transcripts and robot dialogue are out of its training
domain. Most conversation is neutral, so it is cautious and often labels mild emotions as neutral.
On the robot quiz example, for instance, "This is so annoying" comes out as surprise rather
than anger, and "I'm a bit nervous" as neutral rather than fear. Treat the output as a starting
point for analysis, not ground truth.

## Are the dynamics numbers trustworthy?

Emotion contagion and inertia are standard measures in affective science, but here they are computed
from a classifier's output, not from human ratings. [`research/`](research/README.md) checks them
against human labels on 1,000 DailyDialog conversations (7,740 turns), using the exact model the app runs.
Everything was measured on a CPU and can be rerun with three commands.

![Validation of the dynamics measures](research/results/dynamics_validation.png)

What came out:

- **Pooled over many conversations, the model's probabilities recover the human-label values.**
  Valence contagion is 0.46 from the model and 0.41 from human labels; inertia is 0.42 and 0.48.
  Using only the top label underestimates every measure, so the app uses the probabilities. The
  "which emotion follows which" matrix matches the human one closely (correlation 0.97).
- **Most of that correlation is shared mood, not contagion.** Once each conversation's average is
  removed, human labels show no turn-to-turn contagion (0.01, 95% CI [-0.06, 0.07]) but some
  inertia (0.12 [0.07, 0.18]). The app's model reports contagion of 0.11 [0.06, 0.15].
- **Context in the classifier creates contagion that isn't there.** In a controlled test with the
  same classifier trained with 0, 1 or 2 previous turns, context raises emotions-only macro-F1 from
  0.357 to 0.39 but raises within-conversation contagion from -0.02 to 0.16 and 0.19, while human
  labels show 0.01. **To measure contagion, set Context to "None".** The app warns when it isn't.
- **Single sessions are noisy.** A conversation's mean valence agrees with the human labels at
  Spearman 0.68, but contagion from a single session of 10 or more turns only at 0.43. Compare
  conditions over many sessions, not single values.

## Study API: many sessions in one database

The app analyses one transcript at a time, but a study has many participants, sessions and
conditions. `server/` is a small Node.js + TypeScript backend (Fastify, SQLite through Node's
built-in `node:sqlite`) that stores the per-turn predictions of every session and answers
study-level questions with SQL and the same `src/dynamics.ts` code the app uses.

```bash
npm run server                        # http://127.0.0.1:8787, data in study.db
API_TOKEN=change-me npm run server    # require "Authorization: Bearer change-me"
npm run server:seed -- demo.db        # load 1,000 DailyDialog conversations as a demo study
docker build -f server/Dockerfile -t emotion-timeline-api .   # or run it as a container
```

| Endpoint | What it does |
|---|---|
| `POST /api/sessions` | Store a session: study, participant, optional condition, and per-turn speaker and emotion probabilities. The request is validated (all seven probabilities between 0 and 1, no unknown fields). |
| `GET /api/sessions?study=&participant=&condition=` | List sessions |
| `GET /api/sessions/:id`, `DELETE /api/sessions/:id` | One session with its turns; delete it and its turns |
| `GET /api/studies/:study/summary` | Per condition and speaker: sessions, turns, share of each top emotion, mean intensity and valence (one SQL `GROUP BY`) |
| `GET /api/studies/:study/dynamics?condition=` | Inertia and contagion pooled over sessions, overall and per speaker. Pairs never cross from one session into the next. |
| `GET /api/studies/:study/export.csv` | One row per turn, ready for R or pandas |

**Privacy by default.** The transcript text is **not** stored unless a request sets `storeText: true`;
the database then holds only speakers, timestamps and emotion probabilities. Deleting a session
removes its turns too (foreign key with `ON DELETE CASCADE`).

**Checked against the research code.** The tests load the 1,000 DailyDialog test conversations
through the API and compare the study-level result with `research/validate.py`: the pooled contagion
is 0.455 over 6,740 cross-speaker pairs, the same value to three decimals, and no pair crosses a
session boundary.

**Speed** (`npm run server:bench`, measured in a 4-vCPU cloud container, single Node process, SQLite
file, 1,000 sessions and 7,740 turns stored; results in `server/results/bench.json`):

| Request | Requests/s | p50 | p99 |
|---|---|---|---|
| Store one conversation (`POST`, 10 connections) | 2,201 | 4 ms | 9 ms |
| Read one session | 10,728 | <1 ms | 5 ms |
| List one participant's sessions | 8,999 | 1 ms | 7 ms |
| Study summary over all 7,740 turns | 180 | 56 ms | 61 ms |
| Pooled dynamics over all sessions | 33 | 123 ms | 232 ms |
| CSV export of the whole study | 29 | 138 ms | 253 ms |

Loading all 1,000 conversations one request at a time took 1.2 s (852 sessions/s).

GitHub Actions runs lint, type checks, all tests and both builds on every push, then builds the API
image and smoke-tests the running container (health check, token check, store and summarise a session).

## Data pipeline: a DuckDB warehouse for the dialogue corpus

The research numbers above come from Python scripts that each read the raw files on their own.
[`warehouse/`](warehouse/) turns that into one reproducible SQL pipeline: the whole DailyDialog release
(13,118 conversations, 102,979 turns, emotion and dialogue-act labels) plus the app model's predictions
on the test split go through extract, load, transform and data tests, and the analysis tables come out
of SQL.

```
pinned files (SHA-256) ─▶ raw.* ─▶ stg_dialogues ─┬─▶ quarantine_dialogues
                                                  ├─▶ stg_turns (quarantined conversations left out)
                                                  └─▶ int_split_overlap
                          raw.predictions ─▶ stg_predictions
stg_turns + stg_predictions + int_split_overlap ─▶ int_turns_scored
marts: mart_data_quality · mart_label_distribution · mart_transitions · mart_dynamics · mart_leakage
```

- **Extract.** Every source file is downloaded from a pinned commit and checked against its SHA-256
  hash, so the build cannot silently pick up a changed file.
- **Transform.** Each model is a plain `.sql` file that names its inputs with `{{ ref('model') }}`.
  A small runner ([`pipeline.py`](warehouse/pipeline.py)) reads those references, builds the models in
  dependency order and refuses cycles or unknown references. Turns are split and labelled with DuckDB
  list functions; contagion and inertia use window functions (`lag` over each conversation and speaker)
  and `corr`.
- **Quarantine.** A conversation whose number of turns does not match its labels is moved to
  `quarantine_dialogues` with a reason instead of being silently misaligned. The current release has none.
- **Data tests.** 19 tests in [`tests.yml`](warehouse/tests.yml): uniqueness, missing values, accepted
  labels, probabilities summing to 1, row counts that must match, and that every prediction's text and
  gold label agree with the release. A failing `error` test stops the build; a `warn` test is reported.
- **Reproducible.** Two builds from the same files give identical tables (checked by fingerprints). That
  needed one fix: DuckDB aggregates in parallel, so a correlation could differ in its last bits between
  runs. The marts round those values to 12 decimals.

What it found:

| split | conversations | turns | exact duplicates inside the split | also in the training split |
|---|---:|---:|---:|---:|
| train | 11,118 | 87,170 | 603 | |
| validation | 1,000 | 8,069 | 5 | **77** |
| test | 1,000 | 7,740 | 4 | **106** |

- **10.6% of the DailyDialog test conversations also appear, word for word, in the training split**
  (7.7% of validation). The pipeline flags this as a warning on every build. For the model in this app it
  does not inflate the score: emotions-only macro-F1 is 0.357 on the 106 repeated conversations and 0.375
  on the other 894 (difference 95% CI [-0.149, 0.071], bootstrap over conversations). Results reported
  on this test set by other work may still be affected.
- **The SQL marts reproduce the Python research code exactly.** All 24 contagion and inertia values
  (valence and intensity, gold labels, model probabilities and top labels, pooled and within-conversation)
  match `research/results/validation.json` to the third decimal, and the tests check the SQL against the
  Python functions on synthetic data to 1e-6.
- **Fast enough to rerun on every commit.** The full build takes 1.2 s in a 4-vCPU cloud container
  (no GPU): load 0.12 s, all eleven SQL models 0.66 s, data tests 0.03 s. The twelve dynamics measures
  take 25 ms in SQL and 120 ms with the Python research code ([`analysis.json`](warehouse/results/analysis.json)).

```bash
pip install -r warehouse/requirements.txt
python -m warehouse.pipeline       # downloads the pinned files, builds warehouse/build/warehouse.duckdb
python -m warehouse.analysis       # leakage bootstrap, agreement with research/, timing
python -m pytest warehouse         # 29 tests on synthetic files, no downloads
```

The marts are exported to [`warehouse/results/`](warehouse/results/) as CSV, together with the build
report (row counts, timings, every test result).

### Excel report

Many teams read results in Excel, not in a dashboard. [`excel_report.py`](warehouse/excel_report.py)
writes [`emotion_report.xlsx`](warehouse/results/emotion_report.xlsx) from the warehouse. It is a live
workbook, not pasted numbers:

- **Turns:** one row per test turn (7,740) as an Excel table with filters, holding the text, gold label,
  prediction, confidence and whether the conversation is also in the training split.
- **Overview:** KPIs written as formulas (`COUNTIFS`, `AVERAGEIFS`) over that table. A drop-down switches
  the whole workbook between all test dialogues, the ones not seen in training and the ones also in
  training.
- **Per emotion:** precision, recall and F1 per label as formulas, with a bar chart. **Confusion:** a
  confusion matrix of `COUNTIFS` cells with a colour scale.

The tests and CI open the file in LibreOffice, set the drop-down, recalculate every formula, and
compare each cell with the SQL metrics in `metrics.py`, for all three subsets.

| subset | turns | accuracy | macro-F1 | mean confidence | confidence - accuracy |
|---|---:|---:|---:|---:|---:|
| all test dialogues | 7,740 | 78.7% | 0.380 | 0.836 | +0.049 |
| not seen in training | 6,983 | 79.0% | 0.375 | 0.838 | +0.048 |
| also in training | 757 | 76.4% | 0.357 | 0.820 | +0.057 |

The model is slightly overconfident everywhere: its average confidence is about 5 points above its
accuracy, a little more on the repeated conversations.

```bash
python -m warehouse.excel_report     # writes warehouse/results/emotion_report.xlsx
```

### The same warehouse on Google BigQuery

[`bigquery.py`](warehouse/bigquery.py) runs the warehouse on Google BigQuery and checks it table by table
against the DuckDB build. Five models need BigQuery's SQL dialect and have their own version in
[`models_bigquery/`](warehouse/models_bigquery/):

- DuckDB's list lambdas become `ARRAY(SELECT ... FROM UNNEST(...) WITH OFFSET)`, and 1-based list
  indexing becomes `OFFSET()`.
- `MD5` returns bytes in BigQuery, so it is wrapped in `TO_HEX`.
- Correlated subqueries become joins.
- BigQuery arrays cannot hold `NULL`, so a label code that isn't a number becomes -1. The quarantine
  still catches it as "outside 0-6".

The other six models run unchanged. The raw tables are built by the same Python code as the DuckDB
build and uploaded, so both engines start from identical rows. The script uses only load jobs and
`CREATE TABLE ... AS SELECT`, so it runs in the free BigQuery sandbox with no billing account.

Run in Google Cloud Shell on 2 January 2027 ([`bigquery_check.json`](warehouse/results/bigquery_check.json)):

| | result |
|---|---|
| tables built in BigQuery | 11 (102,979 turns, 13,118 dialogues) |
| identical to the DuckDB tables, row by row | **11 of 11** |
| data tests from `tests.yml`, run in BigQuery | 18 pass, 1 warning (the 183 validation and test dialogues also in train), 0 fail |
| upload of the raw tables | 11.0 s |
| all eleven models | 19.6 s (1.5 to 2.5 s each) |
| data scanned | 47.7 MB (the free tier allows 1 TB a month) |

DuckDB builds the same tables in 1.2 s in a 4-vCPU container. BigQuery takes about 1.5 s per
query, whatever the size, so at 100,000 rows it is slower. It only pays off on data that no longer
fits on one machine. The point here is that the SQL and the data tests move to a cloud warehouse
with the same results.

```bash
# in Google Cloud Shell (already signed in), with a project selected:
curl -s --location https://raw.githubusercontent.com/dioarooj/conversation-emotion-timeline/main/warehouse/bq_cloudshell.sh | bash
# or anywhere with Google credentials:
pip install google-cloud-bigquery pyarrow db-dtypes
python -m warehouse.pipeline && python -m warehouse.bigquery --project YOUR_PROJECT
```

### Orchestration with Airflow

[`warehouse/dags/warehouse_dag.py`](warehouse/dags/warehouse_dag.py) runs the same build as an Airflow
DAG (Airflow 3.4). The task graph is generated from the SQL files: one task per model, wired by its
`{{ ref() }}` dependencies. A model with data tests gets a `check__` task right after it, and every model
that uses it waits for that check. So bad data stops where it is found, and parts of the warehouse that
don't depend on it still build. The steps live in [`steps.py`](warehouse/steps.py) and run without
Airflow too. The tests check that the step-by-step build gives the same tables as `pipeline.py` and
that the DAG has the same edges as the SQL graph.

```
extract (3 retries) ─▶ load ─▶ build__stg_dialogues ─▶ check__stg_dialogues ─▶ build__quarantine_dialogues ─▶ …
                            └▶ build__stg_predictions ─▶ check__stg_predictions ─▶ build__int_turns_scored ─▶ …
… ─▶ export (CSV marts) ─▶ fingerprint
```

A fault drill ([`drill.py`](warehouse/dags/drill.py), results in
[`airflow_drill.json`](warehouse/results/airflow_drill.json), CPU) runs the DAG three times:

| run | outcome | tasks |
|---|---|---|
| clean data | success, 9.3 s | 22 succeeded; all 11 tables identical (by fingerprint) to the plain pipeline's |
| one prediction row changed, hashes checked | `extract` refuses the file after 3 retries | nothing built |
| same row, hash check off (a source meant to change) | `check__stg_predictions` fails | 13 succeeded, 8 skipped as `upstream_failed` |

In the third run the label distribution, data-quality and quarantine tables still build, while every
table that uses the predictions (`int_turns_scored`, dynamics, leakage, transitions) is held back.
The one-shot `pipeline.py` runs all models first and its tests at the end, so there the faulty row is
already in every mart when the build fails. The DAG costs time: 9.3 s against 1.2 s for the one-shot
build, mostly Airflow's per-task overhead.

```bash
pip install "apache-airflow==3.4.1"
export AIRFLOW_HOME=/tmp/airflow AIRFLOW__CORE__DAGS_FOLDER=$PWD/warehouse/dags
airflow db migrate && airflow dags test emotion_warehouse
python -m warehouse.dags.drill        # the three runs above
```

### Analytics dashboard

[`warehouse/dashboard.py`](warehouse/dashboard.py) is a Streamlit dashboard on top of the warehouse, for
looking at the model and the corpus without writing SQL. Every number on it is defined once, as SQL, in
[`warehouse/metrics.py`](warehouse/metrics.py); the tests check each of those queries against a plain
Python computation, and run the app headless to click through its filters.

![The analytics dashboard](warehouse/results/dashboard.png)

- **Filter** by all test dialogues, only the ones not seen in training, or only the 106 that are.
- **Model quality:** KPI tiles, precision/recall/F1 per emotion, a confusion matrix, a calibration
  curve with expected calibration error, and a threshold slider ("keep an emotion only when its
  probability is at least t").
- **Conversations:** pick any test conversation (or sort by worst accuracy) and see gold and model
  valence turn by turn next to the text.
- **Emotion dynamics** from `mart_dynamics`, label distribution per split, and **data quality**: the
  result of every data test from the last build.

What the dashboard showed (numbers in [`dashboard_metrics.json`](warehouse/results/dashboard_metrics.json)):

- **The model over-calls emotions.** It labels 28.8% of test turns as emotional; the annotators labelled
  18.3%. Surprise is predicted 373 times for 116 real cases (precision 0.24, recall 0.76); 671 neutral
  turns are called joy.
- **It is fairly well calibrated** (expected calibration error 0.050) but somewhat overconfident in the
  middle range: turns with 55-75% confidence are right 50-66% of the time.
- **A stricter threshold looks better than it is.** Keeping an emotion only above p = 0.7 brings the
  emotional share to 19.0% and macro-F1 from 0.380 to 0.398 on the test set. But that threshold was picked
  on the test set. Picking it on half of the conversations and scoring the other half (40 random
  halvings) gives an average gain of only +0.007 (95% of halvings between -0.033 and +0.029). The share
  of emotional turns is fixable with a threshold; the emotion scores mostly are not.

```bash
python -m warehouse.pipeline        # build the warehouse first
streamlit run warehouse/dashboard.py
python -m warehouse.metrics         # writes results/dashboard_metrics.json
```

## Tests

```bash
npm test                           # TypeScript (Vitest): app and study API
cd research && python -m pytest    # Python
python -m pytest warehouse         # SQL pipeline and dashboard
```

Both implementations of the dynamics measures are checked against the same fixture
(`research/fixture.json`), so the numbers in the app and in the validation study are computed the same way.

## Run it locally

You need [Node.js](https://nodejs.org) (the LTS version).

```bash
npm install
npm run dev
```

Then open the address it prints (usually http://localhost:5173).

`npm run build` makes a static site in `dist/` that can be hosted anywhere, such as GitHub Pages or a
static Hugging Face Space.

## How the code is organised

| File | What it does |
|------|--------------|
| `src/transcript/parse.ts` | Turns the pasted text or CSV into a list of turns |
| `src/model/worker.ts` | Loads the model and classifies turns in a background thread, so the page never freezes |
| `src/model/useClassifier.ts` | Connects the page to the worker and collects results as they arrive |
| `src/analysis.ts` | Per-speaker summaries and the CSV export |
| `src/dynamics.ts` | Valence, emotional inertia and contagion, transition counts |
| `src/components/Dynamics.tsx` | The emotion-dynamics table, with the context warning |
| `research/` | Validation of the dynamics measures against human labels, in Python |
| `tests/` | Vitest tests, including the cross-check against the Python implementation |
| `src/components/Timeline.tsx` | The timeline chart, drawn with plain SVG |
| `src/components/SpeakerSummary.tsx` | The per-speaker bars |
| `src/components/TurnTable.tsx` | The turn-by-turn table |
| `src/samples/index.ts` | Two made-up example transcripts |
| `server/src/app.ts` | Study API: routes, request validation, pooled dynamics, CSV export |
| `server/src/db.ts`, `server/src/schema.sql` | SQLite schema and queries |
| `server/src/seed.ts` | Loads the DailyDialog predictions as a demo study |
| `server/test/`, `server/bench/` | API tests and the load test |
| `warehouse/models/*.sql` | The SQL models of the DuckDB warehouse |
| `warehouse/pipeline.py`, `warehouse/tests.yml` | Pipeline runner (dependency order, data tests, exports) and the data tests |
| `warehouse/steps.py`, `warehouse/dags/` | Build steps and the Airflow DAG generated from the SQL graph, with a fault drill |
| `warehouse/bigquery.py`, `warehouse/models_bigquery/` | The warehouse on Google BigQuery (dialect versions of five models) and the check against DuckDB |
| `warehouse/excel_report.py` | Excel workbook with formula-based KPIs, a subset drop-down and a chart |
| `warehouse/metrics.py`, `warehouse/dashboard.py` | Metric definitions in SQL and the Streamlit dashboard that shows them |

Built with React, TypeScript, Vite and Transformers.js; the study API with Fastify and SQLite; the data pipeline with DuckDB.

## License

MIT
