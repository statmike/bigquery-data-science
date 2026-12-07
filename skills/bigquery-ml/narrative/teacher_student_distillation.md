> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/teacher_student_distillation/teacher_student_distillation.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/teacher_student_distillation/teacher_student_distillation.ipynb)

# Zero-Shot Teacher to Trained Student Distillation — BigQuery ML + BigQuery AI

Teams often have millions of unlabeled text records and zero historical training labels. Calling a foundation model like `AI.CLASSIFY` (`gemini-3.8-flash`) solves the cold-start problem in one SQL statement, but paying per-token LLM inference on every row of a multi-million-row table is slow and expensive when a lightweight deterministic classifier can deliver nearly identical accuracy on BigQuery slots alone.

This workflow runs a live **teacher-to-student distillation pipeline** entirely inside BigQuery SQL on `bigquery-public-data.bbc_news.fulltext` (`2,225` real news articles across 5 categories: `business`, `entertainment`, `politics`, `sport`, `tech`), keeping ground-truth `category` **strictly hidden** from both teacher labeling and student training until the final holdout audit:

1. **Step 1 — Deduplicated deterministic split (`teacher_pool` + `gold_holdout`):** Deduplicate exact duplicate article bodies (`2,225` rows → `2,092` unique articles) so no article leaks across splits, then partition deterministically into a `550`-row unlabeled `teacher_pool` and an untouched `450`-row `gold_holdout`.
2. **Step 2 — Zero-shot foundation teacher (`AI.CLASSIFY`, `gemini-3.8-flash`):** Bootstrap training labels on the `550`-row `teacher_pool` using end-user credentials (no connection needed), record the exact `job_id`, and audit live tokens in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`.
3. **Step 3 — Train two deterministic students strictly on teacher labels:**
   - **Student A (Zero-Token SQL Student):** `LOGISTIC_REG` with `TRANSFORM(ML.TF_IDF(REGEXP_EXTRACT_ALL(LOWER(body), r'[a-z]{3,}'), 1000, 2) OVER())` — `$0.00` AI token cost at training and serving.
   - **Student B (In-BigQuery Embedding Student):** `LOGISTIC_REG` trained over built-in GA `AI.EMBED(..., model => 'embeddinggemma-300m', task_type => 'CLASSIFICATION')` vectors — `$0.00` Vertex AI charges and `$0.00` token billing (BigQuery slots only).
4. **Step 4 — Gold-holdout parity audit (`ML.METRICS`) and 1M-row economics:** Score Teacher (`AI.CLASSIFY`), Student A, and Student B on the `450`-row `gold_holdout`, evaluate teacher-student agreement and ground-truth accuracy / macro-F1 via model-free `ML.METRICS`, and compare measured `gen_ai_stats` token spend against BigQuery scan bytes projected to `1M` rows.

> **When to distill explicitly vs. use GA `AI.CLASSIFY(..., optimization_mode => 'MINIMIZE_COST')`:** For one-off batch queries of `>= 3,000` rows, `AI.CLASSIFY` optimized mode (demonstrated in `bigquery-ai/workflows/enterprise_search_rerank` (`enterprise_search_rerank`)) automatically distills a temporary local model per query. Building an explicit `CREATE MODEL` student here gives you a **permanent, versioned, exportable BigQuery ML artifact** with deterministic `ML.PREDICT` inference, `ML.WEIGHTS` interpretability, Vertex AI Model Registry support, and zero LLM calls on recurring daily batches.

**Models used:** `models/logistic_regression` (`LOGISTIC_REG`)
**Functions used:** `ML.PREDICT` | `ML.TRAINING_INFO` | `functions/text` (`ML.TF_IDF`) | `functions/evaluation` (`ML.METRICS`) | `bigquery-ai/functions/ai_classify` (`AI.CLASSIFY`) | `bigquery-ai/functions/ai_embed` (`AI.EMBED`)

**Related workflows:** `workflows/embeddings_classification` (`Embeddings as Features for Hierarchical Classification`) (multiclass vs. pairwise vs. `VECTOR_SEARCH` over embeddings) | `workflows/two_stage_fraud_cascade` (`Two-Stage Fraud Cascade`) (hybrid trained + foundation scoring economics) | `bigquery-ai/workflows/enterprise_search_rerank` (`Enterprise Search & Rerank (BigQuery AI)`) (managed `MINIMIZE_COST` multi-label `AI.CLASSIFY` and `gen_ai_stats` audit)

**Data:** [`bigquery-public-data.bbc_news.fulltext`](https://console.cloud.google.com/marketplace/product/bigquery-public-datasets) — `2,225` BBC News articles (`2,092` unique bodies) across 5 topic classes (`business`, `entertainment`, `politics`, `sport`, `tech`).

**Launch stage:** `LOGISTIC_REG`, `ML.PREDICT`, `ML.TRAINING_INFO`, `ML.TF_IDF`, `AI.CLASSIFY`, and `AI.EMBED` (`embeddinggemma-300m`) are GA; `ML.METRICS` is in Preview.

**References:** `RESOURCES.md` (Full reference) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate, and ensure the shared `bq_ml` dataset exists. No Cloud resource connection is required — `AI.CLASSIFY` (text), `AI.EMBED` (`embeddinggemma-300m`), `CREATE MODEL`, `ML.TF_IDF`, `ML.PREDICT`, and `ML.METRICS` all run natively inside BigQuery on end-user credentials.

```python
import os
from pathlib import Path
import google.auth

PROJECT_ID = 'your-gcp-project-id'  # <-- Replace with your project ID (or leave to auto-detect)
if PROJECT_ID == 'your-gcp-project-id':
    for _p in [Path.cwd(), *Path.cwd().parents]:
        if (_p / '.env').is_file():
            for _k, _v in (l.split('=', 1) for l in (_p / '.env').read_text().splitlines() if '=' in l and not l.strip().startswith('#')):
                os.environ.setdefault(_k.strip(), _v.strip().strip('\'"'))
            break
    PROJECT_ID = os.environ.get('GOOGLE_CLOUD_PROJECT') or google.auth.default()[1] or 'your-gcp-project-id'
