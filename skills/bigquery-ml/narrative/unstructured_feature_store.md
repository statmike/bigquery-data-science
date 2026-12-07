> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb)

# Unstructured Feature Store & Point-in-Time Embeddings — BigQuery AI + BigQuery ML + BigQuery MLOps

Combining unstructured text signals (support tickets, call notes, or document extracts) with behavioral telemetry is one of the highest-leverage upgrades for tabular classifiers, yet temporal joins over unstructured features break in two silent ways in BigQuery:

1. **The `ARRAY<FLOAT64>` + `ignore_feature_nulls => TRUE` silent wipe:** BigQuery `ARRAY` columns cannot store `NULL` — missing entries are empty arrays (`[]`). Putting `AI.EMBED` vectors and sparse tabular updates in a single unified feature history table causes `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` to carry forward scalar columns while **silently overwriting earlier `768`-dim embeddings with `[]`** on every subsequent non-text row.
2. **Post-cutoff text leakage:** Joining each entity's latest support note without a per-row cutoff pulls post-decision offboarding or cancellation-confirmation tickets into training and offline evaluation, inflating offline metrics while causing production accuracy to drop once only pre-cutoff notes exist.

This workflow proves both failure modes and their clean SQL architecture end-to-end on a self-contained deterministic B2B subscription account-escalation dataset (`1,400` accounts across `6` months, staggered per-account renewal cutoffs, zero random draws):

1. **Dataset setup (`workflow_ufs_*` in `bq_ml`):** Build sparse tabular telemetry (`workflow_ufs_tabular_history`), timestamped pre-cutoff and post-cutoff support notes (`workflow_ufs_text_history`, with disjoint train/eval phrasing pools and cold-start accounts having zero prior tickets), and deterministic `FARM_FINGERPRINT` `80/20` labels (`workflow_ufs_labels`).
2. **Step 1 — Unstructured featurization (`bigquery-ai`):** Embed every timestamped support note with built-in GA `AI.EMBED(..., model => 'embeddinggemma-300m', task_type => 'CLASSIFICATION')` (`768`-dim `ARRAY<FLOAT64>`, zero connection, zero token billing) and extract typed escalation signals (`severity_score`, `mentions_cancellation_risk`, `topic`) on deduplicated unique notes via `AI.GENERATE(..., endpoint => 'gemini-3.8-flash', output_schema => ...)`.
3. **Step 2 — Live proof of the `ARRAY<FLOAT64>` + `ignore_feature_nulls` gotcha and two-table point-in-time assembly (`bigquery-mlops`):** Prove the silent `[]` wipe on a unified sparse table, resolve it by querying `workflow_ufs_tabular_history` and `workflow_ufs_text_features` separately with `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` and `LEFT JOIN`ing both onto `workflow_ufs_labels`, and build a leaky latest-row control arm (Arm A) for comparison.
4. **Step 3 — 4-arm controlled ablation (`bigquery-ml` — `BOOSTED_TREE_CLASSIFIER`, `xgboost_version = '2.1'`):** Project the retrieved `768`-dim `ARRAY<FLOAT64>` embeddings into semantic cosine similarities (`ML.DISTANCE`), train three classifiers concurrently on the identical `FARM_FINGERPRINT` split (`Tabular Only`, `Arm A Leaky`, `Arm B Honest`), and audit four evaluation scenarios with cache-disabled `ML.EVALUATE` and model-free `ML.METRICS`.
5. **Step 4 — Batch serving parity (`ML.FEATURES_AT_TIME` + `ML.PREDICT`), feature synergy, and `gen_ai_stats` audit:** Verify bit-identical offline/online parity against the exact same two feature tables, inspect `ML.FEATURE_IMPORTANCE` across tabular, embedding, and LLM-extracted groups, and audit live `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (`WHERE statement_type != 'SCRIPT'`).

**Models used:** `models/boosted_tree_classifier` (`BOOSTED_TREE_CLASSIFIER`)
**Functions used:** `functions/feature_store` (`ML.ENTITY_FEATURES_AT_TIME`) | `functions/feature_store` (`ML.FEATURES_AT_TIME`) | `ML.EVALUATE` | `ML.PREDICT` | `ML.FEATURE_IMPORTANCE` | `ML.DISTANCE` | `functions/evaluation` (`ML.METRICS`) | `bigquery-ai/functions/ai_embed` (`AI.EMBED`) | `bigquery-ai/functions/ai_generate` (`AI.GENERATE`)

**Related workflows and guides:** `workflows/feature_store` (`Feature Store Workflow`) (3-arm tabular point-in-time skew audit) | `functions/feature_store` (`Point-in-Time Feature Retrieval`) (dense, sparse, and EAV `ignore_feature_nulls` mechanics) | `workflows/embeddings_classification` (`Embeddings As Features For Hierarchical Classification`) (direct `ARRAY<FLOAT64>` classification vs. `VECTOR_SEARCH`) | `workflows/mlops_monitoring_finops` (`Model-Free Production Monitoring & FinOps`) (model-free `ML.METRICS` and `gen_ai_stats` governance)

**Data:** Self-contained deterministic B2B subscription account-escalation tables generated in `bq_ml` via `FARM_FINGERPRINT` hashing (`1,400` accounts across `6` months, `7,000` sparse tabular rows, `2,732` timestamped support notes, staggered per-account cutoffs).

**Launch stage:** `BOOSTED_TREE_CLASSIFIER`, `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`, `ML.EVALUATE`, `ML.PREDICT`, `ML.FEATURE_IMPORTANCE`, `ML.DISTANCE`, `AI.EMBED` (`embeddinggemma-300m`), `AI.GENERATE` (`gemini-3.8-flash`), and `INFORMATION_SCHEMA.JOBS.gen_ai_stats` are GA; `ML.METRICS` is in Preview.

**References:** `RESOURCES.md` (Full reference) | `setup` (Setup guide) | [Feature Store & Temporal Joins guide](https://github.com/statmike/bigquery-data-science/blob/main/skills/bigquery-mlops/reference/feature-store-and-temporal-joins.md)

---
## Setup

Set your project and location, authenticate, and ensure the shared `bq_ml` dataset exists. No Cloud resource connection is required — `AI.EMBED` (`embeddinggemma-300m`), `AI.GENERATE` (text), `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`, `CREATE MODEL`, `ML.EVALUATE`, `ML.METRICS`, and `ML.PREDICT` all run natively inside BigQuery on end-user credentials.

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
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from google.cloud import bigquery
from sklearn.metrics import average_precision_score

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

# Disable query cache for training, evaluation, and parity queries
NO_CACHE = bigquery.QueryJobConfig(use_query_cache=False)

# Configurable list-price assumptions for Step 4 FinOps audit
FLASH_INPUT_USD_PER_1M = 0.75
FLASH_OUTPUT_USD_PER_1M = 3.75
BQ_USD_PER_TIB = 6.25
BYTES_PER_TIB = float(1024 ** 4)

job_ledger = {}
timing_ledger = {}
```

---
## Dataset — Deterministic B2B account telemetry and support history

To make every temporal join, cold-start edge case, and leakage audit 100% reproducible across runs and projects, we generate a self-contained `1,400`-account B2B subscription dataset across `6` months using `FARM_FINGERPRINT` hashing (zero `RAND()` calls):

- **`workflow_ufs_labels` (`entity_id`, `time`, `will_churn`, `is_eval`):** Each account receives a staggered renewal-horizon cutoff `time` between `2025-10-01` and `2025-11-30` and a deterministic `80/20` hash split (`MOD(ABS(FARM_FINGERPRINT(entity_id)), 10) >= 8`). True churn risk combines two independent latent signals — operational/billing health (`tab_risk`) and relationship/escalation risk expressed only in support notes (`txt_risk`) — so neither modality alone tells the full story.
- **`workflow_ufs_tabular_history`:** Sparse account telemetry where usage rows (`active_seats`, `usage_change_30d`, `tenure_months`) and billing/latency rows (`payment_retries_30d`, `api_p95_latency_ms`) arrive at distinct timestamps with `NULL` in unpopulated columns, requiring `ignore_feature_nulls => TRUE`.
- **`workflow_ufs_text_history`:** Timestamped support notes containing:
  - **Pre-cutoff tickets** (`1` to `69` days before `time`) carrying genuine early-warning signal (unresolved outages, billing disputes, competitor evaluations, compliance blockers vs. routine how-to and seat-expansion requests). Approximately `14%`–`16%` of accounts have **zero pre-cutoff tickets** (cold-start) so `LEFT JOIN` preservation is genuinely exercised.
  - **Disjoint train and evaluation phrasing pools:** Evaluation accounts draw strictly from unseen support-note phrasings (`30` held-out note variants never present in training) so downstream lift measures true semantic generalization rather than string memorization.
  - **Post-cutoff tickets** (`5` to `20` days after `time`): offboarding and cancellation confirmations for churned accounts alongside signed-renewal notes for retained accounts. These events have not happened at prediction time `time` — they must leak into Arm A and be excluded by `ML.ENTITY_FEATURES_AT_TIME` in Arm B.

