# `AI.PREDICT`

> **Source:** [`bigquery-ai/reference/predictive-ai.md#aipredict`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md#aipredict)

- **Description:** (Preview) Table-valued function that performs zero-shot regression and classification on structured data using TabFM, Google's pre-trained tabular foundation model. You pass a labeled training table and an unlabeled prediction table in a single call; the model learns in context. There is no `CREATE MODEL`, no training job, no connection, no endpoint, and no persisted model object.
- **Use cases:** Predicting a numeric or categorical column without building a model, filling in missing structured attributes, quick baselines before investing in a trained model, prediction inside an analytics pipeline where a model artifact would be overhead.
- [documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-predict)
- **Type:** Table-valued function (TVF) -- Preview

**Syntax:**
```sql
AI.PREDICT(
  { TABLE TRAINING_TABLE | (TRAINING_QUERY) },
  { TABLE PREDICTION_TABLE | (PREDICTION_QUERY) }
  [, label_col => 'LABEL_COL' ]
  [, model => 'MODEL' ]
  [, n_ensembles => N_ENSEMBLES ]
)
```

**Inputs:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `TRAINING_TABLE` / `TRAINING_QUERY` | Table/Query | Required | -- | Labeled training data. Must contain the label column; **every other column is treated as a feature**. |
| `PREDICTION_TABLE` / `PREDICTION_QUERY` | Table/Query | Required | -- | Rows to predict. Must contain all training feature columns; extra columns are allowed. |
| `label_col` | Named arg, STRING | Optional | `'label'` | Name of the label column in the training data. A column literally named `label` needs no argument. |
| `model` | Named arg, STRING | Optional | `'TabFM 1.1'` | `'TabFM 1.1'` (default) or `'TabFM 1.0'`. Pin explicitly to guard against future default changes. |
| `n_ensembles` | Named arg, INT64 | Optional | `4` | Ensemble passes in `[1, 32]`; supported on **`TabFM 1.1` only** (`'TabFM 1.0'` errors with `Ensemble is not supported for model TabFM 1.0.`). Scales `gen_ai_stats` input and output tokens linearly (`1x` at `1`, `4x` default, `8x` at `8`). |

Feature and label columns must be `STRING`, `BOOL`, `INT64`, `FLOAT64`, `NUMERIC`, or `BIGNUMERIC`. `DATE`, `TIMESTAMP`, `BYTES`, `JSON`, `GEOGRAPHY`, `ARRAY`, and `STRUCT` are rejected -- `EXTRACT` date parts into integers first.

**Task selection is implicit and type-driven.** There is no `task_type` argument:

| Label column type | Task | Added output columns |
|---|---|---|
| `INT64`, `FLOAT64`, `NUMERIC`, `BIGNUMERIC` | Regression | `predicted_<label>` (same type as the label) |
| `BOOL`, `STRING` | Classification | `predicted_<label>`, plus `predicted_<label>_probs` as `ARRAY<STRUCT<label STRING, prob FLOAT64>>` |

> **Cast your label.** A categorical encoded as INT64 (0/1, or a 1–5 rating) is silently treated as *regression* and you get fractional predictions with no probabilities. Cast it to `STRING` or `BOOL` to get classification. This consequence follows from the documented rule but is not itself documented.

The `label` subfield of `predicted_<label>_probs` is typed `STRING` even when the label column is `BOOL`. Array element ordering is not documented.

**Outputs:** The prediction input's columns plus the predicted column(s) above.

> **Doc bug.** The reference page states that AI.PREDICT "returns the columns from the training table or query result". Both of Google's own worked examples contradict this -- the returned rows are the *prediction* rows. Trust the behavior, not the sentence.

**Supported models:** **TabFM 1.1** (default, Preview) and **TabFM 1.0**, selectable via `model => 'TabFM 1.1'` or `'TabFM 1.0'` (logged in `gen_ai_stats` as `endpoint = 'TabFM-1.1'` / `'TabFM-1.0'`). `n_ensembles` (`[1, 32]`, default `4`) is supported on TabFM 1.1 only.

**Best practices:** Pin `model => 'TabFM 1.1'` explicitly to guard against future default changes, and tune `n_ensembles` (`[1, 32]`, default `4`) to trade linear token cost against accuracy (`n_ensembles => 1` cuts token spend 4x for fast exploration). Keep the feature set within the `128`-column hard limit (expanded from `50` in TabFM 1.1), and split train/predict deterministically (e.g., `FARM_FINGERPRINT`). To evaluate TabFM without paying for a second token-billed inference pass, materialize `AI.PREDICT` output once to a table and score the persisted predictions with model-free [`ML.METRICS`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/reference/model-free-functions.md#mlmetrics) (overall, per slice via `segment_by_cols`, or at custom probability thresholds). Use `AI.PREDICT` as a zero-DDL baseline: if a trained `CREATE MODEL` beats it materially, the training cost is justified; if not, you have saved a model lifecycle.

**Limitations (re-verified on TabFM 1.1, `2026-12-01`):**
- **Small run-to-run ensemble drift can still occur on TabFM 1.1:** Whereas TabFM 1.0 drifted ~1% across uncached calls, TabFM 1.1 is much tighter (`0/64` rows moved on `2026-12-01`; re-measured `2026-12-06` at default `n_ensembles = 4`, `59/64` rows differed by mean `2.4 g`, max `10.0 g` on `4,121 g` average — ~0.06%). Pin `model => 'TabFM 1.1'` and **materialize results once before scoring with [`ML.METRICS`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/reference/model-free-functions.md#mlmetrics)** to avoid both ensemble jitter and paying TabFM token billing twice via `AI.EVALUATE`.
- **`128` feature columns** maximum (expanded from `50` in TabFM 1.1 on `2026-11-23`; verified live `2026-12-01`: `128` features run in `1.06s`, `129` fails at query analysis time with *The number of features 129 exceeds the maximum allowed number of features 128.*).
- **`10` classification categories** maximum (documented; checked at runtime).
- **`80,000` sampled training rows** maximum (expanded from the old `10,000`-row OOM ceiling in TabFM 1.1 on `2026-11-23`; verified live `2026-12-01` running `15,000` training rows × `60` features in **`1.67s`**). Can score millions of prediction rows in a single BigQuery job.
- **Interactive ~1–2s latency (up to 50× faster than TabFM 1.0):** Measured live `2026-12-01`: `0.97s`–`1.43s` on penguins (down from `30–95s` on TabFM 1.0), and `1.67s` on `15,000 × 60` `AI.EVALUATE`.
- Concurrency, timeouts, and internal NULL imputation remain undocumented; `AI.PREDICT` does not appear in the standard BigQuery quotas table.

**Locations:** Available in all supported BigQuery ML locations (non-remote models), plus the US and EU multi-regions.

**Pricing (active since `2026-11-17`):** TabFM token-based billing is **active** (effective `2026-11-17`) alongside standard BigQuery compute (slots or bytes processed) for non-inference parts of the query:

```
Input tokens  = (train_rows * columns + predict_rows * (columns - 1)) * n_ensembles
Output tokens = predict_rows * n_ensembles
```

at **`$0.05` / 1M input tokens** and **`$0.20` / 1M output tokens**. Exact billed tokens are directly observable per job in `region-us.INFORMATION_SCHEMA.JOBS.gen_ai_stats.endpoint_stats[]` under **`endpoint = 'TabFM-1.1'`** or **`'TabFM-1.0'`**. On TabFM 1.1, `n_ensembles` defaults to **`4`** and is configurable in **`[1, 32]`**, scaling both input and output tokens linearly (`1x` at `n_ensembles => 1`, `4x` default, `8x` at `8` — e.g., on 250 train × 7 cols + 30 predict × 6 cols = `1,930` single-pass input tokens, default `n_ensembles => 4` logs `7,720` prompt tokens and `120` candidate tokens).

> **A `COUNT(*)` over `AI.PREDICT` still prunes inference.** Re-verified live on TabFM 1.1 (`2026-12-01`): `SELECT COUNT(*) FROM AI.PREDICT(...)` returned in **`0.54s`** without invoking inference (the planner prunes model execution when no `predicted_*` column is referenced). Always project a `predicted_*` column when smoke-testing limits or verifying execution.

**Provisioned throughput:** Not specified.

**BigFrames API:** `bigframes.bigquery.ai.predict(training_df, prediction_df, *, label_col='label')` (in `bigframes 2.51.0`, returning a BigFrames `DataFrame` with `predicted_<label>` and classification probability columns). The wrapper only exposes `label_col` — neither `model` nor `n_ensembles` is exposed yet; use `%%bigquery` or `session.read_gbq_query()` when setting them.

**Repo examples (tested):** [`workflows/tabular_prediction/`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/tabular_prediction) (zero-shot `TabFM 1.1` vs. trained `LINEAR_REG` and `BOOSTED_TREE_REGRESSOR` on identical `FARM_FINGERPRINT` splits), [`workflows/rare_fraud_detection/`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/rare_fraud_detection) (stratified context sampling, inline SQL Bayes prior-odds recalibration, and live `n_ensembles` vs. `gen_ai_stats` cost sweep), and [`bigquery-ml/workflows/two_stage_fraud_cascade/`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/two_stage_fraud_cascade) (Stage-1 `BOOSTED_TREE_CLASSIFIER` clearing `98%` of out-of-time traffic before routing the `Top 2%` grey zone to `AI.PREDICT` `TabFM 1.1`, cutting live token spend `25.6x` while reaching `PR-AUC = 0.7899`).

---