LOCATION = 'US'  # BigQuery dataset location
DATASET_ID = 'bq_ml'  # Shared dataset across all bigquery-ml notebooks
```

### Environment

> **Already set up the project environment?** The cell below is a no-op — packages are already in your kernel. See the `setup` (Setup Reference) for details.
>
> **Running standalone** (Colab, Colab Enterprise, Vertex AI Workbench)? The cell below installs required packages into your current kernel.

```python
import time
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from google.cloud import bigquery

client = bigquery.Client(project=PROJECT_ID, location=LOCATION)
pd.set_option('display.max_colwidth', None)
pd.set_option('display.max_columns', 20)
plt.rcParams.update({
    'figure.facecolor': 'white',
    'axes.facecolor': 'white',
    'axes.grid': True,
    'grid.alpha': 0.25,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'font.size': 10,
})

# Create the shared dataset (idempotent)
dataset_ref = bigquery.DatasetReference(PROJECT_ID, DATASET_ID)
dataset = bigquery.Dataset(dataset_ref)
dataset.location = LOCATION
client.create_dataset(dataset, exists_ok=True)
print(f'Dataset {PROJECT_ID}.{DATASET_ID} ready')

NO_CACHE = bigquery.QueryJobConfig(use_query_cache=False)

CATEGORIES = ['business', 'entertainment', 'politics', 'sport', 'tech']
TEACHER_POOL_SIZE = 550
GOLD_HOLDOUT_SIZE = 450

# Configurable list-price assumptions for Step 4 economics
# gemini-3.8-flash Vertex AI token rates (introductory Dec 2026: $0.75/1M in, $3.75/1M out incl. thoughts)
FLASH_INPUT_USD_PER_1M = 0.75
FLASH_OUTPUT_USD_PER_1M = 3.75
# BigQuery on-demand scan rate ($6.25 / TiB)
BQ_USD_PER_TIB = 6.25
BYTES_PER_TIB = float(1024 ** 4)

job_ledger = {}
perf_ledger = {}
```

---
## Step 1 — Deduplicated deterministic split (`teacher_pool` and `gold_holdout`)

Inspection of `bigquery-public-data.bbc_news.fulltext` shows `2,225` rows containing `2,092` distinct article bodies (`133` exact duplicates). Splitting raw rows without deduplicating first would leak identical articles between `teacher_pool` and `gold_holdout`.

We deduplicate strictly on `body`, order deterministically by `FARM_FINGERPRINT(body)`, and build three isolated tables:
- **`workflow_distill_teacher_pool` (`550` rows):** Contains only `article_id`, `title`, `body`, and `article_text` (`CONCAT(title, '. ', LEFT(body, 1500))`). **No ground-truth `category` column exists in this table.**
- **`workflow_distill_holdout_features` (`450` rows):** Unlabeled holdout articles scored by the teacher and both students in Step 4.
- **`workflow_distill_gold_labels` (`450` rows):** Sealed ground-truth `true_category` table joined **only** during the Step 4 final audit.

```python
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_corpus` AS
WITH dedup AS (
  SELECT
    title,
    body,
    category
  FROM `bigquery-public-data.bbc_news.fulltext`
  WHERE title IS NOT NULL AND body IS NOT NULL AND category IS NOT NULL
  QUALIFY ROW_NUMBER() OVER (PARTITION BY body ORDER BY title) = 1
)
SELECT
  ROW_NUMBER() OVER (ORDER BY FARM_FINGERPRINT(body)) AS article_id,
  title,
  body,
  CONCAT(title, '. ', LEFT(body, 1500)) AS article_text,
  category AS true_category
FROM dedup
''').result()

client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_pool` AS
SELECT article_id, title, body, article_text
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_corpus`
WHERE article_id <= {TEACHER_POOL_SIZE}
''').result()

client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_features` AS
SELECT article_id, title, body, article_text
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_corpus`
WHERE article_id > {TEACHER_POOL_SIZE}
  AND article_id <= {TEACHER_POOL_SIZE + GOLD_HOLDOUT_SIZE}
''').result()

client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_gold_labels` AS
SELECT article_id, true_category
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_corpus`
WHERE article_id > {TEACHER_POOL_SIZE}
  AND article_id <= {TEACHER_POOL_SIZE + GOLD_HOLDOUT_SIZE}
''').result()

# Verify row counts, zero overlap, and character lengths (without peeking at labels in training tables)
split_check = client.query(f'''
SELECT
  'teacher_pool (unlabeled)' AS split,
  COUNT(*) AS n_articles,
  ROUND(AVG(LENGTH(body)), 1) AS avg_body_chars,
  ROUND(AVG(LENGTH(article_text)), 1) AS avg_input_chars
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_pool`
UNION ALL
SELECT
  'gold_holdout (features only)' AS split,
  COUNT(*) AS n_articles,
  ROUND(AVG(LENGTH(body)), 1) AS avg_body_chars,
  ROUND(AVG(LENGTH(article_text)), 1) AS avg_input_chars
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_features`
''').to_dataframe()

overlap = client.query(f'''
SELECT COUNT(*) AS overlap_cnt
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_pool` AS a
INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_features` AS b
  ON a.article_id = b.article_id OR a.body = b.body
''').to_dataframe()['overlap_cnt'].iloc[0]

print(f'Deduplicated corpus ready. Overlap between teacher_pool and gold_holdout: {int(overlap)} rows')
display(split_check)
```

---
## Step 2 — Zero-shot foundation teacher (`AI.CLASSIFY`, `gemini-3.8-flash`)

With zero historical labels on `workflow_distill_teacher_pool`, we run `AI.CLASSIFY` pinned to `endpoint => 'gemini-3.8-flash'` to bootstrap silver training labels across all `550` articles.