```python
TICKET_TEMPLATES = [
    # Pre-cutoff HIGH escalation risk (train pool: 0..15)
    ('high_train', 0, 'Third production API outage this month during nightly data sync; engineering director requested an SLA review and is evaluating whether to renew.'),
    ('high_train', 1, 'Finance disputed duplicate overage charges on two consecutive invoices and placed a hold on our upcoming contract renewal.'),
    ('high_train', 2, 'Procurement requested full schema export documentation because our team is running a parallel proof of concept with an alternative vendor.'),
    ('high_train', 3, 'SSO role-mapping bug has remained unresolved for six weeks; security team refuses to approve renewal without a fix.'),
    ('high_train', 4, 'VP of Operations escalated stalled adoption across three departments and asked for contract termination terms.'),
    ('high_train', 5, 'Repeated query timeouts during month-end close forced analysts back to manual spreadsheets; leadership is reconsidering the platform.'),
    ('high_train', 6, 'Invoice pricing jumped 28 percent without prior notice; controller asked us to compare competing subscription quotes.'),
    ('high_train', 7, 'Critical webhook delivery failure dropped customer alerts for 18 hours with no root-cause report; renewal is at risk.'),
    ('high_train', 8, 'Executive sponsor left the company and incoming leadership is auditing whether to consolidate onto a rival suite.'),
    ('high_train', 9, 'Persistent data-pipeline connector errors have blocked reporting for ten days; account owner requested an escalation call.'),
    ('high_train', 10, 'Compliance audit flagged missing audit-log retention controls; legal cannot sign the annual extension unless addressed.'),
    ('high_train', 11, 'Support response times missed our enterprise SLA three times in a row; team is drafting a vendor replacement shortlist.'),
    ('high_train', 12, 'Unexpected seat-tier overage bill triggered a budget freeze; finance wants a downgrade or non-renewal option.'),
    ('high_train', 13, 'Dashboards failed to load during our board presentation due to regional latency; CTO asked for cancellation notice dates.'),
    ('high_train', 14, 'Permission regression exposed restricted staging metrics to contractors; incident team escalated and paused expansion.'),
    ('high_train', 15, 'Data backfill job has been stuck in queue for four days; engineering lead says they will migrate off if reliability does not improve.'),
    # Pre-cutoff HIGH escalation risk (eval pool: 0..7, strictly unseen in training)
    ('high_eval', 0, 'Production ingestion stalled twice this week during peak trading hours; operations head asked for non-renewal deadline details.'),
    ('high_eval', 1, 'Accounting flagged recurring billing discrepancies across three cost centers and withheld sign-off on next year renewal.'),
    ('high_eval', 2, 'Architecture team asked for bulk historical archive procedures while benchmarking a competing cloud platform.'),
    ('high_eval', 3, 'Unresolved authentication lockouts have disrupted daily workflows for two weeks; management is questioning continued subscription.'),
    ('high_eval', 4, 'Severe latency spikes broke automated customer notifications overnight; leadership demanded an immediate executive review.'),
    ('high_eval', 5, 'Security compliance review stalled because requested encryption controls remain missing ahead of our renewal date.'),
    ('high_eval', 6, 'Multiple priority-one defects remain open from last quarter; director noted budget may shift to an alternative tool.'),
    ('high_eval', 7, 'Unexpected renewal uplift and unresolved connector outages prompted finance to request early exit clauses.'),

    # Pre-cutoff MODERATE / AMBIGUOUS friction (train pool: 0..9)
    ('mid_train', 0, 'Experienced a brief 15-minute dashboard slowdown this morning; appears recovered now, just logging for visibility.'),
    ('mid_train', 1, 'One scheduled CSV export failed due to a schema change on our side; can support confirm the retry window.'),
    ('mid_train', 2, 'Corporate credit card expired yesterday causing a billing retry; updated payment method is now in the portal.'),
    ('mid_train', 3, 'Two analysts reported minor formatting glitches when downloading PDF summaries; workaround works for now.'),
    ('mid_train', 4, 'Checking on timeline for the custom alert filter feature requested last quarter; team still uses manual tags.'),
    ('mid_train', 5, 'Need help adjusting rate-limit settings after a one-time historical import triggered throttling warnings.'),
    ('mid_train', 6, 'Invoice PDF was missing our updated purchase order number; please reissue so accounts payable can process it.'),
    ('mid_train', 7, 'Staging environment sync lagged by 40 minutes after maintenance window; production workspace looks normal.'),
    ('mid_train', 8, 'Question about prorated seat counts after a small team reorganization this quarter.'),
    ('mid_train', 9, 'Intermittent chart filter reset observed on one browser version; team switched browsers as a temporary fix.'),
    # Pre-cutoff MODERATE / AMBIGUOUS friction (eval pool: 0..5)
    ('mid_eval', 0, 'Saw a short API latency bump around noon UTC; service stabilized quickly, wanted to check status logs.'),
    ('mid_eval', 1, 'Billing department asked for an itemized breakdown of last month storage usage before approving the routine payment.'),
    ('mid_eval', 2, 'Scheduled nightly sync retried twice before succeeding; looking for tips to optimize our batch size.'),
    ('mid_eval', 3, 'Minor permissions confusion when adding a new contractor role; resolved after reviewing docs, confirming best practice.'),
    ('mid_eval', 4, 'Asking whether dark-mode export templates are on the roadmap for next quarter.'),
    ('mid_eval', 5, 'Payment gateway declined our old virtual card; finance uploaded the replacement card and asked to rerun the charge.'),

    # Pre-cutoff LOW / ROUTINE / EXPANSION (train pool: 0..15)
    ('low_train', 0, 'New regional analysts are starting Monday; please provision 15 additional standard seats in our workspace.'),
    ('low_train', 1, 'Can you share documentation on setting up automated weekly digest emails for department managers.'),
    ('low_train', 2, 'Team completed Q3 rollout ahead of schedule and would like training guides for newly onboarded power users.'),
    ('low_train', 3, 'Looking for webhook payload examples so our engineering team can wire workspace alerts into our internal portal.'),
    ('low_train', 4, 'How do we configure custom fiscal calendar quarters in the executive summary dashboard.'),
    ('low_train', 5, 'Our marketing group wants to adopt the platform next month; can we review volume pricing for 40 more seats.'),
    ('low_train', 6, 'Quick question on best practices for organizing shared SQL templates across five regional teams.'),
    ('low_train', 7, 'Requesting a sandbox workspace so our analytics team can test two new reporting workflows before production launch.'),
    ('low_train', 8, 'Please send the latest SOC 2 summary report for our annual vendor records update; everything is running smoothly.'),
    ('low_train', 9, 'Can we schedule an enablement workshop next month to help product managers build self-service charts.'),
    ('low_train', 10, 'How do we grant read-only viewer access to external board observers without consuming full editor seats.'),
    ('low_train', 11, 'Great performance on the recent connector release; asking if incremental sync is available for our second warehouse.'),
    ('low_train', 12, 'Please update our primary billing contact email address after an internal team promotion.'),
    ('low_train', 13, 'Looking for syntax examples to schedule a daily summary query and route outputs to a shared channel.'),
    ('low_train', 14, 'Expanding usage to our EMEA branch next quarter and want guidance on multi-region workspace setup.'),
    ('low_train', 15, 'How do we bookmark frequently used metrics views for our weekly leadership standup.'),
    # Pre-cutoff LOW / ROUTINE / EXPANSION (eval pool: 0..7)
    ('low_eval', 0, 'Onboarding 12 new finance analysts next week; please add seats and enable standard dashboard templates.'),
    ('low_eval', 1, 'Could you point us to the guide for sharing parameterized reports across multiple business units.'),
    ('low_eval', 2, 'Analytics adoption hit 95 percent this quarter; requesting an advanced workshop for our power users.'),
    ('low_eval', 3, 'Need example JSON config to connect workspace notifications to our internal engineering status channel.'),
    ('low_eval', 4, 'Asking how to organize role-based folders cleanly as we roll out access to two additional teams.'),
    ('low_eval', 5, 'Requesting a quote to upgrade our workspace tier ahead of our planned Q1 expansion.'),
    ('low_eval', 6, 'Quick how-to question on setting default date-range filters for executive metric cards.'),
    ('low_eval', 7, 'Routine annual vendor questionnaire attached; team is very satisfied with workspace uptime and speed.'),

    # Post-cutoff OFFBOARDING / CANCELLATION CONFIRMATIONS (train: 0..5, eval: 0..3) — future events after label time
    ('post_churn_train', 0, 'Formal non-renewal notice submitted; please terminate our subscription at billing cycle end and confirm final data export.'),
    ('post_churn_train', 1, 'Account cancellation processed; requesting API key revocation and written confirmation of workspace deletion.'),
    ('post_churn_train', 2, 'Offboarding checklist complete: we have migrated all pipelines off the platform and are closing our subscription.'),
    ('post_churn_train', 3, 'Confirming subscription termination effective this week; please stop auto-billing and issue the final closing invoice.'),
    ('post_churn_train', 4, 'Following up on our signed cancellation form to verify all user accounts have been deprovisioned.'),
    ('post_churn_train', 5, 'Completed migration to our new vendor; please archive our workspace and cancel recurring charges.'),
    ('post_churn_eval', 0, 'Subscription cancellation confirmed by procurement; requesting final archive download and account closure.'),
    ('post_churn_eval', 1, 'Please disable auto-renewal immediately and confirm full workspace termination per our cancellation notice.'),
    ('post_churn_eval', 2, 'Final offboarding step: confirm all scheduled jobs are stopped and close our enterprise billing account.'),
    ('post_churn_eval', 3, 'Our contract has ended without renewal; please send confirmation that data retention purge is scheduled.'),

    # Post-cutoff RENEWAL SIGNED CONFIRMATIONS (train: 0..5, eval: 0..3) — future events after label time
    ('post_retain_train', 0, 'Annual renewal agreement countersigned; please activate our new 12-month term and add 20 seats.'),
    ('post_retain_train', 1, 'Thank you for processing our multi-year renewal; scheduling our Q1 kickoff planning call.'),
    ('post_retain_train', 2, 'Renewal purchase order approved and paid; ready to roll out the expanded enterprise license.'),
    ('post_retain_train', 3, 'Contract extension finalized for next year; please apply our updated annual seat allocation.'),
    ('post_retain_train', 4, 'Signed renewal order form attached; looking forward to launching the new analytics modules next quarter.'),
    ('post_retain_train', 5, 'Confirming receipt of our renewed annual invoice; workspace seats are now active for the new term.'),
    ('post_retain_eval', 0, 'Countersigned annual renewal received; please unlock the additional enterprise seats for our new contract year.'),
    ('post_retain_eval', 1, 'Renewal finalized without issues; team is scheduling onboarding for our newly funded business unit.'),
    ('post_retain_eval', 2, 'Thank you for completing our contract renewal; confirming next year billing schedule is active.'),
    ('post_retain_eval', 3, 'New 12-month subscription term is live; requesting enablement dates for the expanded team.'),
]

tpl_df = pd.DataFrame(TICKET_TEMPLATES, columns=['pool', 'idx', 'ticket_text'])
client.load_table_from_dataframe(
    tpl_df,
    f'{PROJECT_ID}.{DATASET_ID}.workflow_ufs_templates',
    job_config=bigquery.LoadJobConfig(write_disposition='WRITE_TRUNCATE'),
).result()

# 1. Deterministic 1,400 accounts + staggered renewal cutoffs + labels
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw` AS
WITH base AS (
  SELECT
    FORMAT('acct_%04d', n) AS entity_id,
    TIMESTAMP_ADD(
      TIMESTAMP '2025-10-01 12:00:00 UTC',
      INTERVAL MOD(ABS(FARM_FINGERPRINT(CONCAT('cut_', CAST(n AS STRING)))), 60) DAY
    ) AS time,
    MOD(ABS(FARM_FINGERPRINT(FORMAT('acct_%04d', n))), 10) >= 8 AS is_eval,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_tab_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_tab,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_txt_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_txt,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_eps_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_eps,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_cs_',  CAST(n AS STRING)))), 10000) / 10000.0 AS u_coldstart,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_post_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_post,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_t1_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_t1,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_t2_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_t2,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_n1_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_n1,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_n2_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_n2,
    MOD(ABS(FARM_FINGERPRINT(CONCAT('u_n3_', CAST(n AS STRING)))), 10000) / 10000.0 AS u_n3,
    n
  FROM UNNEST(GENERATE_ARRAY(1, 1400)) AS n
),
scored AS (
  SELECT
    *,
    (u_tab - 0.5) * 2.0 AS tab_risk,
    (u_txt - 0.5) * 2.0 AS txt_risk,
    u_coldstart < 0.14 AS is_cold_start
  FROM base
)
SELECT
  *,
  u_eps < (
    1.0 / (1.0 + EXP(-(
      -0.95
      + 2.15 * tab_risk
      + IF(is_cold_start, 0.0, 2.95 * txt_risk)
    )))
  ) AS will_churn
FROM scored
''', job_config=NO_CACHE).result()

client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` AS
SELECT entity_id, time, will_churn, is_eval
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw`
''', job_config=NO_CACHE).result()