We capture the exact BigQuery `job_id` so we can query `region-us.INFORMATION_SCHEMA.JOBS.gen_ai_stats` (`WHERE statement_type != 'SCRIPT'`) and measure the true token footprint per `1k` articles and projected to `1M` articles.

```python
t0 = time.time()
teacher_pool_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_labeled` AS
SELECT
  article_id,
  title,
  body,
  article_text,
  AI.CLASSIFY(
    article_text,
    ['business', 'entertainment', 'politics', 'sport', 'tech'],
    endpoint => 'gemini-3.8-flash'
  ) AS teacher_label
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_pool`
''', job_config=NO_CACHE)
teacher_pool_job.result()
teacher_pool_s = round(time.time() - t0, 2)

job_ledger['teacher_pool_classify'] = teacher_pool_job.job_id
perf_ledger['teacher_pool_classify'] = {
    'latency_s': teacher_pool_s,
    'bytes_billed': int(teacher_pool_job.total_bytes_billed or 0),
    'rows': TEACHER_POOL_SIZE,
}

teacher_dist_df = client.query(f'''
SELECT
  COALESCE(teacher_label, '<NULL>') AS teacher_label,
  COUNT(*) AS articles,
  ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) AS pct
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_labeled`
GROUP BY teacher_label
ORDER BY articles DESC
''', job_config=NO_CACHE).to_dataframe()

print(f'Teacher AI.CLASSIFY labeled {TEACHER_POOL_SIZE} articles in {teacher_pool_s}s')
display(teacher_dist_df)
```

```python
def fetch_gen_ai_stats(job_ids: dict[str, str], max_polls: int = 12) -> pd.DataFrame:
    job_case = '\n'.join(f"    WHEN '{jid}' THEN '{stage}'" for stage, jid in job_ids.items())
    job_in = ', '.join(f"'{jid}'" for jid in job_ids.values())
    sql = f'''
    SELECT
      job_id,
      CASE job_id
    {job_case}
      END AS stage,
      REGEXP_EXTRACT(es.endpoint, r'[^/]+$') AS endpoint,
      (SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d) AS prompt_tokens,
      (SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d) AS candidates_tokens,
      COALESCE(es.thoughts_token_count, 0) AS thoughts_token_count
    FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
      UNNEST(gen_ai_stats.endpoint_stats) AS es
    WHERE job_id IN ({job_in})
      AND statement_type != 'SCRIPT'
      AND es.endpoint NOT IN ('FN_UNISERVE_EMBED_ID')
    ORDER BY stage, endpoint
    '''
    df = pd.DataFrame()
    for _ in range(max_polls):
        time.sleep(2)
        df = client.query(sql).to_dataframe()
        if len(df) >= len(job_ids):
            break
    return df

t_stats = fetch_gen_ai_stats({'teacher_pool_classify': job_ledger['teacher_pool_classify']}, max_polls=12)
tp_in = int(t_stats['prompt_tokens'].sum())
tp_cand = int(t_stats['candidates_tokens'].sum())
tp_thoughts = int(t_stats['thoughts_token_count'].sum())
tp_out_billed = tp_cand + tp_thoughts
tp_usd = (tp_in * FLASH_INPUT_USD_PER_1M + tp_out_billed * FLASH_OUTPUT_USD_PER_1M) / 1_000_000.0
per_1k_usd = tp_usd * (1_000.0 / TEACHER_POOL_SIZE)
per_1m_usd = tp_usd * (1_000_000.0 / TEACHER_POOL_SIZE)

print(
    f'Teacher labeling ({TEACHER_POOL_SIZE} rows): {tp_in:,} prompt + {tp_cand:,} candidate + '
    f'{tp_thoughts:,} thoughts tokens -> ${tp_usd:.4f} live (${per_1k_usd:.4f} / 1k rows, ${per_1m_usd:,.2f} / 1M rows)'
)
display(t_stats)
```

**Step 2 takeaway (verified live on `550` unlabeled articles):**

- **Zero-shot bootstrap in one SQL query:** `AI.CLASSIFY` (`endpoint => 'gemini-3.8-flash'`) labeled all `550` articles with zero `NULL` failures (`142` `business`, `129` `sport`, `102` `entertainment`, `101` `politics`, `76` `tech`).
- **Live `gen_ai_stats` footprint:** Labeling `550` articles consumed `265,554` prompt tokens, `1,650` candidate tokens, and `11,750` reasoning `thoughts_token_count` (`278,954` total tokens, `$0.2494` at configurable list rates of `$0.75/1M` input and `$3.75/1M` output including thoughts). That translates to `$0.4535` per `1k` rows — or **`$453.48` per `1M` rows** if run directly in production instead of distilling a student.

---
## Step 3 — Train two deterministic students strictly on teacher labels

Both students train **exclusively** on `workflow_distill_teacher_labeled` (`WHERE teacher_label IS NOT NULL`) — never touching `workflow_distill_gold_labels`:

1. **Student A (Zero-Token SQL Student — `ML.TF_IDF` + `LOGISTIC_REG`):** Embeds tokenization and `ML.TF_IDF(REGEXP_EXTRACT_ALL(LOWER(body), r'[a-z]{3,}'), 1000, 2) OVER()` directly inside the model's `TRANSFORM` clause (fixing the `frequency_threshold = 2` dictionary inside the model artifact so `ML.PREDICT` reuses the exact training vocabulary). Serving cost is `$0.00` AI tokens — pure BigQuery SQL compute.
2. **Student B (In-BigQuery Embedding Student — `embeddinggemma-300m` + `LOGISTIC_REG`):** Generates `768`-dim semantic vectors in BigQuery using GA `AI.EMBED(..., model => 'embeddinggemma-300m', task_type => 'CLASSIFICATION')` (`$0.00` token billing, `$0.00` Vertex AI charges) and trains a multiclass `LOGISTIC_REG` classifier directly over the `ARRAY<FLOAT64>` column.

```python
t0 = time.time()
student_a_job = client.query(f'''
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_distill_student_tfidf`
TRANSFORM(
  ML.TF_IDF(REGEXP_EXTRACT_ALL(LOWER(body), r'[a-z]{{3,}}'), 1000, 2) OVER() AS body_tfidf,
  teacher_label
)
OPTIONS(
  model_type = 'LOGISTIC_REG',
  input_label_cols = ['teacher_label'],
  data_split_method = 'NO_SPLIT',
  l2_reg = 0.001,
  ls_init_learn_rate = 1.0,
  early_stop = FALSE,
  max_iterations = 25
) AS
SELECT body, teacher_label
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_labeled`
WHERE teacher_label IS NOT NULL
''', job_config=NO_CACHE)
student_a_job.result()
student_a_train_s = round(time.time() - t0, 2)

a_info = client.query(f'''
SELECT iteration, ROUND(loss, 6) AS loss, ROUND(learning_rate, 4) AS learning_rate, duration_ms
FROM ML.TRAINING_INFO(MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_distill_student_tfidf`)
ORDER BY iteration
''', job_config=NO_CACHE).to_dataframe()

print(f'Trained Student A (TF-IDF LOGISTIC_REG) in {student_a_train_s}s ({len(a_info)} iterations, final loss = {a_info["loss"].iloc[-1]:.6f})')
display(a_info.tail(4))
```

```python
# Generate built-in GA embeddinggemma-300m vectors on teacher_pool ($0 token billing, BQ slots only)
t0 = time.time()
teacher_emb_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_emb` AS
SELECT
  article_id,
  teacher_label,
  AI.EMBED(
    article_text,
    model => 'embeddinggemma-300m',
    task_type => 'CLASSIFICATION'
  ).result AS text_emb
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_labeled`
WHERE teacher_label IS NOT NULL
''', job_config=NO_CACHE)
teacher_emb_job.result()
teacher_emb_s = round(time.time() - t0, 2)
job_ledger['teacher_pool_embed'] = teacher_emb_job.job_id

# Train Student B directly over the 768-dim ARRAY<FLOAT64> embedding column
t1 = time.time()
student_b_job = client.query(f'''
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_distill_student_embed`
OPTIONS(
  model_type = 'LOGISTIC_REG',
  input_label_cols = ['teacher_label'],
  data_split_method = 'NO_SPLIT',
  l2_reg = 1.0,
  max_iterations = 30
) AS
SELECT text_emb, teacher_label
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_emb`
''', job_config=NO_CACHE)
student_b_job.result()
student_b_train_s = round(time.time() - t1, 2)

b_info = client.query(f'''
SELECT iteration, ROUND(loss, 6) AS loss, ROUND(learning_rate, 4) AS learning_rate, duration_ms
FROM ML.TRAINING_INFO(MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_distill_student_embed`)
ORDER BY iteration
''', job_config=NO_CACHE).to_dataframe()

emb_dims = client.query(f'''
SELECT ANY_VALUE(ARRAY_LENGTH(text_emb)) AS dims, COUNT(*) AS n_rows
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_teacher_emb`
''').to_dataframe()

print(f'Embedded {int(emb_dims["n_rows"].iloc[0])} articles ({int(emb_dims["dims"].iloc[0])}-dim embeddinggemma-300m) in {teacher_emb_s}s')
print(f'Trained Student B (Embedding LOGISTIC_REG) in {student_b_train_s}s ({len(b_info)} iterations, final loss = {b_info["loss"].iloc[-1]:.6f})')
display(b_info.tail(4))
```

**Step 3 takeaway (verified live — zero ground-truth `category` seen by either student):**

- **Student A (Zero-Token SQL Student — `ML.TF_IDF` + `LOGISTIC_REG`):** Trained on `550` teacher-labeled rows in `93.16s` (`25` iterations, final `loss = 0.012083`). Note the regularization scale for sparse `ML.TF_IDF` vectors in BigQuery ML: using `l2_reg = 0.001` (rather than `l2_reg = 1.0`, which over-penalizes small sparse TF-IDF weights and stops early) lets all `1,000` vocabulary terms converge cleanly inside the saved `TRANSFORM` dictionary.
- **Student B (In-BigQuery Embedding Student — `embeddinggemma-300m` + `LOGISTIC_REG`):** Embedded all `550` articles into `768`-dim vectors in `5.72s` using built-in GA `AI.EMBED(..., model => 'embeddinggemma-300m', task_type => 'CLASSIFICATION')` (`0` billed AI tokens in `gen_ai_stats`) and trained the `LOGISTIC_REG` head in `90.98s` (`16` iterations, final `loss = 0.067113`).

---
## Step 4 — Gold-holdout parity audit (`ML.METRICS`) and 1M-row economics

Now we unseal `workflow_distill_gold_labels` (`450` untouched articles) and score all three models on the **exact same `450` rows**:
1. **Teacher (`AI.CLASSIFY`, `gemini-3.8-flash`):** Live LLM scoring on `gold_holdout`, capturing exact `job_id`, latency, and `gen_ai_stats` tokens.
2. **Student A (`TF-IDF` + `LOGISTIC_REG`):** Pure SQL `ML.PREDICT`, capturing latency and `total_bytes_billed`.
3. **Student B (`embeddinggemma-300m` + `LOGISTIC_REG`):** Built-in `AI.EMBED` + `ML.PREDICT`, capturing `job_id`, latency, and `total_bytes_billed`.

We then materialize one unified table (`workflow_distill_eval_table`) and run model-free `ML.METRICS` (`STRING` 5-class macro-averaged `precision`, `recall`, `f1_score`, plus `accuracy`) to measure both **ground-truth quality** and **teacher-student agreement**.