# 2. Sparse tabular telemetry history (usage rows leave billing/latency NULL and vice versa)
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history` AS
WITH events AS (
  SELECT
    entity_id,
    TIMESTAMP_SUB(time, INTERVAL 45 DAY) AS feature_timestamp,
    CAST(ROUND(GREATEST(5, 85 - 32 * tab_risk + (u_n1 - 0.5) * 32)) AS INT64) AS active_seats,
    ROUND(-0.02 - 0.18 * tab_risk + (u_n2 - 0.5) * 0.18, 4) AS usage_change_30d,
    CAST(ROUND(GREATEST(2, 24 - 11 * tab_risk + (u_n3 - 0.5) * 16)) AS INT64) AS tenure_months,
    CAST(NULL AS INT64) AS payment_retries_30d,
    CAST(NULL AS FLOAT64) AS api_p95_latency_ms
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw`

  UNION ALL

  SELECT
    entity_id,
    TIMESTAMP_SUB(time, INTERVAL 26 DAY) AS feature_timestamp,
    CAST(NULL AS INT64), CAST(NULL AS FLOAT64), CAST(NULL AS INT64),
    CAST(GREATEST(0, ROUND(0.4 + 2.2 * GREATEST(tab_risk, 0) + (u_n1 - 0.4) * 1.1)) AS INT64) AS payment_retries_30d,
    ROUND(GREATEST(80, 210 + 115 * tab_risk + (u_n2 - 0.5) * 110), 1) AS api_p95_latency_ms
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw`

  UNION ALL

  SELECT
    entity_id,
    TIMESTAMP_SUB(time, INTERVAL 7 + MOD(n, 9) DAY) AS feature_timestamp,
    CAST(ROUND(GREATEST(3, 82 - 36 * tab_risk + (u_n2 - 0.5) * 28)) AS INT64) AS active_seats,
    ROUND(-0.03 - 0.26 * tab_risk + (u_n1 - 0.5) * 0.20, 4) AS usage_change_30d,
    CAST(ROUND(GREATEST(3, 25 - 11 * tab_risk + (u_n3 - 0.5) * 16)) AS INT64) AS tenure_months,
    CAST(NULL AS INT64), CAST(NULL AS FLOAT64)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw`

  UNION ALL

  SELECT
    entity_id,
    TIMESTAMP_SUB(time, INTERVAL 2 + MOD(n, 5) DAY) AS feature_timestamp,
    CAST(NULL AS INT64), CAST(NULL AS FLOAT64), CAST(NULL AS INT64),
    CAST(GREATEST(0, ROUND(0.3 + 2.6 * GREATEST(tab_risk, 0) + (u_n3 - 0.45) * 1.1)) AS INT64) AS payment_retries_30d,
    ROUND(GREATEST(80, 220 + 125 * tab_risk + (u_n1 - 0.5) * 120), 1) AS api_p95_latency_ms
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw`

  UNION ALL

  SELECT
    entity_id,
    TIMESTAMP_ADD(time, INTERVAL 10 + MOD(n, 9) DAY) AS feature_timestamp,
    CAST(ROUND(GREATEST(3, 80 - 34 * tab_risk - IF(will_churn, 10, 0) + (u_n1 - 0.5) * 30)) AS INT64) AS active_seats,
    ROUND(-0.02 - 0.24 * tab_risk - IF(will_churn, 0.12, -0.04) + (u_n2 - 0.5) * 0.20, 4) AS usage_change_30d,
    CAST(ROUND(GREATEST(4, 26 - 11 * tab_risk + (u_n3 - 0.5) * 16)) AS INT64) AS tenure_months,
    CAST(NULL AS INT64), CAST(NULL AS FLOAT64)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw`
)
SELECT
  entity_id,
  feature_timestamp,
  MAX(active_seats) AS active_seats,
  MAX(usage_change_30d) AS usage_change_30d,
  MAX(tenure_months) AS tenure_months,
  MAX(payment_retries_30d) AS payment_retries_30d,
  MAX(api_p95_latency_ms) AS api_p95_latency_ms
FROM events
GROUP BY entity_id, feature_timestamp
''', job_config=NO_CACHE).result()

# 3. Timestamped support note history (pre-cutoff + post-cutoff offboarding/renewal notes)
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history` AS
WITH pre_tickets AS (
  SELECT
    a.entity_id,
    TIMESTAMP_SUB(a.time, INTERVAL 42 + MOD(a.n * 7, 28) DAY) AS feature_timestamp,
    CASE
      WHEN a.txt_risk + (a.u_t1 - 0.5) * 0.30 > 0.25 THEN IF(a.is_eval, 'high_eval', 'high_train')
      WHEN a.txt_risk + (a.u_t1 - 0.5) * 0.30 > -0.20 THEN IF(a.is_eval, 'mid_eval', 'mid_train')
      ELSE IF(a.is_eval, 'low_eval', 'low_train')
    END AS pool,
    ABS(FARM_FINGERPRINT(CONCAT(a.entity_id, '_pre1'))) AS h_idx
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw` AS a
  WHERE NOT a.is_cold_start AND MOD(a.n, 2) = 0

  UNION ALL

  SELECT
    a.entity_id,
    TIMESTAMP_SUB(
      a.time,
      INTERVAL IF(MOD(a.n, 7) = 0, 1, 7 + MOD(a.n * 11, 20)) DAY
    ) AS feature_timestamp,
    CASE
      WHEN a.txt_risk + (a.u_t2 - 0.5) * 0.25 > 0.20 THEN IF(a.is_eval, 'high_eval', 'high_train')
      WHEN a.txt_risk + (a.u_t2 - 0.5) * 0.25 > -0.25 THEN IF(a.is_eval, 'mid_eval', 'mid_train')
      ELSE IF(a.is_eval, 'low_eval', 'low_train')
    END AS pool,
    ABS(FARM_FINGERPRINT(CONCAT(a.entity_id, '_pre2'))) AS h_idx
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw` AS a
  WHERE NOT a.is_cold_start
),
post_tickets AS (
  SELECT
    a.entity_id,
    TIMESTAMP_ADD(a.time, INTERVAL 5 + MOD(a.n * 5, 16) DAY) AS feature_timestamp,
    IF(a.is_eval, 'post_churn_eval', 'post_churn_train') AS pool,
    ABS(FARM_FINGERPRINT(CONCAT(a.entity_id, '_post'))) AS h_idx
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw` AS a
  WHERE a.will_churn AND a.u_post < 0.82

  UNION ALL

  SELECT
    a.entity_id,
    TIMESTAMP_ADD(a.time, INTERVAL 5 + MOD(a.n * 5, 16) DAY) AS feature_timestamp,
    IF(a.is_eval, 'post_retain_eval', 'post_retain_train') AS pool,
    ABS(FARM_FINGERPRINT(CONCAT(a.entity_id, '_post'))) AS h_idx
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_accounts_raw` AS a
  WHERE (NOT a.will_churn) AND a.u_post < 0.60
),
all_t AS (
  SELECT * FROM pre_tickets
  UNION ALL
  SELECT * FROM post_tickets
),
pool_sizes AS (
  SELECT pool, COUNT(*) AS pool_n
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_templates`
  GROUP BY pool
)
SELECT
  t.entity_id,
  t.feature_timestamp,
  CONCAT('tkt_', t.entity_id, '_', FORMAT_TIMESTAMP('%Y%m%d', t.feature_timestamp)) AS ticket_id,
  tpl.ticket_text
FROM all_t AS t
JOIN pool_sizes AS ps ON t.pool = ps.pool
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_templates` AS tpl
  ON t.pool = tpl.pool AND MOD(t.h_idx, ps.pool_n) = tpl.idx
QUALIFY ROW_NUMBER() OVER (PARTITION BY t.entity_id, t.feature_timestamp ORDER BY tpl.idx) = 1
''', job_config=NO_CACHE).result()

summary_df = client.query(f'''
SELECT
  (SELECT COUNT(*) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`) AS total_accounts,
  (SELECT COUNTIF(NOT is_eval) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`) AS train_accounts,
  (SELECT COUNTIF(is_eval) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`) AS eval_accounts,
  (SELECT COUNTIF(will_churn) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`) AS churn_accounts,
  (SELECT ROUND(AVG(IF(will_churn, 1.0, 0.0)), 4) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`) AS churn_rate,
  (SELECT COUNT(*) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history`) AS tabular_rows,
  (SELECT COUNT(*) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history`) AS ticket_rows,
  (SELECT COUNT(DISTINCT ticket_text) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history`) AS unique_ticket_texts,
  (SELECT COUNT(*) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` l
   WHERE NOT EXISTS (
     SELECT 1 FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history` t
     WHERE t.entity_id = l.entity_id AND t.feature_timestamp <= l.time
   )) AS cold_start_accounts,
  (SELECT COUNT(*) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history` t
   JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` l USING (entity_id)
   WHERE t.feature_timestamp > l.time) AS post_cutoff_tickets
''', job_config=NO_CACHE).to_dataframe()

# Confirm 0 exact ticket text overlap between train and eval accounts
overlap_n = int(client.query(f'''
WITH tr AS (
  SELECT DISTINCT t.ticket_text
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history` t
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` l USING (entity_id)
  WHERE NOT l.is_eval
),
ev AS (
  SELECT DISTINCT t.ticket_text
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history` t
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` l USING (entity_id)
  WHERE l.is_eval
)
SELECT COUNT(*) AS overlap_texts FROM tr INNER JOIN ev USING (ticket_text)
''', job_config=NO_CACHE).to_dataframe()['overlap_texts'].iloc[0])

print(f'Train/eval ticket text overlap: {overlap_n} exact strings (strictly unseen eval phrasing)')
display(summary_df)
```

---
## Step 1 — Unstructured featurization (`AI.EMBED` + `AI.GENERATE`)

Every support ticket carries two complementary forms of unstructured signal:
1. **Dense semantic geometry (`AI.EMBED` with `model => 'embeddinggemma-300m'`):** Embeds all timestamped notes into `768`-dimensional `ARRAY<FLOAT64>` vectors directly inside BigQuery on BigQuery slots alone (zero Vertex AI endpoint call, zero token billing, zero external connection). We also embed four domain-general concept anchors (`outage_risk`, `billing_cancel`, `competitor_eval`, `healthy_expansion`) with the identical model so Step 3 and Step 4 can project any `768`-dim embedding into cosine-similarity scores via `ML.DISTANCE`.
2. **Typed escalation fields (`AI.GENERATE` with `endpoint => 'gemini-3.8-flash'`):** Extracts `severity_score` (`1`–`5`), `mentions_cancellation_risk` (`BOOL`), and `topic` (`STRING`) using `output_schema` and `thinking_level: "LOW"`. Deduplicating identical ticket bodies (`SELECT DISTINCT ticket_text`) before calling `AI.GENERATE` is a practical BigQuery AI FinOps optimization that avoids paying repeated LLM tokens on recurring ticket templates while joining the typed outputs back onto every timestamped ticket event.

Both outputs land in one dedicated timestamped unstructured feature table, **`workflow_ufs_text_features`**, keyed by `(entity_id, feature_timestamp)`.

```python
# 1a. Embed every timestamped support note using built-in GA embeddinggemma-300m (zero token billing)
t0 = time.time()
embed_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_embedded` AS
SELECT
  entity_id,
  feature_timestamp,
  ticket_id,
  ticket_text,
  AI.EMBED(
    ticket_text,
    model => 'embeddinggemma-300m',
    task_type => 'CLASSIFICATION'
  ).result AS ticket_embedding
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history`
''', job_config=NO_CACHE)
embed_job.result()
embed_s = round(time.time() - t0, 2)
job_ledger['ai_embed_tickets'] = embed_job.job_id
timing_ledger['ai_embed_s'] = embed_s

# 1b. Extract typed escalation signals on deduplicated unique ticket bodies via gemini-3.8-flash
t1 = time.time()
gen_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_extracted_dedup` AS
WITH unique_notes AS (
  SELECT DISTINCT ticket_text
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_history`
),
raw_gen AS (
  SELECT
    ticket_text,
    AI.GENERATE(
      CONCAT(
        'Analyze this B2B SaaS support ticket and return structured risk signals. Ticket: ',
        ticket_text
      ),
      endpoint => 'gemini-3.8-flash',
      model_params => JSON '{{"generation_config": {{"thinking_config": {{"thinking_level": "LOW"}}, "temperature": 0.0}}}}',
      output_schema => 'severity_score INT64 OPTIONS(description="Integer 1 (routine/positive) to 5 (severe outage, cancellation, or offboarding)"), mentions_cancellation_risk BOOL OPTIONS(description="TRUE if ticket mentions cancellation, non-renewal, offboarding, termination, or competitor evaluation"), topic STRING OPTIONS(description="Exactly one of: outage, billing, competitor, security, offboarding, renewal, routine_howto, expansion")'
    ) AS g
  FROM unique_notes
)
SELECT
  ticket_text,
  g.severity_score,
  g.mentions_cancellation_risk,
  g.topic,
  g.status
FROM raw_gen
''', job_config=NO_CACHE)
gen_job.result()
gen_s = round(time.time() - t1, 2)
job_ledger['ai_generate_signals'] = gen_job.job_id
timing_ledger['ai_generate_s'] = gen_s