```python
# 1. Score gold_holdout with Teacher (AI.CLASSIFY on gemini-3.8-flash)
t0 = time.time()
holdout_teacher_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_teacher` AS
SELECT
  article_id,
  AI.CLASSIFY(
    article_text,
    ['business', 'entertainment', 'politics', 'sport', 'tech'],
    endpoint => 'gemini-3.8-flash'
  ) AS pred_teacher
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_features`
''', job_config=NO_CACHE)
holdout_teacher_job.result()
holdout_teacher_s = round(time.time() - t0, 2)
job_ledger['gold_holdout_teacher'] = holdout_teacher_job.job_id
perf_ledger['teacher'] = {
    'latency_s': holdout_teacher_s,
    'bytes_billed': int(holdout_teacher_job.total_bytes_billed or 0),
    'bytes_processed': int(holdout_teacher_job.total_bytes_processed or 0),
}

# 2. Score gold_holdout with Student A (Zero-Token TF-IDF LOGISTIC_REG)
t0 = time.time()
holdout_a_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_student_a` AS
SELECT
  article_id,
  predicted_teacher_label AS pred_student_tfidf
FROM ML.PREDICT(
  MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_distill_student_tfidf`,
  (SELECT article_id, body FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_features`)
)
''', job_config=NO_CACHE)
holdout_a_job.result()
holdout_a_s = round(time.time() - t0, 2)
perf_ledger['student_a'] = {
    'latency_s': holdout_a_s,
    'bytes_billed': int(holdout_a_job.total_bytes_billed or 0),
    'bytes_processed': int(holdout_a_job.total_bytes_processed or 0),
}

# 3. Score gold_holdout with Student B (embeddinggemma-300m + LOGISTIC_REG)
t0 = time.time()
holdout_b_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_student_b` AS
WITH embedded AS (
  SELECT
    article_id,
    AI.EMBED(
      article_text,
      model => 'embeddinggemma-300m',
      task_type => 'CLASSIFICATION'
    ).result AS text_emb
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_features`
)
SELECT
  article_id,
  predicted_teacher_label AS pred_student_embed
FROM ML.PREDICT(
  MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_distill_student_embed`,
  (SELECT article_id, text_emb FROM embedded)
)
''', job_config=NO_CACHE)
holdout_b_job.result()
holdout_b_s = round(time.time() - t0, 2)
job_ledger['gold_holdout_student_b'] = holdout_b_job.job_id
perf_ledger['student_b'] = {
    'latency_s': holdout_b_s,
    'bytes_billed': int(holdout_b_job.total_bytes_billed or 0),
    'bytes_processed': int(holdout_b_job.total_bytes_processed or 0),
}

# 4. Materialize unified 1:1 gold evaluation table
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table` AS
SELECT
  g.article_id,
  g.true_category,
  t.pred_teacher,
  a.pred_student_tfidf,
  b.pred_student_embed
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_gold_labels` AS g
INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_teacher` AS t USING (article_id)
INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_student_a` AS a USING (article_id)
INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_student_b` AS b USING (article_id)
''', job_config=NO_CACHE).result()

print(f'Scored all {GOLD_HOLDOUT_SIZE} gold_holdout rows:')
print(f'  Teacher (AI.CLASSIFY gemini-3.8-flash):     {holdout_teacher_s:5.2f}s')
print(f'  Student A (TF-IDF LOGISTIC_REG):            {holdout_a_s:5.2f}s  ({perf_ledger["student_a"]["bytes_processed"] / 1e6:.2f} MB scanned)')
print(f'  Student B (embeddinggemma-300m + LOGISTIC): {holdout_b_s:5.2f}s  ({perf_ledger["student_b"]["bytes_processed"] / 1e6:.2f} MB scanned)')
```

```python
# 1. Ground-truth quality via model-free ML.METRICS (5-class STRING macro precision/recall/F1 + accuracy)
gold_metrics_df = client.query(f'''
SELECT '1_Teacher (AI.CLASSIFY gemini-3.8-flash)' AS model, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table`, predicted_col => 'pred_teacher', actual_col => 'true_category', task_type => 'classification')
UNION ALL
SELECT '2_Student A (TF-IDF LOGISTIC_REG)' AS model, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table`, predicted_col => 'pred_student_tfidf', actual_col => 'true_category', task_type => 'classification')
UNION ALL
SELECT '3_Student B (embeddinggemma-300m + LOGISTIC)' AS model, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table`, predicted_col => 'pred_student_embed', actual_col => 'true_category', task_type => 'classification')
ORDER BY model
''', job_config=NO_CACHE).to_dataframe()

# 2. Teacher-student fidelity (agreement with teacher predictions) via ML.METRICS
fidelity_df = client.query(f'''
SELECT 'Student A vs. Teacher' AS comparison, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table`, predicted_col => 'pred_student_tfidf', actual_col => 'pred_teacher', task_type => 'classification')
UNION ALL
SELECT 'Student B vs. Teacher' AS comparison, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table`, predicted_col => 'pred_student_embed', actual_col => 'pred_teacher', task_type => 'classification')
ORDER BY comparison
''', job_config=NO_CACHE).to_dataframe()

# 3. Per-class accuracy across all 5 BBC News categories
per_class_df = client.query(f'''
SELECT
  true_category AS category,
  COUNT(*) AS n_articles,
  ROUND(AVG(IF(pred_teacher = true_category, 1.0, 0.0)), 4) AS teacher_acc,
  ROUND(AVG(IF(pred_student_tfidf = true_category, 1.0, 0.0)), 4) AS student_a_acc,
  ROUND(AVG(IF(pred_student_embed = true_category, 1.0, 0.0)), 4) AS student_b_acc
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table`
GROUP BY true_category
ORDER BY true_category
''', job_config=NO_CACHE).to_dataframe()

print('=== Gold-Holdout Quality vs. True Hidden Category (450 Rows, Model-Free ML.METRICS) ===')
display(gold_metrics_df.round(4))
print('=== Teacher-Student Fidelity on 450 Holdout Rows (ML.METRICS vs. Teacher) ===')
display(fidelity_df.round(4))
print('=== Per-Category Accuracy Breakdown ===')
display(per_class_df)

# Chart 1: Overall Accuracy / Macro-F1 / Agreement (Left) + Per-Category Accuracy (Right)
fig, axes = plt.subplots(1, 2, figsize=(12.8, 4.8), dpi=120)

# Left panel: Overall Gold Accuracy, Macro-F1, and Teacher Agreement
ax = axes[0]
m_labels = ['Teacher\n(gemini-3.8-flash)', 'Student A\n(TF-IDF SQL)', 'Student B\n(embeddinggemma-300m)']
acc_vals = list(gold_metrics_df['accuracy'].astype(float))
f1_vals = list(gold_metrics_df['f1_score'].astype(float))
agree_vals = [1.0, float(fidelity_df.loc[0, 'accuracy']), float(fidelity_df.loc[1, 'accuracy'])]

x = np.arange(len(m_labels))
w = 0.25
for offset, vals, color, lbl in [
    (-w, acc_vals, '#1a73e8', 'Gold Accuracy'),
    (0.0, f1_vals, '#188038', 'Gold Macro-F1'),
    (w, agree_vals, '#f9ab00', 'Teacher Agreement'),
]:
    bars = ax.bar(x + offset, vals, width=w, color=color, label=lbl)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.015, f'{v:.3f}', ha='center', va='bottom', fontsize=8.0, fontweight='bold')

min_left = min(acc_vals + f1_vals + agree_vals)
y_lo_left = 0.0 if min_left < 0.72 else 0.70
ax.set_xticks(x)
ax.set_xticklabels(m_labels, fontsize=8.8)
ax.set_ylim(y_lo_left, 1.16)
ax.set_ylabel('Score (0 to 1)')
ax.set_title('Gold-Holdout Parity & Teacher Fidelity (450 Articles)')
ax.legend(frameon=False, fontsize=8.5, loc='upper center', ncol=3)

# Right panel: Per-Category Accuracy across all 5 BBC News topics
ax = axes[1]
cats = list(per_class_df['category'])
xc = np.arange(len(cats))
w2 = 0.25
all_cat_vals = []
for offset, col, color, lbl in [
    (-w2, 'teacher_acc', '#ea4335', 'Teacher (gemini-3.8-flash)'),
    (0.0, 'student_a_acc', '#1a73e8', 'Student A (TF-IDF SQL)'),
    (w2, 'student_b_acc', '#188038', 'Student B (embeddinggemma-300m)'),
]:
    vals = list(per_class_df[col].astype(float))
    all_cat_vals.extend(vals)
    ax.bar(xc + offset, vals, width=w2, color=color, label=lbl)

y_lo_right = 0.0 if min(all_cat_vals) < 0.72 else 0.70
ax.set_xticks(xc)
ax.set_xticklabels(cats, fontsize=9)
ax.set_ylim(y_lo_right, 1.16)
ax.set_ylabel('Per-Category Accuracy')
ax.set_title('Per-Topic Gold Accuracy Across 5 BBC Categories')
ax.legend(frameon=False, fontsize=8.0, loc='upper center', ncol=2)

plt.tight_layout()
plt.show()
```

```python
# Inspect sample articles where Teacher, Student A (TF-IDF), and Student B (embeddinggemma-300m) disagree
disagree_df = client.query(f'''
SELECT
  e.article_id,
  f.title,
  e.true_category,
  e.pred_teacher,
  e.pred_student_tfidf,
  e.pred_student_embed
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_distill_eval_table` AS e
INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_distill_holdout_features` AS f
  USING (article_id)
WHERE e.pred_student_tfidf != e.pred_teacher
   OR e.pred_student_embed != e.pred_teacher
ORDER BY e.article_id
LIMIT 8
''', job_config=NO_CACHE).to_dataframe()
print(f'Sample holdout disagreements (showing up to 8):')
display(disagree_df)
```