# 1c. Embed four fixed domain-general concept anchors with the same embeddinggemma-300m model
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_concept_anchors` AS
SELECT
  anchor_name,
  AI.EMBED(
    anchor_text,
    model => 'embeddinggemma-300m',
    task_type => 'CLASSIFICATION'
  ).result AS anchor_embedding
FROM UNNEST([
  STRUCT('outage_risk' AS anchor_name, 'Critical production API outage, recurring downtime, unresolved SLA failure, pipeline errors' AS anchor_text),
  STRUCT('billing_cancel', 'Billing overcharge dispute, non-renewal notice, subscription cancellation, offboarding, account termination'),
  STRUCT('competitor_eval', 'Evaluating alternative vendor, competing platform proof of concept, migrating workloads away'),
  STRUCT('healthy_expansion', 'Routine product how-to question, adding new user seats, workspace expansion, signed annual renewal')
])
''', job_config=NO_CACHE).result()

# 1d. Materialize the dedicated timestamped unstructured feature table
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features` AS
SELECT
  e.entity_id,
  e.feature_timestamp,
  e.ticket_embedding,
  g.severity_score,
  g.mentions_cancellation_risk,
  g.topic
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_embedded` AS e
INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_extracted_dedup` AS g
  USING (ticket_text)
''', job_config=NO_CACHE).result()

ext_summary = client.query(f'''
SELECT
  topic,
  COUNT(*) AS unique_notes,
  ROUND(AVG(severity_score), 2) AS avg_severity,
  COUNTIF(mentions_cancellation_risk) AS cancel_risk_notes,
  COUNTIF(status != '') AS api_errors
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_extracted_dedup`
GROUP BY topic
ORDER BY avg_severity DESC, unique_notes DESC
''', job_config=NO_CACHE).to_dataframe()

emb_check = client.query(f'''
SELECT
  COUNT(*) AS total_feature_rows,
  MIN(ARRAY_LENGTH(ticket_embedding)) AS min_dims,
  MAX(ARRAY_LENGTH(ticket_embedding)) AS max_dims
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`
''', job_config=NO_CACHE).to_dataframe().iloc[0]

print(
    f'AI.EMBED (embeddinggemma-300m): {int(emb_check["total_feature_rows"]):,} rows -> '
    f'{int(emb_check["min_dims"])}-dim ARRAY<FLOAT64> in {embed_s}s'
)
print(
    f'AI.GENERATE (gemini-3.8-flash): {int(ext_summary["unique_notes"].sum())} deduplicated notes '
    f'({int(ext_summary["api_errors"].sum())} errors) in {gen_s}s'
)
display(ext_summary)
```

```python
# Inspect representative pre-cutoff and post-cutoff tickets with their extracted signals
sample_notes = client.query(f'''
WITH distinct_notes AS (
  SELECT
    IF(e.feature_timestamp <= l.time, 'pre_cutoff', 'post_cutoff') AS timing_window,
    l.will_churn,
    g.topic,
    g.severity_score,
    g.mentions_cancellation_risk,
    LEFT(e.ticket_text, 105) AS ticket_excerpt,
    e.entity_id
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_embedded` AS e
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_extracted_dedup` AS g USING (ticket_text)
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` AS l USING (entity_id)
  QUALIFY ROW_NUMBER() OVER (PARTITION BY e.ticket_text ORDER BY e.entity_id) = 1
),
labeled_notes AS (
  SELECT
    timing_window,
    will_churn,
    topic,
    severity_score,
    mentions_cancellation_risk,
    ticket_excerpt
  FROM distinct_notes
  QUALIFY ROW_NUMBER() OVER (
    PARTITION BY timing_window, will_churn
    ORDER BY severity_score DESC, entity_id
  ) <= 2
)
SELECT * FROM labeled_notes
ORDER BY timing_window DESC, will_churn DESC, severity_score DESC
''', job_config=NO_CACHE).to_dataframe()

display(sample_notes)
```

**Step 1 takeaway (verified live):**
- Built-in `AI.EMBED` (`model => 'embeddinggemma-300m'`) vectorized all `2,732` timestamped support notes into `768`-dim `ARRAY<FLOAT64>` embeddings in `3.7s` on BigQuery slots alone (`0` billed AI tokens).
- Deduplicated `AI.GENERATE` (`endpoint => 'gemini-3.8-flash'`, `thinking_level = "LOW"`) extracted structured risk signals across all `84` unique ticket phrasings in `16.2s` with `0` API errors (`offboarding` averaged `5.00` severity, `competitor` `4.17`, `outage` `3.86`, `renewal` `3.17`, `security` `2.50`, `billing` `1.88`, `routine_howto` `1.19`, and `expansion` `1.00`).
- As shown in the sample rows above, post-cutoff offboarding confirmations immediately receive `severity_score = 5` and `mentions_cancellation_risk = True`, while post-cutoff signed renewals receive `severity_score = 1` — illustrating why strict point-in-time retrieval in Step 2 is mandatory.

---
## Step 2 — The `ARRAY<FLOAT64>` + `ignore_feature_nulls` gotcha and point-in-time assembly

A natural first instinct when combining tabular telemetry and text embeddings in a BigQuery feature store is to `UNION ALL` both event streams into **one sparse feature history table** (`workflow_ufs_unified_demo`) and retrieve point-in-time vectors with `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)`.

That pattern contains a subtle, silent trap:
- For **scalar columns** (`active_seats`, `severity_score`, `topic`), non-matching event rows store `NULL`, so `ignore_feature_nulls => TRUE` carries forward the most recent non-null value across timestamps.
- For **`ARRAY<FLOAT64>` embedding columns**, BigQuery does **not** allow `NULL` arrays — non-text rows store an **empty array (`ARRAY<FLOAT64>[]`)**, which BigQuery treats as a valid non-null value.
- Consequently, whenever an account's most recent event before `time` is a tabular telemetry row rather than a support ticket, `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` carries forward `severity_score` while **silently overwriting the earlier `768`-dim `ticket_embedding` with `[]`**.

**The clean fix:** Keep tabular telemetry (`workflow_ufs_tabular_history`) and unstructured text features (`workflow_ufs_text_features`) in **two separate feature tables**, call `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` on each independently, and `LEFT JOIN` both results onto `workflow_ufs_labels` on `(entity_id, feature_timestamp)`. The `LEFT JOIN` also preserves cold-start accounts that have zero prior tickets (which `ML.ENTITY_FEATURES_AT_TIME`'s inner-join semantics would otherwise drop).

```python
# Build a compact unified sparse feature table mixing tabular rows (ARRAY<FLOAT64>[]) and text rows (768-dim)
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_unified_demo` AS
SELECT
  entity_id,
  feature_timestamp,
  active_seats,
  usage_change_30d,
  tenure_months,
  payment_retries_30d,
  api_p95_latency_ms,
  CAST(NULL AS INT64) AS severity_score,
  CAST(NULL AS BOOL) AS mentions_cancellation_risk,
  CAST(NULL AS STRING) AS topic,
  ARRAY<FLOAT64>[] AS ticket_embedding
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history`

UNION ALL

SELECT
  entity_id,
  feature_timestamp,
  CAST(NULL AS INT64),
  CAST(NULL AS FLOAT64),
  CAST(NULL AS INT64),
  CAST(NULL AS INT64),
  CAST(NULL AS FLOAT64),
  severity_score,
  mentions_cancellation_risk,
  topic,
  ticket_embedding
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`
''', job_config=NO_CACHE).result()

# Compare 3 retrieval patterns head-to-head on all 1,400 labeled cutoffs
gotcha_df = client.query(f'''
WITH unified_pit AS (
  SELECT *
  FROM ML.ENTITY_FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_unified_demo`,
    (SELECT entity_id, time FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`),
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
pit_tab AS (
  SELECT *
  FROM ML.ENTITY_FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history`,
    (SELECT entity_id, time FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`),
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
pit_txt AS (
  SELECT *
  FROM ML.ENTITY_FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`,
    (SELECT entity_id, time FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`),
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
)
SELECT
  '1_Unified sparse table (broken)' AS retrieval_pattern,
  COUNT(*) AS returned_accounts,
  COUNTIF(active_seats IS NOT NULL) AS has_tabular,
  COUNTIF(severity_score IS NOT NULL) AS has_scalar_llm,
  COUNTIF(ARRAY_LENGTH(ticket_embedding) = 768) AS has_768d_embedding,
  COUNTIF(severity_score IS NOT NULL AND ARRAY_LENGTH(ticket_embedding) = 0) AS silently_wiped_embeddings
FROM unified_pit

UNION ALL

SELECT
  '2_Text table alone (INNER join drops cold-start)',
  COUNT(*),
  0,
  COUNTIF(severity_score IS NOT NULL),
  COUNTIF(ARRAY_LENGTH(ticket_embedding) = 768),
  COUNTIF(severity_score IS NOT NULL AND ARRAY_LENGTH(ticket_embedding) = 0)
FROM pit_txt

UNION ALL

SELECT
  '3_Two-table LEFT JOIN (fixed)',
  COUNT(*),
  COUNTIF(tab.active_seats IS NOT NULL),
  COUNTIF(txt.severity_score IS NOT NULL),
  COUNTIF(ARRAY_LENGTH(txt.ticket_embedding) = 768),
  COUNTIF(txt.severity_score IS NOT NULL AND ARRAY_LENGTH(txt.ticket_embedding) = 0)
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` AS l
LEFT JOIN pit_tab AS tab
  ON l.entity_id = tab.entity_id AND l.time = tab.feature_timestamp
LEFT JOIN pit_txt AS txt
  ON l.entity_id = txt.entity_id AND l.time = txt.feature_timestamp
ORDER BY retrieval_pattern
''', job_config=NO_CACHE).to_dataframe()

# Show concrete single-account side-by-side evidence where scalar carried forward while array was wiped
example_wipe = client.query(f'''
WITH unified_pit AS (
  SELECT entity_id, feature_timestamp, active_seats, severity_score, ARRAY_LENGTH(ticket_embedding) AS unified_emb_len
  FROM ML.ENTITY_FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_unified_demo`,
    (SELECT entity_id, time FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`),
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
pit_txt AS (
  SELECT entity_id, feature_timestamp, severity_score AS fixed_severity, ARRAY_LENGTH(ticket_embedding) AS two_table_emb_len
  FROM ML.ENTITY_FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`,
    (SELECT entity_id, time FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`),
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
)
SELECT
  u.entity_id,
  u.feature_timestamp AS cutoff_time,
  u.active_seats,
  u.severity_score,
  u.unified_emb_len,
  t.two_table_emb_len
FROM unified_pit AS u
JOIN pit_txt AS t USING (entity_id, feature_timestamp)
WHERE u.unified_emb_len = 0 AND t.two_table_emb_len = 768
ORDER BY u.entity_id
LIMIT 5
''', job_config=NO_CACHE).to_dataframe()

print('=== Aggregate Proof: Unified Sparse Table Wipe vs. Two-Table LEFT JOIN ===')
display(gotcha_df)
print('=== Sample Accounts Whose 768-dim Embedding Was Silently Wiped to [] ===')
display(example_wipe)
```

### Assembling Arm B (Honest Point-in-Time) vs. Arm A (Leaky Latest-Row)

With the two-table pattern verified, we materialize two modeling tables over the exact same `1,400` accounts and `FARM_FINGERPRINT` split:
- **`workflow_ufs_arm_b_honest`:** Joins `workflow_ufs_tabular_history` and `workflow_ufs_text_features` strictly as of each account's individual cutoff `time` via two `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` calls + `LEFT JOIN`.
- **`workflow_ufs_arm_a_leaky`:** Uses `ML.FEATURES_AT_TIME(..., time => TIMESTAMP '2026-01-01 00:00:00 UTC')` — equivalent to joining each account's latest snapshot across all available history with no per-row cutoff filter — allowing post-cutoff offboarding and renewal notes to leak into training and offline evaluation.

**Consuming `ARRAY<FLOAT64>` embeddings inside `BOOSTED_TREE_CLASSIFIER` with cold-start rows:**
Passing a raw `ARRAY<FLOAT64>` column containing empty cold-start arrays (`[]`) directly to `CREATE MODEL ... BOOSTED_TREE_CLASSIFIER` fails with `Column must have the same array length, while the minimum length is 0 and the maximum length is 768`, and expanding all `768` elements into XGBoost histogram columns adds several minutes of training overhead. Projecting the retrieved `768`-dim `ticket_embedding` via `1.0 - ML.DISTANCE(ticket_embedding, anchor_embedding, 'COSINE')` against the four domain concept anchors (and returning `NULL` whenever `ARRAY_LENGTH(ticket_embedding) = 0`) solves both issues at once:
- `workflow_ufs_text_features` keeps the full `768`-dim `ARRAY<FLOAT64>` vector as a reusable feature-store asset (ready for `VECTOR_SEARCH` or linear/DNN models).
- Cold-start accounts receive clean `NULL`s handled natively by XGBoost `2.1` missing-value splits rather than fabricated zero vectors.
- Training finishes fast and `ML.FEATURE_IMPORTANCE` exposes interpretable gain rankings per semantic axis.

```python
def cosine_projection_sql(col: str = 'txt.ticket_embedding') -> str:
    return f'''
      IF(ARRAY_LENGTH({col}) = 768,
         1.0 - ML.DISTANCE({col}, (SELECT anchor_embedding FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_concept_anchors` WHERE anchor_name = 'outage_risk'), 'COSINE'),
         CAST(NULL AS FLOAT64)) AS sim_outage_risk,
      IF(ARRAY_LENGTH({col}) = 768,
         1.0 - ML.DISTANCE({col}, (SELECT anchor_embedding FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_concept_anchors` WHERE anchor_name = 'billing_cancel'), 'COSINE'),
         CAST(NULL AS FLOAT64)) AS sim_billing_cancel,
      IF(ARRAY_LENGTH({col}) = 768,
         1.0 - ML.DISTANCE({col}, (SELECT anchor_embedding FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_concept_anchors` WHERE anchor_name = 'competitor_eval'), 'COSINE'),
         CAST(NULL AS FLOAT64)) AS sim_competitor_eval,
      IF(ARRAY_LENGTH({col}) = 768,
         1.0 - ML.DISTANCE({col}, (SELECT anchor_embedding FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_concept_anchors` WHERE anchor_name = 'healthy_expansion'), 'COSINE'),
         CAST(NULL AS FLOAT64)) AS sim_healthy_expansion
    '''

# Arm B: Honest two-table point-in-time join
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest` AS
WITH pit_tab AS (
  SELECT *
  FROM ML.ENTITY_FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history`,
    (SELECT entity_id, time FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`),
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
pit_txt AS (
  SELECT *
  FROM ML.ENTITY_FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`,
    (SELECT entity_id, time FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels`),
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
)
SELECT
  l.entity_id,
  l.time,
  l.is_eval,
  l.will_churn,
  tab.active_seats,
  tab.usage_change_30d,
  tab.tenure_months,
  tab.payment_retries_30d,
  tab.api_p95_latency_ms,
  (txt.entity_id IS NOT NULL) AS has_prior_ticket,
  txt.severity_score,
  txt.mentions_cancellation_risk,
  txt.topic,
  {cosine_projection_sql('txt.ticket_embedding')}
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` AS l
LEFT JOIN pit_tab AS tab
  ON l.entity_id = tab.entity_id AND l.time = tab.feature_timestamp
LEFT JOIN pit_txt AS txt
  ON l.entity_id = txt.entity_id AND l.time = txt.feature_timestamp
''', job_config=NO_CACHE).result()

# Arm A: Leaky latest-row join ignoring each account's label cutoff time
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_a_leaky` AS
WITH latest_tab AS (
  SELECT *
  FROM ML.FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history`,
    time => TIMESTAMP '2026-01-01 00:00:00 UTC',
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
latest_txt AS (
  SELECT *
  FROM ML.FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`,
    time => TIMESTAMP '2026-01-01 00:00:00 UTC',
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
)
SELECT
  l.entity_id,
  l.time,
  l.is_eval,
  l.will_churn,
  tab.active_seats,
  tab.usage_change_30d,
  tab.tenure_months,
  tab.payment_retries_30d,
  tab.api_p95_latency_ms,
  (txt.entity_id IS NOT NULL) AS has_prior_ticket,
  txt.severity_score,
  txt.mentions_cancellation_risk,
  txt.topic,
  {cosine_projection_sql('txt.ticket_embedding')}
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` AS l
LEFT JOIN latest_tab AS tab
  ON l.entity_id = tab.entity_id
LEFT JOIN latest_txt AS txt
  ON l.entity_id = txt.entity_id
''', job_config=NO_CACHE).result()

# Quantify the temporal leakage footprint across Arm A vs Arm B on the exact same 1,400 accounts
leak_diag = client.query(f'''
SELECT
  'Arm A (Leaky Latest-Row)' AS dataset_arm,
  COUNT(*) AS n_accounts,
  COUNTIF(topic = 'offboarding') AS offboarding_topic_rows,
  ROUND(AVG(IF(will_churn, severity_score, NULL)), 2) AS avg_sev_churned,
  ROUND(AVG(IF(NOT will_churn, severity_score, NULL)), 2) AS avg_sev_retained,
  ROUND(AVG(IF(will_churn, IF(mentions_cancellation_risk, 1.0, 0.0), NULL)), 4) AS cancel_flag_rate_churned,
  ROUND(AVG(IF(will_churn, sim_billing_cancel, NULL)) - AVG(IF(NOT will_churn, sim_billing_cancel, NULL)), 4) AS billing_sim_gap
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_a_leaky`

UNION ALL

SELECT
  'Arm B (Honest Point-in-Time)',
  COUNT(*),
  COUNTIF(topic = 'offboarding'),
  ROUND(AVG(IF(will_churn, severity_score, NULL)), 2),
  ROUND(AVG(IF(NOT will_churn, severity_score, NULL)), 2),
  ROUND(AVG(IF(will_churn, IF(mentions_cancellation_risk, 1.0, 0.0), NULL)), 4),
  ROUND(AVG(IF(will_churn, sim_billing_cancel, NULL)) - AVG(IF(NOT will_churn, sim_billing_cancel, NULL)), 4)
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest`
ORDER BY dataset_arm
''', job_config=NO_CACHE).to_dataframe()

display(leak_diag)
```

**Step 2 takeaway (verified live on all `1,400` accounts):**
- **Unified sparse table silent wipe:** With `ignore_feature_nulls => TRUE`, BigQuery carried forward scalar `severity_score` on all `1,177` accounts with prior tickets, yet **silently overwrote `1,002` of `1,177` (`85.1%`) `768`-dim `ARRAY<FLOAT64>` embeddings with `[]`**. Because `175` accounts happened to log a ticket after their last tabular row, the bug leaves just enough populated rows to slip past a casual `LIMIT 5` inspection.
- **Two-table `LEFT JOIN` fix:** Querying `workflow_ufs_tabular_history` and `workflow_ufs_text_features` with separate `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` calls and `LEFT JOIN`ing both onto `workflow_ufs_labels` restored all `1,177 / 1,177` (`100%`) valid `768`-dim embeddings (`0` silent wipes) while preserving all `223` cold-start accounts (`1,400` total — whereas the raw text-table `ML.ENTITY_FEATURES_AT_TIME` inner join dropped those `223` rows).
- **Post-cutoff leakage footprint:** Compared against honest point-in-time Arm B, leaky latest-row Arm A inflated `offboarding`-tagged accounts `7.8x` (`55` → `430`), widened the churned vs. retained mean severity gap (`3.60` vs. `1.94` → `4.78` vs. `1.32`), pushed churned cancellation-risk rate from `0.5697` to `0.9057`, and nearly doubled the `sim_billing_cancel` class gap (`0.0685` → `0.1276`).

---
## Step 3 — 4-arm controlled ablation (`BOOSTED_TREE_CLASSIFIER`, `xgboost_version = '2.1'`)

We train three `BOOSTED_TREE_CLASSIFIER` models concurrently on the exact same `FARM_FINGERPRINT` training split (`WHERE NOT is_eval`, `data_split_method = 'NO_SPLIT'`):
1. **`workflow_ufs_model_tabular`:** Honest point-in-time tabular telemetry only (`5` features).
2. **`workflow_ufs_model_arm_a_leaky`:** Leaky latest-row tabular + unstructured features (`12` features — trained with post-cutoff offboarding and renewal leakage).
3. **`workflow_ufs_model_arm_b_honest`:** Honest point-in-time tabular + unstructured features (`12` features — `5` tabular + `3` `AI.GENERATE` structured signals + `4` `AI.EMBED` cosine similarities).

We then evaluate **four arms** on the exact same held-out `is_eval` accounts (all unseen support-note phrasings) using cache-disabled `ML.EVALUATE` and model-free `ML.METRICS`:
1. `Tabular Only` (honest point-in-time baseline)
2. `Arm A Leaky (offline eval)` — evaluated on leaky features (what an unguarded model card reports)
3. `Arm A Leaky (prod PIT eval)` — the exact same leaky model scored on honest point-in-time production features
4. `Arm B Honest PIT (Unstructured + Tabular)` — trained and evaluated strictly point-in-time

```python
TAB_FEATURES = [
    'active_seats',
    'usage_change_30d',
    'tenure_months',
    'payment_retries_30d',
    'api_p95_latency_ms',
]
UNSTRUCT_LLM_FEATURES = [
    'severity_score',
    'mentions_cancellation_risk',
    'topic',
]
UNSTRUCT_EMB_FEATURES = [
    'sim_outage_risk',
    'sim_billing_cancel',
    'sim_competitor_eval',
    'sim_healthy_expansion',
]
ALL_FEATURES = TAB_FEATURES + UNSTRUCT_LLM_FEATURES + UNSTRUCT_EMB_FEATURES

TAB_SQL = ', '.join(TAB_FEATURES)
ALL_SQL = ', '.join(ALL_FEATURES)

train_specs = {
    'workflow_ufs_model_tabular': f'''
        CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_tabular`
        OPTIONS(
          model_type = 'BOOSTED_TREE_CLASSIFIER',
          xgboost_version = '2.1',
          input_label_cols = ['will_churn'],
          data_split_method = 'NO_SPLIT',
          max_iterations = 25,
          max_tree_depth = 4,
          learn_rate = 0.12,
          l2_reg = 2.0
        ) AS
        SELECT {TAB_SQL}, will_churn
        FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest`
        WHERE NOT is_eval
    ''',
    'workflow_ufs_model_arm_a_leaky': f'''
        CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_a_leaky`
        OPTIONS(
          model_type = 'BOOSTED_TREE_CLASSIFIER',
          xgboost_version = '2.1',
          input_label_cols = ['will_churn'],
          data_split_method = 'NO_SPLIT',
          max_iterations = 25,
          max_tree_depth = 4,
          learn_rate = 0.12,
          l2_reg = 2.0
        ) AS
        SELECT {ALL_SQL}, will_churn
        FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_a_leaky`
        WHERE NOT is_eval
    ''',
    'workflow_ufs_model_arm_b_honest': f'''
        CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_b_honest`
        OPTIONS(
          model_type = 'BOOSTED_TREE_CLASSIFIER',
          xgboost_version = '2.1',
          input_label_cols = ['will_churn'],
          data_split_method = 'NO_SPLIT',
          max_iterations = 25,
          max_tree_depth = 4,
          learn_rate = 0.12,
          l2_reg = 2.0
        ) AS
        SELECT {ALL_SQL}, will_churn
        FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest`
        WHERE NOT is_eval
    ''',
}

def _run_train(sql: str) -> float:
    t_local = time.time()
    client.query(sql, job_config=NO_CACHE).result()
    return round(time.time() - t_local, 2)

t_wall = time.time()
with ThreadPoolExecutor(max_workers=3) as pool:
    futures = {name: pool.submit(_run_train, sql) for name, sql in train_specs.items()}
    model_times = {name: fut.result() for name, fut in futures.items()}
wall_train_s = round(time.time() - t_wall, 2)
timing_ledger['train_3_models_wall_s'] = wall_train_s

train_summary_specs = [
    ('workflow_ufs_model_tabular', 'workflow_ufs_arm_b_honest', TAB_SQL, len(TAB_FEATURES)),
    ('workflow_ufs_model_arm_a_leaky', 'workflow_ufs_arm_a_leaky', ALL_SQL, len(ALL_FEATURES)),
    ('workflow_ufs_model_arm_b_honest', 'workflow_ufs_arm_b_honest', ALL_SQL, len(ALL_FEATURES)),
]
train_info_rows = []
for name, tbl, cols, n_feat in train_summary_specs:
    tr_ev = client.query(f'''
    SELECT ROUND(roc_auc, 4) AS train_roc_auc, ROUND(log_loss, 4) AS train_log_loss
    FROM ML.EVALUATE(
      MODEL `{PROJECT_ID}.{DATASET_ID}.{name}`,
      (SELECT {cols}, will_churn FROM `{PROJECT_ID}.{DATASET_ID}.{tbl}` WHERE NOT is_eval)
    )
    ''', job_config=NO_CACHE).to_dataframe().iloc[0]
    train_info_rows.append({
        'model': name,
        'n_features': n_feat,
        'train_roc_auc': float(tr_ev['train_roc_auc']),
        'train_log_loss': float(tr_ev['train_log_loss']),
        'elapsed_s': model_times[name],
    })

print(f'Trained all 3 BOOSTED_TREE_CLASSIFIER models concurrently in {wall_train_s}s wall time:')
display(pd.DataFrame(train_info_rows))
```

```python
arm_specs = [
    ('1_Tabular Only (Honest PIT)', 'workflow_ufs_model_tabular', 'workflow_ufs_arm_b_honest', TAB_SQL, 'pred_tabular'),
    ('2_Arm A Leaky (Offline Eval)', 'workflow_ufs_model_arm_a_leaky', 'workflow_ufs_arm_a_leaky', ALL_SQL, 'pred_arm_a_offline'),
    ('3_Arm A Leaky (Prod PIT Eval)', 'workflow_ufs_model_arm_a_leaky', 'workflow_ufs_arm_b_honest', ALL_SQL, 'pred_arm_a_prod'),
    ('4_Arm B Honest PIT (Unstruct + Tab)', 'workflow_ufs_model_arm_b_honest', 'workflow_ufs_arm_b_honest', ALL_SQL, 'pred_arm_b_honest'),
]

# Materialize all 4 arms' predictions on the identical eval accounts for ML.METRICS + PR-AUC
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_eval_preds` AS
WITH p_tab AS (
  SELECT entity_id, will_churn, predicted_will_churn AS pred_tabular,
         (SELECT p.prob FROM UNNEST(predicted_will_churn_probs) AS p WHERE p.label = TRUE) AS prob_tabular
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_tabular`,
    (SELECT entity_id, {TAB_SQL}, will_churn FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest` WHERE is_eval)
  )
),
p_a_off AS (
  SELECT entity_id, predicted_will_churn AS pred_arm_a_offline,
         (SELECT p.prob FROM UNNEST(predicted_will_churn_probs) AS p WHERE p.label = TRUE) AS prob_arm_a_offline
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_a_leaky`,
    (SELECT entity_id, {ALL_SQL} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_a_leaky` WHERE is_eval)
  )
),
p_a_prod AS (
  SELECT entity_id, predicted_will_churn AS pred_arm_a_prod,
         (SELECT p.prob FROM UNNEST(predicted_will_churn_probs) AS p WHERE p.label = TRUE) AS prob_arm_a_prod
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_a_leaky`,
    (SELECT entity_id, {ALL_SQL} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest` WHERE is_eval)
  )
),
p_b AS (
  SELECT entity_id, predicted_will_churn AS pred_arm_b_honest,
         (SELECT p.prob FROM UNNEST(predicted_will_churn_probs) AS p WHERE p.label = TRUE) AS prob_arm_b_honest
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_b_honest`,
    (SELECT entity_id, {ALL_SQL} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest` WHERE is_eval)
  )
)
SELECT
  t.entity_id,
  t.will_churn,
  t.pred_tabular, t.prob_tabular,
  ao.pred_arm_a_offline, ao.prob_arm_a_offline,
  ap.pred_arm_a_prod, ap.prob_arm_a_prod,
  b.pred_arm_b_honest, b.prob_arm_b_honest
FROM p_tab AS t
JOIN p_a_off AS ao USING (entity_id)
JOIN p_a_prod AS ap USING (entity_id)
JOIN p_b AS b USING (entity_id)
''', job_config=NO_CACHE).result()

eval_preds_df = client.query(f'SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_eval_preds`', job_config=NO_CACHE).to_dataframe()
y_true = eval_preds_df['will_churn'].astype(int).to_numpy()

ablation_rows = []
for label, mdl, tbl, cols, pred_col in arm_specs:
    prob_col = pred_col.replace('pred_', 'prob_')
    ev = client.query(f'''
    SELECT roc_auc, log_loss, f1_score, precision, recall, accuracy
    FROM ML.EVALUATE(
      MODEL `{PROJECT_ID}.{DATASET_ID}.{mdl}`,
      (SELECT {cols}, will_churn FROM `{PROJECT_ID}.{DATASET_ID}.{tbl}` WHERE is_eval)
    )
    ''', job_config=NO_CACHE).to_dataframe().iloc[0]

    # Model-free ML.METRICS verification on materialized BOOL predictions
    mm = client.query(f'''
    SELECT precision, recall, accuracy, f1_score
    FROM ML.METRICS(
      TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_eval_preds`,
      predicted_col => '{pred_col}',
      actual_col => 'will_churn',
      task_type => 'classification'
    )
    ''', job_config=NO_CACHE).to_dataframe().iloc[0]

    pr_auc = float(average_precision_score(y_true, eval_preds_df[prob_col].to_numpy()))
    f1_parity_diff = abs(float(ev['f1_score']) - float(mm['f1_score']))

    ablation_rows.append({
        'arm': label,
        'roc_auc': round(float(ev['roc_auc']), 4),
        'pr_auc': round(pr_auc, 4),
        'f1_score': round(float(ev['f1_score']), 4),
        'ml_metrics_f1': round(float(mm['f1_score']), 4),
        'precision': round(float(ev['precision']), 4),
        'recall': round(float(ev['recall']), 4),
        'accuracy': round(float(ev['accuracy']), 4),
        'log_loss': round(float(ev['log_loss']), 4),
        'f1_parity_diff': round(f1_parity_diff, 6),
    })

ablation_df = pd.DataFrame(ablation_rows)
print('=== 4-Arm Controlled Ablation (Holdout Unseen Ticket Phrasings, Query Cache Disabled) ===')
display(ablation_df[['arm', 'roc_auc', 'pr_auc', 'f1_score', 'ml_metrics_f1', 'precision', 'recall', 'accuracy', 'log_loss']])
print(f'Max |ML.EVALUATE f1 - ML.METRICS f1| across all 4 arms: {ablation_df["f1_parity_diff"].max():.6f}')

# Chart 1: 4-Arm Controlled Ablation Grouped Bar Chart (ROC-AUC, PR-AUC, F1)
fig, ax = plt.subplots(figsize=(12.0, 5.6), dpi=130)

arm_labels = [
    'Tabular Only\n(Honest PIT Baseline)',
    'Arm A Leaky\n(Offline Eval — Phantom)',
    'Arm A Leaky\n(Prod PIT Eval — Collapse)',
    'Arm B Honest PIT\n(Unstructured + Tabular)',
]
x = np.arange(len(arm_labels))
w = 0.25

roc_vals = ablation_df['roc_auc'].to_numpy()
pr_vals = ablation_df['pr_auc'].to_numpy()
f1_vals = ablation_df['f1_score'].to_numpy()

b1 = ax.bar(x - w, roc_vals, width=w, color='#1a73e8', label='ROC-AUC')
b2 = ax.bar(x,     pr_vals,  width=w, color='#188038', label='PR-AUC')
b3 = ax.bar(x + w, f1_vals,  width=w, color='#f29900', label='F1 Score (BOOL)')

for bars in (b1, b2, b3):
    for bar in bars:
        val = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + 0.015,
            f'{val:.3f}',
            ha='center',
            va='bottom',
            fontsize=8.4,
            fontweight='bold',
            color='#202124',
        )

# Subtle shaded background highlighting the leaky offline phantom bar vs production reality
ax.axvspan(0.55, 1.45, color='#fce8e6', alpha=0.45, zorder=0)
ax.axvspan(2.55, 3.45, color='#e6f4ea', alpha=0.45, zorder=0)

ax.text(1.0, 1.195, 'Phantom offline lift\n(post-cutoff leakage)', ha='center', va='top', fontsize=8.8, color='#a50e0e', fontweight='bold')
ax.text(3.0, 1.195, 'Best real production model\n(honest point-in-time)', ha='center', va='top', fontsize=8.8, color='#0d652d', fontweight='bold')

ax.set_xticks(x)
ax.set_xticklabels(arm_labels, fontsize=9.5)
ax.set_ylim(0, 1.24)
ax.set_yticks(np.arange(0.0, 1.01, 0.2))
ax.set_ylabel('Holdout Evaluation Metric (Higher Is Better)', fontsize=10)
ax.set_title('4-Arm Controlled Ablation: Real Unstructured Lift vs. Temporal Leakage Collapse', fontsize=12, fontweight='bold', pad=28)
ax.legend(frameon=False, loc='lower center', bbox_to_anchor=(0.5, 1.01), ncol=3, fontsize=9.4)

plt.tight_layout()
plt.show()
```

**Step 3 takeaway (verified live on `274` held-out accounts with strictly unseen support-note phrasings, query cache disabled):**
- **Exact `ML.EVALUATE` / `ML.METRICS` parity:** Across all four arms, materialized `BOOL` predictions scored by model-free `ML.METRICS` matched `ML.EVALUATE` with `0.000000` maximum absolute `F1` difference.
- **Genuine unstructured lift (`Arm B` vs. `Tabular Only`):** Adding point-in-time `AI.EMBED` cosine similarities and `AI.GENERATE` structured risk signals lifted `ROC-AUC` from `0.6670` to **`0.8318`** (`+0.1648`), `PR-AUC` from `0.5553` to **`0.7498`** (`+0.1945`), and `F1` from `0.4862` to **`0.6207`** (`+0.1345`), while cutting `log_loss` from `0.6170` to **`0.4815`** (`-22.0%`).
- **Phantom offline lift and production collapse (`Arm A`):** Offline evaluation on leaky latest-row features reported an illusory `ROC-AUC = 0.9766`, `PR-AUC = 0.9761`, `F1 = 0.9223`, and `log_loss = 0.1588`. Scored on the honest point-in-time features that production actually receives, the exact same model collapsed to `ROC-AUC = 0.7401` (`-0.2365`), `PR-AUC = 0.6614` (`-0.3147`), `F1 = 0.4626` (`-0.4597`, worse than `Tabular Only`'s `0.4862`), and `log_loss = 0.7469` — trailing honest **Arm B** by `-0.0917` `ROC-AUC`, `-0.0884` `PR-AUC`, and `-0.1581` `F1`.

---
## Step 4 — Serving parity (`ML.FEATURES_AT_TIME` + `ML.PREDICT`), feature synergy, and `gen_ai_stats` audit

The payoff of keeping `workflow_ufs_tabular_history` and `workflow_ufs_text_features` as the single source of truth is **zero training-serving skew**:
- **Training** queried per-account historical cutoffs with `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)`.
- **Batch serving** queries a shared timestamp across all accounts with `ML.FEATURES_AT_TIME(..., time => ..., ignore_feature_nulls => TRUE)` on the **exact same two tables** and passes the result straight into `ML.PREDICT`.

Below we:
1. Prove bit-identical offline/online parity (`max_abs_prob_diff = 0.0`) on the cohort of accounts sharing cutoff `2025-11-15 12:00:00 UTC`.
2. Score all upcoming-renewal active accounts (`time >= 2025-11-15 12:00:00 UTC`) at `2025-11-15 12:00:00 UTC` via `ML.FEATURES_AT_TIME` + `ML.PREDICT` to produce a prioritized pre-renewal retention outreach queue.
3. Inspect `ML.FEATURE_IMPORTANCE` on Arm B and audit this session's live `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (`WHERE statement_type != 'SCRIPT'`) for `embeddinggemma-300m` versus `gemini-3.8-flash`.

```python
PARITY_TIME = '2025-11-15 12:00:00 UTC'
SERVING_TIME = '2025-11-15 12:00:00 UTC'

# 1. Exact offline/online parity proof on accounts sharing cutoff PARITY_TIME
parity_df = client.query(f'''
WITH srv_tab AS (
  SELECT *
  FROM ML.FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history`,
    time => TIMESTAMP '{PARITY_TIME}',
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
srv_txt AS (
  SELECT *
  FROM ML.FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`,
    time => TIMESTAMP '{PARITY_TIME}',
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
srv_features AS (
  SELECT
    l.entity_id,
    tab.active_seats,
    tab.usage_change_30d,
    tab.tenure_months,
    tab.payment_retries_30d,
    tab.api_p95_latency_ms,
    txt.severity_score,
    txt.mentions_cancellation_risk,
    txt.topic,
    {cosine_projection_sql('txt.ticket_embedding')}
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` AS l
  LEFT JOIN srv_tab AS tab ON l.entity_id = tab.entity_id
  LEFT JOIN srv_txt AS txt ON l.entity_id = txt.entity_id
  WHERE l.time = TIMESTAMP '{PARITY_TIME}'
),
scored_serving AS (
  SELECT
    entity_id,
    (SELECT p.prob FROM UNNEST(predicted_will_churn_probs) AS p WHERE p.label = TRUE) AS p_serving
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_b_honest`,
    TABLE srv_features
  )
),
scored_training AS (
  SELECT
    entity_id,
    (SELECT p.prob FROM UNNEST(predicted_will_churn_probs) AS p WHERE p.label = TRUE) AS p_training
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_b_honest`,
    (
      SELECT entity_id, {ALL_SQL}
      FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_arm_b_honest`
      WHERE time = TIMESTAMP '{PARITY_TIME}'
    )
  )
)
SELECT
  COUNT(*) AS verified_accounts,
  ROUND(MAX(ABS(p_serving - p_training)), 8) AS max_abs_prob_diff,
  ROUND(AVG(p_serving), 4) AS mean_serving_prob,
  ROUND(AVG(p_training), 4) AS mean_training_prob
FROM scored_serving
INNER JOIN scored_training USING (entity_id)
''', job_config=NO_CACHE).to_dataframe()

# 2. Batch serving snapshot across upcoming-renewal active accounts using the exact same two feature tables
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_serving_scores` AS
WITH srv_tab AS (
  SELECT *
  FROM ML.FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_tabular_history`,
    time => TIMESTAMP '{SERVING_TIME}',
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
srv_txt AS (
  SELECT *
  FROM ML.FEATURES_AT_TIME(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_text_features`,
    time => TIMESTAMP '{SERVING_TIME}',
    num_rows => 1,
    ignore_feature_nulls => TRUE
  )
),
serving_input AS (
  SELECT
    l.entity_id,
    tab.active_seats,
    tab.usage_change_30d,
    tab.tenure_months,
    tab.payment_retries_30d,
    tab.api_p95_latency_ms,
    (txt.entity_id IS NOT NULL) AS has_ticket_history,
    ARRAY_LENGTH(txt.ticket_embedding) AS emb_dims,
    txt.severity_score,
    txt.mentions_cancellation_risk,
    txt.topic,
    {cosine_projection_sql('txt.ticket_embedding')}
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_labels` AS l
  LEFT JOIN srv_tab AS tab ON l.entity_id = tab.entity_id
  LEFT JOIN srv_txt AS txt ON l.entity_id = txt.entity_id
  WHERE l.time >= TIMESTAMP '{SERVING_TIME}'
)
SELECT
  entity_id,
  active_seats,
  usage_change_30d,
  payment_retries_30d,
  has_ticket_history,
  emb_dims,
  severity_score,
  topic,
  ROUND(sim_billing_cancel, 3) AS sim_billing_cancel,
  predicted_will_churn,
  ROUND((SELECT p.prob FROM UNNEST(predicted_will_churn_probs) AS p WHERE p.label = TRUE), 4) AS p_churn
FROM ML.PREDICT(
  MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_b_honest`,
  TABLE serving_input
)
''', job_config=NO_CACHE).result()

srv_summary = client.query(f'''
SELECT
  COUNT(*) AS total_scored,
  COUNTIF(has_ticket_history AND emb_dims = 768) AS served_with_768d_emb,
  COUNTIF(NOT has_ticket_history) AS served_cold_start,
  COUNTIF(p_churn >= 0.70) AS high_risk_queue,
  ROUND(AVG(p_churn), 4) AS mean_p_churn
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_serving_scores`
''', job_config=NO_CACHE).to_dataframe()

top_queue = client.query(f'''
SELECT
  entity_id,
  active_seats,
  usage_change_30d,
  payment_retries_30d,
  severity_score,
  topic,
  sim_billing_cancel,
  p_churn
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_serving_scores`
ORDER BY p_churn DESC, entity_id
LIMIT 8
''', job_config=NO_CACHE).to_dataframe()

print(f'=== Training-Serving Parity Check at {PARITY_TIME} ===')
display(parity_df)
print(f'=== Batch Serving Coverage at {SERVING_TIME} ===')
display(srv_summary)
print('=== Top-8 Prioritized Retention Queue ===')
display(top_queue)
```

```python
# 1. Inspect ML.FEATURE_IMPORTANCE on Arm B (honest) vs Arm A (leaky)
fi_b = client.query(f'''
SELECT
  feature,
  ROUND(importance_weight, 1) AS importance_weight,
  ROUND(importance_gain, 3) AS importance_gain,
  ROUND(importance_cover, 1) AS importance_cover
FROM ML.FEATURE_IMPORTANCE(MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_b_honest`)
ORDER BY importance_gain DESC
''', job_config=NO_CACHE).to_dataframe()

fi_a = client.query(f'''
SELECT
  feature,
  ROUND(importance_weight, 1) AS importance_weight,
  ROUND(importance_gain, 3) AS importance_gain
FROM ML.FEATURE_IMPORTANCE(MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_ufs_model_arm_a_leaky`)
ORDER BY importance_gain DESC
LIMIT 5
''', job_config=NO_CACHE).to_dataframe()

def _feature_group(feat: str) -> str:
    if feat in UNSTRUCT_LLM_FEATURES:
        return 'AI.GENERATE Structured'
    if feat in UNSTRUCT_EMB_FEATURES:
        return 'AI.EMBED Cosine'
    return 'Tabular Telemetry'

fi_b['feature_group'] = fi_b['feature'].map(_feature_group)
total_gain_b = float(fi_b['importance_gain'].sum())
fi_b['gain_share_pct'] = (fi_b['importance_gain'] / total_gain_b * 100.0).round(1)

group_share = (
    fi_b.groupby('feature_group', as_index=False)['importance_gain']
    .sum()
    .sort_values('importance_gain', ascending=False)
)
group_share['gain_share_pct'] = (group_share['importance_gain'] / total_gain_b * 100.0).round(1)

print('=== Arm B (Honest Point-in-Time) ML.FEATURE_IMPORTANCE ===')
display(fi_b[['feature', 'feature_group', 'importance_weight', 'importance_gain', 'gain_share_pct']])
print('=== Arm A (Leaky) Top-5 ML.FEATURE_IMPORTANCE (Dominated by Leaked Severity) ===')
display(fi_a)

# 2. Live INFORMATION_SCHEMA.JOBS.gen_ai_stats audit (WHERE statement_type != 'SCRIPT')
job_in = ', '.join(f"'{jid}'" for jid in job_ledger.values())
job_case = '\n'.join(f"    WHEN '{jid}' THEN '{stage}'" for stage, jid in job_ledger.items())

stats_sql = f'''
SELECT
  CASE job_id
{job_case}
  END AS pipeline_stage,
  REGEXP_EXTRACT(es.endpoint, r'[^/]+$') AS endpoint,
  COALESCE(es.traffic_type, 'BQ_SLOTS_ONLY') AS traffic_type,
  (SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d) AS prompt_tokens,
  (SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d) AS candidates_tokens,
  COALESCE(es.thoughts_token_count, 0) AS thoughts_token_count,
  total_bytes_processed,
  total_slot_ms
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({job_in})
  AND statement_type != 'SCRIPT'
ORDER BY pipeline_stage
'''

finops_df = pd.DataFrame()
for _ in range(12):
    time.sleep(2)
    finops_df = client.query(stats_sql).to_dataframe()
    if len(finops_df) >= len(job_ledger):
        break

for col in ['prompt_tokens', 'candidates_tokens', 'thoughts_token_count', 'total_bytes_processed', 'total_slot_ms']:
    finops_df[col] = finops_df[col].fillna(0).astype(int)
finops_df['total_tokens'] = finops_df['prompt_tokens'] + finops_df['candidates_tokens'] + finops_df['thoughts_token_count']

def _calc_ai_usd(row) -> float:
    if row['traffic_type'] == 'BQ_SLOTS_ONLY':
        return 0.0
    out_tok = row['candidates_tokens'] + row['thoughts_token_count']
    return (row['prompt_tokens'] * FLASH_INPUT_USD_PER_1M + out_tok * FLASH_OUTPUT_USD_PER_1M) / 1_000_000.0

finops_df['est_ai_usd'] = finops_df.apply(_calc_ai_usd, axis=1).round(6)
finops_df['est_scan_usd'] = ((finops_df['total_bytes_processed'] / BYTES_PER_TIB) * BQ_USD_PER_TIB).round(6)

total_tickets = int(summary_df['ticket_rows'].iloc[0])
unique_texts = int(summary_df['unique_ticket_texts'].iloc[0])
dedup_ratio = total_tickets / unique_texts
flash_row = finops_df.loc[finops_df['endpoint'] == 'gemini-3.8-flash'].iloc[0]
undeduplicated_usd = float(flash_row['est_ai_usd']) * dedup_ratio

print('=== Live Session GenAI FinOps Telemetry (INFORMATION_SCHEMA.JOBS.gen_ai_stats, statement_type != SCRIPT) ===')
display(finops_df[[
    'pipeline_stage', 'endpoint', 'traffic_type', 'prompt_tokens', 'candidates_tokens',
    'thoughts_token_count', 'total_tokens', 'total_bytes_processed', 'total_slot_ms', 'est_ai_usd'
]])
print(
    f'Deduplication multiplier: {total_tickets:,} ticket events -> {unique_texts} unique LLM calls '
    f'({dedup_ratio:.1f}x reduction; ${float(flash_row["est_ai_usd"]):.4f} live vs. ${undeduplicated_usd:.4f} undeduplicated)'
)

# Chart 2: Two-panel Feature Synergy (Left: Individual Feature Gain, Right: Feature-Group Share)
fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.2), dpi=130, gridspec_kw={'width_ratios': [1.55, 1.0]})

palette = {
    'AI.GENERATE Structured': '#ea4335',
    'Tabular Telemetry': '#1a73e8',
    'AI.EMBED Cosine': '#188038',
}

# Left panel: horizontal bar chart of individual Arm B feature gains
ax = axes[0]
fi_plot = fi_b.sort_values('importance_gain', ascending=True)
colors_left = [palette[g] for g in fi_plot['feature_group']]
y_pos = np.arange(len(fi_plot))
bars_l = ax.barh(y_pos, fi_plot['importance_gain'], color=colors_left, height=0.68)
max_g = float(fi_plot['importance_gain'].max())

for bar, gval in zip(bars_l, fi_plot['importance_gain']):
    ax.text(
        gval + max_g * 0.02,
        bar.get_y() + bar.get_height() / 2.0,
        f'{gval:.2f}',
        va='center',
        ha='left',
        fontsize=8.6,
        fontweight='bold',
        color='#202124',
    )

ax.set_yticks(y_pos)
ax.set_yticklabels(fi_plot['feature'], fontsize=9.2)
ax.set_xlim(0, max_g * 1.18)
ax.set_xlabel('XGBoost Split Gain (ML.FEATURE_IMPORTANCE)', fontsize=9.5)
ax.set_title('Arm B Honest Model — Feature Importance by Source', fontsize=11, fontweight='bold', pad=10)

# Legend patches
from matplotlib.patches import Patch
legend_handles = [Patch(facecolor=palette[k], label=k) for k in ['AI.GENERATE Structured', 'Tabular Telemetry', 'AI.EMBED Cosine']]
ax.legend(handles=legend_handles, frameon=False, loc='lower right', fontsize=8.8)

# Right panel: Feature-Group Total Gain Share (%)
ax2 = axes[1]
grp_order = ['AI.GENERATE Structured', 'Tabular Telemetry', 'AI.EMBED Cosine']
grp_plot = group_share.set_index('feature_group').reindex(grp_order).reset_index()
grp_labels_short = ['AI.GENERATE\nStructured\n(3 features)', 'Tabular\nTelemetry\n(5 features)', 'AI.EMBED\nCosine\n(4 features)']
grp_colors = [palette[k] for k in grp_order]
x_g = np.arange(len(grp_order))
bars_r = ax2.bar(x_g, grp_plot['gain_share_pct'], color=grp_colors, width=0.54)
max_pct = float(grp_plot['gain_share_pct'].max())

for bar, pct, gsum in zip(bars_r, grp_plot['gain_share_pct'], grp_plot['importance_gain']):
    ax2.text(
        bar.get_x() + bar.get_width() / 2.0,
        pct + max_pct * 0.03,
        f'{pct:.1f}%\n({gsum:.1f} gain)',
        ha='center',
        va='bottom',
        fontsize=8.8,
        fontweight='bold',
        color='#202124',
    )

ax2.set_xticks(x_g)
ax2.set_xticklabels(grp_labels_short, fontsize=9.2)
ax2.set_ylim(0, max_pct * 1.28)
ax2.set_ylabel('Share of Total Split Gain (%)', fontsize=9.5)
ax2.set_title('Modality Synergy Across Feature Groups', fontsize=11, fontweight='bold', pad=10)

plt.tight_layout()
plt.show()
```

**Step 4 takeaway (verified live):**
- **Zero training-serving skew:** Calling `ML.FEATURES_AT_TIME(..., time => TIMESTAMP '2025-11-15 12:00:00 UTC', ignore_feature_nulls => TRUE)` on the exact same two feature tables reproduced Arm B's training-time probabilities across all `16` matched accounts with **`max_abs_prob_diff = 0.0`** (`mean_serving_prob = mean_training_prob = 0.2943`). Scoring all `349` upcoming-renewal active accounts at that snapshot preserved `260` `768`-dim embeddings and `89` cold-start accounts, flagging `49` high-risk accounts (`p_churn >= 0.70`) for pre-renewal outreach.
- **Three-modality feature synergy (`ML.FEATURE_IMPORTANCE`):** Eleven of `12` features in honest Arm B contributed positive XGBoost split gain: `AI.GENERATE` structured fields accounted for **`56.9%`** of total gain (`27.5` gain across `severity_score 22.92`, `mentions_cancellation_risk 3.21`, `topic 1.35`), tabular telemetry accounted for **`26.1%`** (`12.6` gain led by `usage_change_30d 5.14` and `api_p95_latency_ms 3.93`), and `AI.EMBED` cosine similarities added **`17.0%`** (`8.2` gain across all four semantic anchors: `sim_outage_risk 2.48`, `sim_billing_cancel 2.41`, `sim_healthy_expansion 1.77`, `sim_competitor_eval 1.51`). By contrast, leaky Arm A concentrated `39.60` gain on leaked `severity_score` alone.
- **Live `INFORMATION_SCHEMA.JOBS.gen_ai_stats` audit (`WHERE statement_type != 'SCRIPT'`):**
  - `EMBEDDINGGEMMA-300M` (`ai_embed_tickets`, `2,732` rows): `traffic_type = BQ_SLOTS_ONLY`, `0` prompt tokens, `0` candidate tokens, `0` thoughts tokens (`415,120` bytes scanned, `3,027,209` slot-ms, **`$0.000000`** AI token spend).
  - `gemini-3.8-flash` (`ai_generate_signals`, `84` deduplicated notes): `16,330` prompt tokens + `2,261` candidate tokens + `0` thoughts tokens (`18,591` total tokens, `297,644` bytes scanned, **`$0.020726`** live spend vs. `$0.6741` without deduplication — a `32.5x` LLM cost reduction).

### Architecture comparison table

All row counts, silent-wipe counts, holdout metrics, serving-parity checks, and `gen_ai_stats` measurements below come directly from this notebook's live BigQuery execution.

| Dimension | Unified Sparse Table (`ignore_feature_nulls => TRUE`) | Arm A: Latest-Row Join (Leaky) | Arm B: Two-Table Point-in-Time Join + `LEFT JOIN` (Recommended) |
|---|---|---|---|
| **Feature table layout** | Single sparse table mixing scalar telemetry and `ARRAY<FLOAT64>` embeddings (`[]` on non-text rows) | Two feature tables queried with global `ML.FEATURES_AT_TIME` ignoring per-row label cutoffs | Two dedicated tables (`tabular_history` + `text_features`), two `ML.ENTITY_FEATURES_AT_TIME` calls + `LEFT JOIN` |
| **Embedding & cold-start integrity** | Silently wiped `1,002 / 1,177` (`85.1%`) `768`-dim embeddings to `[]` while leaving `175` intact | Preserved embeddings, but overwrote pre-cutoff notes with post-cutoff offboarding (`430` vs. `55` rows) and renewals | `1,177 / 1,177` (`100%`) pre-cutoff `768`-dim embeddings preserved, `0` wipes, all `223` cold-start accounts retained |
| **Holdout metrics (unseen eval phrasings)** | Degraded unstructured features due to `85.1%` missing vectors | Offline `ROC-AUC 0.9766` / `PR-AUC 0.9761` / `F1 0.9223` → collapses in prod to `0.7401` / `0.6614` / `0.4626` (`log_loss 0.7469`) | **`ROC-AUC 0.8318`**, **`PR-AUC 0.7498`**, **`F1 0.6207`**, **`log_loss 0.4815`** (`+0.1648` AUC over `Tabular Only` `0.6670`) |
| **Serving parity & `gen_ai_stats` cost** | Repeats the same `[]` wipe at `ML.FEATURES_AT_TIME` serving time | Severe training-serving skew because future tickets do not exist at serving time | Exact `0.0` max prob diff (`16` matched accounts); `EMBEDDINGGEMMA-300M` `$0.00` AI tokens (`2,732` rows) + `gemini-3.8-flash` `$0.020726` (`18,591` tokens, `32.5x` dedup savings) |
| **Best for** | **Avoid** whenever any feature column is `ARRAY<...>` (`NULL` arrays do not exist in BigQuery) | **Never ship** — use strictly as a leakage audit control arm to expose post-cutoff contamination | Production multimodal tabular + text ML pipelines combining `AI.EMBED`, `AI.GENERATE`, `ML.ENTITY_FEATURES_AT_TIME`, `BOOSTED_TREE_CLASSIFIER`, and `ML.FEATURES_AT_TIME` |

---
## Related content

- `functions/feature_store` (`functions/feature_store/`) — deep dive into `ML.FEATURES_AT_TIME` and `ML.ENTITY_FEATURES_AT_TIME` across dense, sparse, and EAV tables.
- `workflows/feature_store` (`workflows/feature_store/`) — 3-arm tabular training/serving skew audit on `thelook_ecommerce`.
- `workflows/embeddings_classification` (`workflows/embeddings_classification/`) — passing fixed-length `ARRAY<FLOAT64>` embeddings directly to `BOOSTED_TREE_CLASSIFIER` vs. `VECTOR_SEARCH`.
- `workflows/mlops_monitoring_finops` (`workflows/mlops_monitoring_finops/`) — model-free `ML.VALIDATE_DATA_DRIFT`, `ML.METRICS`, and `INFORMATION_SCHEMA.JOBS.gen_ai_stats` governance.
- `bigquery-ai/functions/ai_embed` (`AI.EMBED (BigQuery AI)`) and `bigquery-ai/functions/ai_generate` (`AI.GENERATE (BigQuery AI)`) — built-in `embeddinggemma-300m` vs. `gemini-embedding-2` and typed `output_schema` extraction.