```python
# Audit all AI jobs from this notebook in INFORMATION_SCHEMA.JOBS.gen_ai_stats
all_stats_df = fetch_gen_ai_stats(job_ledger, max_polls=12)
print('=== Live gen_ai_stats Across Teacher & Built-in Embedding Jobs (statement_type != SCRIPT) ===')
display(all_stats_df)

# Extract exact live token counts for the 450-row gold_holdout teacher run
ht_rows = all_stats_df[all_stats_df['stage'] == 'gold_holdout_teacher']
ht_in = int(ht_rows['prompt_tokens'].sum())
ht_cand = int(ht_rows['candidates_tokens'].sum())
ht_thoughts = int(ht_rows['thoughts_token_count'].sum())
ht_out_billed = ht_cand + ht_thoughts
ht_tot_tokens = ht_in + ht_out_billed

# Verify built-in embeddinggemma-300m billed tokens = 0
emb_rows = all_stats_df[all_stats_df['endpoint'].str.contains('embeddinggemma-300m', case=False, na=False)]
emb_billed_tokens = int(emb_rows['prompt_tokens'].sum() + emb_rows['candidates_tokens'].sum() + emb_rows['thoughts_token_count'].sum()) if len(emb_rows) else 0
print(f'Verified built-in embeddinggemma-300m billed AI tokens in gen_ai_stats: {emb_billed_tokens}')

# Compute per-1k-row and projected 1M-row economics
SCALE_N = 1_000_000
teacher_tokens_per_1k = ht_tot_tokens * (1_000.0 / GOLD_HOLDOUT_SIZE)
teacher_ai_usd_1m = (
    (ht_in * FLASH_INPUT_USD_PER_1M + ht_out_billed * FLASH_OUTPUT_USD_PER_1M)
    / 1_000_000.0
    * (SCALE_N / GOLD_HOLDOUT_SIZE)
)

# BigQuery scan cost scaled linearly from actual bytes_processed per article (ignoring the 10 MB minimum billing floor at 1M-row scale)
teacher_bq_usd_1m = (perf_ledger['teacher']['bytes_processed'] / GOLD_HOLDOUT_SIZE) * SCALE_N / BYTES_PER_TIB * BQ_USD_PER_TIB
student_a_bq_usd_1m = (perf_ledger['student_a']['bytes_processed'] / GOLD_HOLDOUT_SIZE) * SCALE_N / BYTES_PER_TIB * BQ_USD_PER_TIB
student_b_bq_usd_1m = (perf_ledger['student_b']['bytes_processed'] / GOLD_HOLDOUT_SIZE) * SCALE_N / BYTES_PER_TIB * BQ_USD_PER_TIB

# Total 1M-row cost (including one-time 550-row teacher bootstrap spend for both students)
teacher_total_1m = teacher_ai_usd_1m + teacher_bq_usd_1m
student_a_total_1m = tp_usd + student_a_bq_usd_1m
student_b_total_1m = tp_usd + student_b_bq_usd_1m

econ_df = pd.DataFrame([
    {
        'architecture': 'Teacher (AI.CLASSIFY gemini-3.8-flash)',
        'holdout_latency_s': perf_ledger['teacher']['latency_s'],
        'ai_tokens_per_1k_rows': round(teacher_tokens_per_1k, 1),
        'bootstrap_usd_550_rows': 0.0,
        'ai_token_usd_1m_rows': round(teacher_ai_usd_1m, 2),
        'bq_scan_usd_1m_rows': round(teacher_bq_usd_1m, 4),
        'total_usd_1m_rows': round(teacher_total_1m, 2),
        'savings_vs_teacher': '1.0x (baseline)',
    },
    {
        'architecture': 'Student A (TF-IDF + LOGISTIC_REG)',
        'holdout_latency_s': perf_ledger['student_a']['latency_s'],
        'ai_tokens_per_1k_rows': 0.0,
        'bootstrap_usd_550_rows': round(tp_usd, 4),
        'ai_token_usd_1m_rows': 0.0,
        'bq_scan_usd_1m_rows': round(student_a_bq_usd_1m, 4),
        'total_usd_1m_rows': round(student_a_total_1m, 2),
        'savings_vs_teacher': f'{teacher_total_1m / student_a_total_1m:,.0f}x cheaper',
    },
    {
        'architecture': 'Student B (embeddinggemma-300m + LOGISTIC_REG)',
        'holdout_latency_s': perf_ledger['student_b']['latency_s'],
        'ai_tokens_per_1k_rows': 0.0,
        'bootstrap_usd_550_rows': round(tp_usd, 4),
        'ai_token_usd_1m_rows': 0.0,
        'bq_scan_usd_1m_rows': round(student_b_bq_usd_1m, 4),
        'total_usd_1m_rows': round(student_b_total_1m, 2),
        'savings_vs_teacher': f'{teacher_total_1m / student_b_total_1m:,.0f}x cheaper',
    },
])

print(
    f'Projected 1M-row inference spend: Teacher ${teacher_total_1m:,.2f} vs. '
    f'Student A ${student_a_total_1m:.2f} ({teacher_total_1m / student_a_total_1m:,.0f}x cheaper) vs. '
    f'Student B ${student_b_total_1m:.2f} ({teacher_total_1m / student_b_total_1m:,.0f}x cheaper)'
)
display(econ_df)

# Chart 2: Log-Scale Projected 1M-Row Cost (Left) + Holdout Scoring Latency (Right)
fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.4), dpi=120)

c_labels = ['Teacher\n(AI.CLASSIFY\ngemini-3.8-flash)', 'Student A\n(TF-IDF\nLOGISTIC_REG)', 'Student B\n(embeddinggemma-300m\n+ LOGISTIC_REG)']
c_colors = ['#ea4335', '#1a73e8', '#188038']

# Left panel: Log-scale projected 1M-row total cost (USD, incl. 550-row bootstrap + BQ bytes)
ax = axes[0]
usd_vals = [teacher_total_1m, student_a_total_1m, student_b_total_1m]
bars = ax.bar(c_labels, usd_vals, color=c_colors, width=0.52)
ax.set_yscale('log')
ax.set_ylim(min(usd_vals) * 0.25, max(usd_vals) * 6.0)
for b, val in zip(bars, usd_vals):
    lbl = f'${val:,.2f}'
    ax.text(b.get_x() + b.get_width() / 2, val * 1.25, lbl, ha='center', va='bottom', fontsize=9.5, fontweight='bold')
ax.set_ylabel('Projected 1M-Row Total Cost (USD, log scale)')
ax.set_title('1M-Row Economics (AI Tokens + BQ Scan + 550-Row Bootstrap)')

# Right panel: Live 450-row holdout scoring latency
ax = axes[1]
lat_vals = [perf_ledger['teacher']['latency_s'], perf_ledger['student_a']['latency_s'], perf_ledger['student_b']['latency_s']]
bars = ax.bar(c_labels, lat_vals, color=c_colors, width=0.52)
for b, val in zip(bars, lat_vals):
    ax.text(b.get_x() + b.get_width() / 2, val + max(lat_vals) * 0.03, f'{val:.2f}s', ha='center', va='bottom', fontsize=9.5, fontweight='bold')
ax.set_ylim(0, max(lat_vals) * 1.22)
ax.set_ylabel('Wall-Clock Scoring Latency on 450 Articles (s)')
ax.set_title('Live Inference Latency on Identical 450-Row Holdout')

plt.tight_layout()
plt.show()
```

**Step 4 takeaway (verified live on `450` untouched `gold_holdout` articles):**

- **Near-teacher ground-truth accuracy with zero human labels:** Against sealed `true_category` via model-free `ML.METRICS`, the zero-shot Teacher (`gemini-3.8-flash`) scored **`0.9978` accuracy / `0.9977` macro-F1** (`449/450`). Distilled strictly from `550` teacher labels, **Student B (`embeddinggemma-300m` + `LOGISTIC_REG`)** achieved **`0.9733` accuracy / `0.9720` macro-F1** (`0.9711` teacher agreement, `1.0000` accuracy on `entertainment`, `politics`, and `sport`), while **Student A (pure SQL `ML.TF_IDF` + `LOGISTIC_REG`)** achieved **`0.9644` accuracy / `0.9641` macro-F1** (`0.9622` teacher agreement, outperforming Student B on keyword-distinct `business` at `0.9800` vs. `0.9500` and `tech` at `0.9398` vs. `0.9157`).
- **Concrete semantic vs. lexical trade-offs:** Inspecting the holdout disagreements illustrates why Student B edges Student A overall: on `"Players sought for $1m prize"` (`tech`) and `"Holmes wins '2004 top TV moment'"` (`entertainment`), TF-IDF was pulled toward `sport` by lexical tokens (`players`, `Holmes`), while `embeddinggemma-300m` resolved the semantic context accurately; conversely, on `"EU software patent law delayed"` (`tech`), TF-IDF matched the exact technical keyword cleanly.
- **Over `1,700x` lower 1M-row inference spend:** On the `450`-row holdout, Teacher consumed `218,674` prompt + `1,350` candidate + `9,905` thoughts = `229,929` total tokens (`510,953.3` tokens per `1k` rows, `$458.26` projected per `1M` rows). Both students logged **`0` billed AI tokens** in `gen_ai_stats` (verified explicitly for `EMBEDDINGGEMMA-300M`), cutting projected `1M`-row total cost (including the `$0.2494` one-time `550`-row teacher bootstrap plus BigQuery scan bytes at `$6.25/TiB`) to **`$0.26`** — **`1,734x` cheaper** for Student A (`2.33s` holdout latency, `4.3x` faster) and **`1,769x` cheaper** for Student B (`4.22s` holdout latency, `2.4x` faster).

### Decision table across teacher and distilled students

All metrics below come directly from this notebook's live BigQuery execution on the identical **`450`-row untouched BBC News gold holdout** and `INFORMATION_SCHEMA.JOBS.gen_ai_stats`.

| Dimension | Zero-Shot Teacher (`AI.CLASSIFY`, `gemini-3.8-flash`) | Student A (Zero-Token `ML.TF_IDF` + `LOGISTIC_REG`) | Student B (`embeddinggemma-300m` + `LOGISTIC_REG`) |
|---|---|---|---|
| **Training labels required** | Zero (uses category names directly) | `550` teacher-bootstrapped labels (`$0.2494` one-time, zero human labels) | `550` teacher-bootstrapped labels (`$0.2494` one-time, zero human labels) |
| **Gold accuracy / Macro-F1 (`ML.METRICS`)** | **`0.9978`** / **`0.9977`** (`449/450`) | `0.9644` / `0.9641` (`0.9622` teacher agreement) | `0.9733` / `0.9720` (`0.9711` teacher agreement) |
| **Per-topic accuracy (`bus / ent / pol / spo / tech`)** | `0.990 / 1.000 / 1.000 / 1.000 / 1.000` | `0.980 / 0.948 / 0.974 / 0.974 / 0.940` | `0.950 / 1.000 / 1.000 / 1.000 / 0.916` |
| **450-row holdout latency** | `9.98s` | **`2.33s`** (`4.3x` faster; `1.18 MB` scanned) | `4.22s` (`2.4x` faster; `0.76 MB` scanned) |
| **Live `gen_ai_stats` serving tokens** | `510,953.3` tokens / `1k` rows (`218,674` in, `1,350` cand, `9,905` thoughts on `450` rows) | **`0` AI tokens** (pure BigQuery SQL `TRANSFORM`) | **`0` AI tokens** (`EMBEDDINGGEMMA-300M`, BigQuery slots only) |
| **Projected `1M`-row total cost (incl. bootstrap)** | `$458.26` (`1.0x` baseline) | **`$0.26`** (`1,734x` cheaper) | **`$0.26`** (`1,769x` cheaper) |
| **Artifact & determinism** | Managed LLM call (no saved model artifact) | Permanent deterministic `LOGISTIC_REG` with embedded TF-IDF vocabulary | Permanent deterministic `LOGISTIC_REG` over `768`-dim built-in vectors |
| **Best for** | Cold-start exploration, small batches (`< 5k` rows), rapidly changing taxonomies, and bootstrapping training labels | High-volume (`1M+` rows) keyword-rich document routing needing minimum latency, zero AI spend, and linear term weights | High-volume semantic classification where phrasing variation or ambiguity benefits from dense built-in embeddings at `$0` Vertex AI token cost |

---
## Related content

- `workflows/embeddings_classification` (`workflows/embeddings_classification/`) — benchmarks direct multiclass classification over `AI.EMBED` vectors against pairwise models and `VECTOR_SEARCH`.
- `workflows/two_stage_fraud_cascade` (`workflows/two_stage_fraud_cascade/`) — hybrid cascade pairing a fast BigQuery ML filter with targeted `TabFM 1.1` (`AI.PREDICT`) foundation scoring.
- `bigquery-ai/workflows/enterprise_search_rerank` (`Enterprise Search & Rerank (BigQuery AI)`) — GA `AI.CLASSIFY(..., optimization_mode => 'MINIMIZE_COST')` one-shot managed distillation and `gen_ai_stats` audit.
- `models/logistic_regression` (`models/logistic_regression/`) and `functions/text` (`functions/text/`) — full `LOGISTIC_REG` lifecycle and `ML.TF_IDF` `frequency_threshold` gotchas.
- `functions/evaluation` (`functions/evaluation/`) — model-free `ML.METRICS` evaluation across saved predictions.
- `bigquery-ai/functions/ai_classify` (`AI.CLASSIFY`) and `bigquery-ai/functions/ai_embed` (`AI.EMBED`) — complete syntax and model options.
