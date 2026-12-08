> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/workflows/rare_fraud_detection/rare_fraud_detection.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/rare_fraud_detection/rare_fraud_detection.ipynb)

# Rare-Event Fraud Detection with TabFM — BigQuery AI Functions

Ultra-rare positive events break standard tabular workflows. In **banking account takeover (ATO)**, **credit and debit card fraud**, **wire and payment abuse**, **insurance claims fraud**, or **marketplace abuse**, confirmed positives often make up only `1 in 4,000` to `1 in 100,000` transactions (`0.025%` to `0.001%`). At those base rates, a uniform sample gives an in-context model almost no fraud examples, and plain accuracy sits near `99.9%` even for a model that predicts zero fraud. Stratified sampling restores the training signal, but it inflates raw predicted probabilities by orders of magnitude unless you recalibrate them back to the live population rate.

This workflow builds an end-to-end, zero-training rare-event fraud detection pipeline inside BigQuery SQL with **TabFM 1.1** (`AI.PREDICT`, `AI.EVALUATE`, and `AI.KEY_DRIVERS`), measuring every effect live on synthetic banking and card transaction tables:

1. **Generate and profile the splits** — build a `10%` development pool (`24,000` rows), a `0.01%` raw transaction stream (`100,000` rows, `10` frauds), and a `0.025%` out-of-time (OOT) holdout (`100,000` rows, `25` frauds) with concept drift and hard negatives, then profile feature skew with `ML.DESCRIBE_DATA`
2. **Show naive sampling collapse and the `AI.EVALUATE` guardrail** — see why a uniform `10,000`-row context collapses `AI.PREDICT`, compare `TabFM 1.1` against `TabFM 1.0`, and see why `AI.EVALUATE`'s fixed `0.50` cutoff misleads on ultra-rare traffic
3. **Score with a `50/50` context and inline SQL Bayes recalibration** — materialize `AI.PREDICT` outputs once, map raw probabilities back to the live base rate via `logit(p_adj) = logit(p_raw) - logit(pi_ctx) + logit(pi_pop)`, and evaluate with `ML.METRICS` plus ranking metrics
4. **Prove why prior-odds adjustment is mandatory** — sweep context fraud ratios (`1%`, `5%`, `10%`, `25%`, `50%`) on identical validation rows, chart raw vs. recalibrated probability drift and Brier score (mean squared probability error), and establish a two-rule operational guide
5. **Optimize `TabFM 1.1` in BigQuery** — keep all historical frauds and fill remaining context slots with normal rows (a SQL pattern scaling to `80,000` rows), apply heavy-tail `LOG1P` compression, audit billed tokens across `n_ensembles` (`1, 2, 4, 8`) in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`, and add SQL counterfactual reason codes plus `1:1` balanced `AI.KEY_DRIVERS` segment attribution
6. **Compare configurations and bridge to production** — summarize every live run in a closing decision table and show when to pair `TabFM 1.1` with trained BigQuery ML models in a two-stage cascade

**What this demonstrates:**
- Zero-training rare-event classification in SQL: no `CREATE MODEL`, no BigQuery connection, and no external serving endpoint
- Why uniform sampling starves in-context learners at `0.01%` prevalence, and how `BOOL` vs. `STRING` labels switch `AI.EVALUATE` and `ML.METRICS` between binary positive-class and macro-averaged metrics
- Exact inline GoogleSQL Bayes prior-odds recalibration (`logit(p_adj) = logit(p_raw) - logit(pi_ctx) + logit(pi_pop)`): invariant for top-K queue ranking, mandatory for probability thresholds, expected-dollar-loss rules, calibration monitoring, and model blending
- Practical `TabFM 1.1` levers: all-frauds context construction (scaling to `80,000` rows), `LOG1P` heavy-tail compression, live `gen_ai_stats` token-cost profiling across `n_ensembles`, and pure-SQL explainability (`AI.PREDICT` counterfactuals + `AI.KEY_DRIVERS`)

**Functions used:** `functions/ai_predict` (`AI.PREDICT`) | `functions/ai_evaluate` (`AI.EVALUATE`) | `functions/ai_key_drivers` (`AI.KEY_DRIVERS`)

**Compare with BigQuery ML:** `bigquery-ml/workflows/anomaly_fraud_detection` (`anomaly_fraud_detection`) | `bigquery-ml/workflows/two_stage_fraud_cascade` (`two_stage_fraud_cascade`) | `bigquery-ml/functions/exploration` (`exploration`) | `bigquery-ml/functions/evaluation` (`evaluation`)

**Launch stage:** `AI.PREDICT`, the TabFM branch of `AI.EVALUATE`, and `ML.METRICS` are in Preview; `AI.KEY_DRIVERS` and `ML.DESCRIBE_DATA` are GA.

**Prerequisites:** `setup` (Setup guide) | `RESOURCES.md` (Function reference)

---
## Setup

Set your project and location, authenticate, and ensure the shared `bq_ai_functions` dataset exists.

> `AI.PREDICT`, `AI.EVALUATE`, `AI.KEY_DRIVERS`, `ML.DESCRIBE_DATA`, and `ML.METRICS` all run on end-user credentials (EUC) directly inside BigQuery — no Cloud resource connection, `CREATE MODEL`, or Vertex AI endpoint is required.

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
DATASET_ID = 'bq_ai_functions'  # Shared dataset across all notebooks
```

### Environment

> **Already set up the project environment?** The cell below is a no-op — packages are already in your kernel. See the `setup` (Setup Reference) for details.
>
> **Running standalone** (Colab, Colab Enterprise, Vertex AI Workbench)? The cell below installs required packages into your current kernel.

```python
import math
import time
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from google.cloud import bigquery
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score, roc_curve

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

# 18 plain-English generic banking/card features (all INT64/FLOAT64 — TabFM-compatible)
FEATURE_COLS = [
    'swipes_60d',
    'same_pos_72h',
    'same_merchant_48h',
    'same_merchant_amt_24h',
    'spend_share_24h',
    'card_present',
    'prev_chip_tx',
    'seconds_between_swipes',
    'dist_from_home_mi',
    'dist_between_swipes_mi',
    'caller_id_mismatch_14d',
    'caller_id_mismatch_30d',
    'days_since_caller_mismatch',
    'call_center_alerts_30d',
    'days_since_call_alert',
    'call_alert_delta_14d',
    'profile_changes_14d',
    'token_provisions_14d',
]

# 14 non-negative skewed counts/amounts/distances/durations suitable for LOG1P
LOG1P_COLS = {
    'swipes_60d',
    'same_pos_72h',
    'same_merchant_48h',
    'same_merchant_amt_24h',
    'seconds_between_swipes',
    'dist_from_home_mi',
    'dist_between_swipes_mi',
    'caller_id_mismatch_14d',
    'caller_id_mismatch_30d',
    'days_since_caller_mismatch',
    'call_center_alerts_30d',
    'days_since_call_alert',
    'profile_changes_14d',
    'token_provisions_14d',
}

# TabFM active token pricing ($0.05 / 1M input, $0.20 / 1M output)
INPUT_USD_PER_1M = 0.05
OUTPUT_USD_PER_1M = 0.20

# Population priors for our benchmark splits (note: 0.001% live streams use 0.00001)
DEV_PRIOR = 0.10
RAW_STREAM_PRIOR = 0.0001
OOT_PRIOR = 0.00025


def feature_select_sql(use_log1p: bool = False, alias: str = '') -> str:
    """Return SQL SELECT expressions for all 18 features (raw or LOG1P)."""
    prefix = f'{alias}.' if alias else ''
    exprs = []
    for col in FEATURE_COLS:
        ref = f'{prefix}{col}'
        if use_log1p and col in LOG1P_COLS:
            exprs.append(f'LN(1.0 + GREATEST(CAST({ref} AS FLOAT64), 0.0)) AS {col}')
        else:
            exprs.append(ref)
    return ',\n        '.join(exprs)


def scalar_logit(p: float) -> float:
    p_c = min(max(float(p), 1e-12), 1.0 - 1e-12)
    return math.log(p_c / (1.0 - p_c))


def sql_bayes_adjust_expr(prob_expr: str, ctx_prior: float, pop_prior: float) -> str:
    """Build an inline GoogleSQL expression for exact Bayes prior-odds adjustment."""
    shift = scalar_logit(pop_prior) - scalar_logit(ctx_prior)
    clamped = f'LEAST(GREATEST({prob_expr}, 1e-12), 1.0 - 1e-12)'
    return f'(1.0 / (1.0 + EXP(-(LN(({clamped}) / (1.0 - ({clamped}))) + ({shift:.12f})))))'


def compute_fraud_metrics(y_true, probs, label: str = '') -> dict:
    """Compute ranking and calibration metrics suited to rare-event fraud."""
    y = np.asarray(y_true, dtype=np.int64)
    p = np.clip(np.asarray(probs, dtype=np.float64), 0.0, 1.0)
    n = len(y)
    n_pos = int(y.sum())
    order = np.argsort(-p, kind='mergesort')
    y_sorted = y[order]

    def recall_at_top_pct(pct: float) -> float:
        k = max(1, int(round(n * pct)))
        return float(y_sorted[:k].sum() / n_pos) if n_pos > 0 else 0.0

    def top_pct_accuracy(pct: float) -> float:
        k = max(1, int(round(n * pct)))
        pred = np.zeros(n, dtype=np.int64)
        pred[order[:k]] = 1
        return float((pred == y).mean())

    if n_pos == 0 or n_pos == n:
        roc_auc, pr_auc, ks = 0.5, 0.0, 0.0
    else:
        roc_auc = float(roc_auc_score(y, p))
        pr_auc = float(average_precision_score(y, p))
        fpr, tpr, _ = roc_curve(y, p)
        ks = float(np.max(tpr - fpr))

    return {
        'config': label,
        'rows': n,
        'frauds': n_pos,
        'roc_auc': round(roc_auc, 4),
        'pr_auc': round(pr_auc, 4),
        'ks': round(ks, 4),
        'recall_top_10pct': round(recall_at_top_pct(0.10), 4),
        'recall_top_1pct': round(recall_at_top_pct(0.01), 4),
        'recall_top_0_1pct': round(recall_at_top_pct(0.001), 4),
        'acc_top_10pct': round(top_pct_accuracy(0.10), 4),
        'brier': round(float(brier_score_loss(y, p)), 6),
        'mean_prob': round(float(p.mean()), 6),
        'expected_frauds': round(float(p.sum()), 2),
        'flags_ge_0_50': int((p >= 0.50).sum()),
    }


# Track all benchmark runs for the Step 6 closing summary
benchmark_rows = []
job_ledger = {}
```

---
## Step 1 — Generate and profile the rare-event dataset

Real fraud tables combine three challenges at once: extreme class imbalance, heavy-tailed behavioral counts and distances, and legitimate edge cohorts that look superficially suspicious (business travelers covering hundreds of miles, customers moving homes who update profile details and call support, and high-velocity online shoppers).

To make every number in this notebook self-contained and reproducible, we generate three deterministic BigQuery tables in `bq_ai_functions`:

| Table | Rows | Fraud rate | Confirmed frauds | Purpose |
|---|---:|---:|---:|---|
| `workflow_rare_fraud_dev` | `24,000` | `10.0%` | `2,400` | Stratified into `20,000` training pool (`2,000` frauds) + `4,000` `dev_val` (`400` frauds) via `FARM_FINGERPRINT` |
| `workflow_rare_fraud_raw_stream` | `100,000` | `0.01%` | `10` | Simulates an unstratified `1 in 10,000` live stream to test naive uniform context sampling |
| `workflow_rare_fraud_oot` | `100,000` | `0.025%` | `25` | Out-of-time holdout (`1 in 4,000`) with shifted attack mix (more rapid travel/token attacks) plus legitimate traveler, mover, and e-commerce hard negatives |

The `0.025%` OOT split is rare enough that raw `0.50` thresholds explode with false alarms and Bayes recalibration cuts Brier score by orders of magnitude. At the same time, retaining `25` true positives keeps Precision-Recall AUC (`PR-AUC`), the Kolmogorov-Smirnov (`KS`) statistic, and `Recall @ Top 1% / 0.1%` statistically meaningful and fast to score. For a `0.001%` (`1 in 100,000`) live payment stream, substitute `0.00001` into the identical Bayes formula.

```python
def generate_fraud_split(
    n_rows: int,
    n_frauds: int,
    prefix: str,
    seed: int,
    attack_mix: tuple[float, float, float],
) -> pd.DataFrame:
    """Generate deterministic banking/card transactions with hard-negative cohorts."""
    rng = np.random.default_rng(seed)

    # Legitimate customer cohorts:
    # 0 = routine (86%), 1 = movers/profile updaters (5%),
    # 2 = travelers (4.5%), 3 = high-velocity e-commerce shoppers (4.5%)
    activity = rng.lognormal(mean=0.0, sigma=0.70, size=n_rows)
    travel_prop = rng.beta(a=1.3, b=5.0, size=n_rows)
    cohort = rng.choice(np.array([0, 1, 2, 3]), size=n_rows, p=[0.860, 0.050, 0.045, 0.045])
    is_mover = cohort == 1
    is_traveler = cohort == 2
    is_ecomm = cohort == 3

    swipes_60d = rng.poisson(lam=np.clip(18.0 * activity, 1.0, 180.0)).astype(np.int64)
    mean_gap = np.clip(5_184_000.0 / (swipes_60d + 2.0), 400.0, 600_000.0)
    seconds_between_swipes = np.maximum(20, rng.exponential(scale=mean_gap).astype(np.int64))

    card_present = (rng.random(n_rows) < np.where(is_ecomm, 0.18, np.where(is_mover, 0.58, 0.76))).astype(np.int64)
    prev_chip_tx = (rng.random(n_rows) < np.where(card_present == 1, 0.84, 0.48)).astype(np.int64)

    same_pos_72h = (1 + rng.poisson(lam=np.where(is_ecomm, 3.4, 1.2 * np.sqrt(activity)))).astype(np.int64)
    same_merchant_48h = (1 + rng.poisson(lam=np.where(is_ecomm, 3.0, 0.8 * np.sqrt(activity)))).astype(np.int64)

    amt_scale = np.where(is_ecomm | is_traveler, 115.0, 42.0)
    same_merchant_amt_24h = np.round(rng.gamma(shape=1.8, scale=amt_scale, size=n_rows), 2)
    spend_share_24h = np.round(
        np.where(
            is_ecomm | is_traveler,
            rng.beta(a=2.5, b=3.8, size=n_rows),
            rng.beta(a=1.4, b=8.5, size=n_rows),
        ),
        5,
    )

    # Travelers cover long distances, but with realistic commercial travel times
    dist_from_home_mi = rng.exponential(scale=12.0 + 38.0 * travel_prop)
    dist_between_swipes_mi = rng.exponential(scale=6.0 + 20.0 * travel_prop)
    if np.any(is_traveler):
        nt = int(is_traveler.sum())
        dist_from_home_mi[is_traveler] = rng.gamma(shape=2.2, scale=180.0, size=nt)
        dist_between_swipes_mi[is_traveler] = rng.gamma(shape=2.0, scale=140.0, size=nt)
        flight_sec = (dist_between_swipes_mi[is_traveler] / 380.0 * 3600.0) + rng.uniform(1800.0, 12000.0, size=nt)
        seconds_between_swipes[is_traveler] = np.maximum(seconds_between_swipes[is_traveler], flight_sec.astype(np.int64))

    caller_id_mismatch_14d = rng.poisson(lam=np.where(is_mover, 0.70, 0.035)).astype(np.int64)
    caller_id_mismatch_30d = np.minimum(
        20, caller_id_mismatch_14d + rng.poisson(lam=np.where(is_mover, 0.30, 0.02), size=n_rows)
    ).astype(np.int64)
    days_since_caller_mismatch = np.where(
        caller_id_mismatch_30d > 0, rng.integers(1, 24, size=n_rows), 999
    ).astype(np.int64)

    cc_14d = rng.poisson(lam=np.where(is_mover, 0.65, 0.035)).astype(np.int64)
    cc_prior_14d = rng.poisson(lam=0.04, size=n_rows).astype(np.int64)
    call_center_alerts_30d = np.minimum(20, cc_14d + cc_prior_14d).astype(np.int64)
    days_since_call_alert = np.where(
        call_center_alerts_30d > 0, rng.integers(1, 26, size=n_rows), 999
    ).astype(np.int64)
    call_alert_delta_14d = (cc_14d - cc_prior_14d).astype(np.int64)

    profile_changes_14d = rng.poisson(lam=np.where(is_mover, 1.15, 0.06)).astype(np.int64)
    token_provisions_14d = rng.poisson(lam=np.where(is_mover | is_ecomm, 0.32, 0.045)).astype(np.int64)

    # Overlay 3 overlapping fraud vectors + a faint stealth session-hijack tail
    is_fraud = np.zeros(n_rows, dtype=bool)
    fraud_idx = rng.choice(n_rows, size=n_frauds, replace=False)
    is_fraud[fraud_idx] = True

    weights = np.array(attack_mix, dtype=np.float64)
    weights = weights / weights.sum()
    vec = rng.choice(np.array([1, 2, 3]), size=n_frauds, p=weights)
    stealth = rng.random(n_frauds) < np.where(vec == 3, 0.18, np.where(vec == 2, 0.14, 0.10))

    # Vector 1: Call-center social engineering + caller-ID mismatch + profile takeover
    idx1 = fraud_idx[(vec == 1) & (~stealth)]
    if idx1.size > 0:
        k = idx1.size
        m14 = rng.poisson(lam=1.35, size=k).astype(np.int64)
        c14 = rng.poisson(lam=1.25, size=k).astype(np.int64)
        card_present[idx1] = (rng.random(k) < 0.28).astype(np.int64)
        spend_share_24h[idx1] = np.round(rng.beta(a=2.7, b=3.0, size=k), 5)
        same_merchant_amt_24h[idx1] = np.round(rng.gamma(shape=2.1, scale=105.0, size=k), 2)
        caller_id_mismatch_14d[idx1] = m14
        caller_id_mismatch_30d[idx1] = np.minimum(20, m14 + rng.binomial(1, 0.40, k))
        days_since_caller_mismatch[idx1] = np.where(caller_id_mismatch_30d[idx1] > 0, rng.integers(1, 14, size=k), 999)
        call_center_alerts_30d[idx1] = np.minimum(20, c14)
        days_since_call_alert[idx1] = np.where(c14 > 0, rng.integers(1, 14, size=k), 999)
        call_alert_delta_14d[idx1] = (c14 - rng.poisson(lam=0.12, size=k)).astype(np.int64)
        profile_changes_14d[idx1] = rng.poisson(lam=1.30, size=k).astype(np.int64)

    # Vector 2: Rapid POS / merchant velocity burst (overlaps e-commerce shoppers)
    idx2 = fraud_idx[(vec == 2) & (~stealth)]
    if idx2.size > 0:
        k = idx2.size
        card_present[idx2] = (rng.random(k) < 0.30).astype(np.int64)
        same_pos_72h[idx2] = (1 + rng.poisson(lam=3.4, size=k)).astype(np.int64)
        same_merchant_48h[idx2] = (1 + rng.poisson(lam=3.2, size=k)).astype(np.int64)
        seconds_between_swipes[idx2] = rng.exponential(scale=1200.0, size=k).astype(np.int64) + 25
        same_merchant_amt_24h[idx2] = np.round(rng.gamma(shape=2.3, scale=120.0, size=k), 2)
        spend_share_24h[idx2] = np.round(rng.beta(a=2.9, b=3.0, size=k), 5)
        profile_changes_14d[idx2] = rng.poisson(lam=0.60, size=k).astype(np.int64)

    # Vector 3: Impossible travel speed + digital wallet token provisioning (joint interaction)
    idx3 = fraud_idx[(vec == 3) & (~stealth)]
    if idx3.size > 0:
        k = idx3.size
        card_present[idx3] = (rng.random(k) < 0.42).astype(np.int64)
        token_provisions_14d[idx3] = rng.poisson(lam=0.95, size=k).astype(np.int64)
        jump_sec = rng.uniform(120.0, 2100.0, size=k)
        implied_mph = rng.uniform(240.0, 680.0, size=k)
        jump_mi = implied_mph * (jump_sec / 3600.0)
        seconds_between_swipes[idx3] = jump_sec.astype(np.int64)
        dist_between_swipes_mi[idx3] = np.round(jump_mi, 2)
        dist_from_home_mi[idx3] = np.round(jump_mi * rng.uniform(0.8, 1.8, size=k) + rng.exponential(15.0, size=k), 2)
        spend_share_24h[idx3] = np.round(rng.beta(a=2.5, b=3.6, size=k), 5)
        same_merchant_amt_24h[idx3] = np.round(rng.gamma(shape=2.1, scale=95.0, size=k), 2)

    # Stealth session-hijack tail: faint lift over routine traffic
    idx_s = fraud_idx[stealth]
    if idx_s.size > 0:
        k = idx_s.size
        card_present[idx_s] = (rng.random(k) < 0.55).astype(np.int64)
        spend_share_24h[idx_s] = np.round(rng.beta(a=1.9, b=6.0, size=k), 5)
        token_provisions_14d[idx_s] = rng.binomial(n=1, p=0.18, size=k).astype(np.int64)

    return pd.DataFrame({
        'transaction_id': [f'{prefix}_{i:06d}' for i in range(n_rows)],
        'swipes_60d': swipes_60d,
        'same_pos_72h': same_pos_72h,
        'same_merchant_48h': same_merchant_48h,
        'same_merchant_amt_24h': same_merchant_amt_24h,
        'spend_share_24h': spend_share_24h,
        'card_present': card_present,
        'prev_chip_tx': prev_chip_tx,
        'seconds_between_swipes': seconds_between_swipes,
        'dist_from_home_mi': np.round(dist_from_home_mi, 2),
        'dist_between_swipes_mi': np.round(dist_between_swipes_mi, 2),
        'caller_id_mismatch_14d': caller_id_mismatch_14d,
        'caller_id_mismatch_30d': caller_id_mismatch_30d,
        'days_since_caller_mismatch': days_since_caller_mismatch,
        'call_center_alerts_30d': call_center_alerts_30d,
        'days_since_call_alert': days_since_call_alert,
        'call_alert_delta_14d': call_alert_delta_14d,
        'profile_changes_14d': profile_changes_14d,
        'token_provisions_14d': token_provisions_14d,
        'is_fraud': is_fraud,
    })


# Generate the three benchmark splits deterministically
dev_df = generate_fraud_split(24_000, 2_400, 'dev', seed=1001, attack_mix=(0.45, 0.35, 0.20))
raw_stream_df = generate_fraud_split(100_000, 10, 'raw', seed=2002, attack_mix=(0.45, 0.35, 0.20))
# OOT introduces concept drift: higher share of Vector 3 impossible-travel / wallet-token attacks
oot_df = generate_fraud_split(100_000, 25, 'oot', seed=3003, attack_mix=(0.25, 0.30, 0.45))

load_cfg = bigquery.LoadJobConfig(write_disposition='WRITE_TRUNCATE')
for tbl_name, df in [
    ('workflow_rare_fraud_dev', dev_df),
    ('workflow_rare_fraud_raw_stream', raw_stream_df),
    ('workflow_rare_fraud_oot', oot_df),
]:
    client.load_table_from_dataframe(
        df, f'{PROJECT_ID}.{DATASET_ID}.{tbl_name}', job_config=load_cfg
    ).result()

# Partition workflow_rare_fraud_dev deterministically via FARM_FINGERPRINT into
# exactly 20,000 train_pool (2,000 frauds) and 4,000 dev_val (400 frauds)
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev` AS
WITH ranked AS (
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY is_fraud
      ORDER BY FARM_FINGERPRINT(transaction_id)
    ) AS class_rn
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
)
SELECT
  * EXCEPT(class_rn),
  (class_rn <= IF(is_fraud, 400, 3600)) AS is_dev_val
FROM ranked
''').result()

split_summary = client.query(f'''
SELECT 'train_pool' AS split, COUNT(*) AS n_rows, COUNTIF(is_fraud) AS frauds,
       ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4) AS fraud_pct
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev` WHERE NOT is_dev_val
UNION ALL
SELECT 'dev_val', COUNT(*), COUNTIF(is_fraud), ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4)
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev` WHERE is_dev_val
UNION ALL
SELECT 'raw_stream', COUNT(*), COUNTIF(is_fraud), ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4)
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_raw_stream`
UNION ALL
SELECT 'oot', COUNT(*), COUNTIF(is_fraud), ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4)
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_oot`
''').to_dataframe()
display(split_summary)
```

### Profile skew with `ML.DESCRIBE_DATA` and choose rare-event metrics

Before passing features to `AI.PREDICT`, profile the training pool with model-free `bigquery-ml/functions/exploration` (`ML.DESCRIBE_DATA`) to inspect heavy right tails, zero inflation, and sentinel encodings (such as `999` for "no recent alert").

**Why standard accuracy hides real performance gaps in fraud detection:**
- On the `10%` `dev_val` split, flagging the top `10%` of scores gives roughly `90%` overall `Accuracy` even for weak models. On the `0.025%` OOT split, predicting `FALSE` for every row reaches `99.975%` `Accuracy` while catching zero fraud.
- Instead, track **ranking metrics** that match investigator queue budgets — **`PR-AUC`** (area under the precision-recall curve), **`KS`** (maximum cumulative distribution separation between frauds and normals), and **`Recall @ Top 1%` / `Top 0.1%`** — alongside **`Brier` score** (mean squared error between predicted probabilities and true `0/1` outcomes) and **expected fraud count** (`SUM(prob)`) to verify probability calibration.

```python
profile_df = client.query(f'''
SELECT
  name AS feature,
  num_nulls,
  num_zeros,
  ROUND(mean, 2) AS mean,
  ROUND(stddev, 2) AS stddev,
  ROUND(median, 2) AS median,
  ROUND(quantiles[OFFSET(9)], 2) AS p90,
  CAST(max AS FLOAT64) AS max_val,
  ROUND(SAFE_DIVIDE(CAST(max AS FLOAT64), NULLIF(median, 0)), 1) AS max_to_median
FROM ML.DESCRIBE_DATA(
  (
    SELECT * EXCEPT(transaction_id, is_dev_val, is_fraud)
    FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
    WHERE NOT is_dev_val
  ),
  STRUCT(10 AS num_quantiles)
)
ORDER BY stddev DESC
''').to_dataframe()
display(profile_df)
```

---
## Step 2 — Naive sampling collapse and the `AI.EVALUATE` guardrail

Two subtle failure modes catch teams trying TabFM on rare-event fraud for the first time:

1. **Naive uniform context sampling collapses:** TabFM learns in context from the training table you pass at query time (up to `80,000` rows on `TabFM 1.1`). Drawing a uniform `10,000`-row sample from a `0.01%` (`1 in 10,000`) production stream (`workflow_rare_fraud_raw_stream`) yields an expected fraud count of just `1.0` — a `36.8%` chance of zero frauds (single-class training collapse) and a `73.6%` chance of `<= 1` fraud. With almost no positive examples in context, `AI.PREDICT` cannot learn the fraud pattern.
2. **`AI.EVALUATE` scores only at the raw `0.50` threshold:** `functions/ai_evaluate` (`AI.EVALUATE`) is convenient for comparing `model => 'TabFM 1.1'` against `'TabFM 1.0'` on balanced validation slices (`dev_val`), and typing `is_fraud` as `BOOL` ensures BigQuery reports binary positive-class (`TRUE`) `precision`, `recall`, and `f1_score` rather than two-class macro averages. On ultra-rare `oot` traffic (`0.025%` fraud), however, a model conditioned on a `50/50` context flags thousands of rows above raw `p >= 0.50`, collapsing `AI.EVALUATE` precision while still reporting high `accuracy`. `AI.EVALUATE` also omits `PR-AUC`, Receiver Operating Characteristic AUC (`ROC-AUC`), `KS`, and `Brier` score.

```python
# 2a. Naive uniform 10,000-row sample from raw_stream (0.01% fraud)
naive_check = client.query(f'''
WITH naive_ctx AS (
  SELECT * EXCEPT(transaction_id)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_raw_stream`
  ORDER BY FARM_FINGERPRINT(transaction_id)
  LIMIT 10000
)
SELECT COUNT(*) AS ctx_rows, COUNTIF(is_fraud) AS ctx_frauds FROM naive_ctx
''').to_dataframe().iloc[0]
print(f"Uniform 10,000-row sample from raw_stream: {int(naive_check['ctx_rows'])} rows, {int(naive_check['ctx_frauds'])} fraud(s)")

t0 = time.time()
naive_pred_df = client.query(f'''
WITH naive_ctx AS (
  SELECT * EXCEPT(transaction_id)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_raw_stream`
  ORDER BY FARM_FINGERPRINT(transaction_id)
  LIMIT 10000
),
dev_val AS (
  SELECT transaction_id, is_fraud AS actual_fraud, {feature_select_sql(False)}
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
  WHERE is_dev_val
)
SELECT
  actual_fraud,
  COALESCE(
    (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
    0.0
  ) AS raw_prob
FROM AI.PREDICT(
  (SELECT * FROM naive_ctx),
  (SELECT * FROM dev_val),
  label_col => 'is_fraud',
  model => 'TabFM 1.1',
  n_ensembles => 1
)
''', job_config=NO_CACHE).to_dataframe()
naive_lat = round(time.time() - t0, 2)
naive_m = compute_fraud_metrics(naive_pred_df['actual_fraud'], naive_pred_df['raw_prob'], 'Naive uniform 10k (TabFM 1.1)')
naive_m['latency_s'] = naive_lat
benchmark_rows.append({'split': 'dev_val', **naive_m})
print('=== 2a. Naive Uniform 10,000-Row Context Scored on dev_val ===')
display(pd.DataFrame([naive_m])[['config', 'latency_s', 'roc_auc', 'pr_auc', 'ks', 'recall_top_1pct', 'acc_top_10pct', 'flags_ge_0_50', 'brier']])

# Build a reusable 4,000-row 50/50 stratified context for Step 2b & Step 3
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_50_50` AS
(
  SELECT * EXCEPT(is_dev_val)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
  WHERE NOT is_dev_val AND is_fraud = TRUE
  ORDER BY FARM_FINGERPRINT(transaction_id)
  LIMIT 2000
)
UNION ALL
(
  SELECT * EXCEPT(is_dev_val)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
  WHERE NOT is_dev_val AND is_fraud = FALSE
  ORDER BY FARM_FINGERPRINT(transaction_id)
  LIMIT 2000
)
''').result()

# 2b. AI.EVALUATE guardrail: TabFM 1.1 vs TabFM 1.0 on dev_val, plus TabFM 1.1 on rare OOT
eval_rows = []
for run_label, eval_tbl_sql, model_clause in [
    (
        'TabFM 1.0 (50/50 4k -> dev_val)',
        f'SELECT * EXCEPT(transaction_id, is_dev_val) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev` WHERE is_dev_val',
        "model => 'TabFM 1.0'",
    ),
    (
        'TabFM 1.1 (50/50 4k -> dev_val)',
        f'SELECT * EXCEPT(transaction_id, is_dev_val) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev` WHERE is_dev_val',
        "model => 'TabFM 1.1', n_ensembles => 4",
    ),
    (
        'TabFM 1.1 (50/50 4k -> OOT 0.025%)',
        f'SELECT * EXCEPT(transaction_id) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_oot`',
        "model => 'TabFM 1.1', n_ensembles => 4",
    ),
]:
    t0 = time.time()
    df_ev = client.query(f'''
    SELECT *
    FROM AI.EVALUATE(
      (SELECT * EXCEPT(transaction_id) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_50_50`),
      ({eval_tbl_sql}),
      label_col => 'is_fraud',
      {model_clause}
    )
    ''', job_config=NO_CACHE).to_dataframe()
    lat = round(time.time() - t0, 2)
    r = df_ev.iloc[0]
    eval_rows.append({
        'evaluation': run_label,
        'latency_s': lat,
        'precision': round(float(r['precision']), 4),
        'recall': round(float(r['recall']), 4),
        'f1_score': round(float(r['f1_score']), 4),
        'accuracy': round(float(r['accuracy']), 4),
    })

print('=== 2b. AI.EVALUATE (BOOL label = positive-class precision/recall at raw 0.50 cutoff) ===')
eval_summary_df = pd.DataFrame(eval_rows)
display(eval_summary_df)
```

---
## Step 3 — Stratified `50/50` context, `AI.PREDICT`, and inline SQL Bayes recalibration

Look at the Step 2 results: `TabFM 1.1` runs much faster than `TabFM 1.0`, and stratifying the context to `50/50` immediately recovers strong signal on `dev_val`. On the `0.025%` OOT stream, however, `AI.EVALUATE`'s fixed `0.50` cutoff collapses precision because the model believes fraud occurs `50%` of the time rather than `0.025%` of the time.

Under class-prior shift (keeping class-conditional feature distributions $P(x \mid y)$ fixed while sampling fraud at context prior $\pi_{\text{ctx}}$ instead of population prior $\pi_{\text{pop}}$), Bayes' theorem gives an exact closed-form recalibration in log-odds space:

$$\operatorname{logit}(p_{\text{adj}}) = \operatorname{logit}(p_{\text{raw}}) - \operatorname{logit}(\pi_{\text{ctx}}) + \operatorname{logit}(\pi_{\text{pop}})$$

Because this formula runs inline inside the same `AI.PREDICT` query, we materialize each prediction table **once** with both `raw_prob` and `adjusted_prob`. That avoids TabFM's minor run-to-run ensemble jitter and prevents paying TabFM token billing twice when slicing or scoring with `bigquery-ml/functions/evaluation` (`ML.METRICS`).

```python
# 1. Materialize TabFM 1.1 predictions on dev_val (pi_pop = 0.10) and OOT (pi_pop = 0.00025)
#    using the 4,000-row 50/50 context (pi_ctx = 0.50) and inline SQL Bayes recalibration.
bayes_dev_expr = sql_bayes_adjust_expr('raw_prob', ctx_prior=0.50, pop_prior=DEV_PRIOR)
bayes_oot_expr = sql_bayes_adjust_expr('raw_prob', ctx_prior=0.50, pop_prior=OOT_PRIOR)

t0 = time.time()
dev_50_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_dev_50_50` AS
WITH scored AS (
  SELECT
    transaction_id,
    actual_fraud,
    predicted_is_fraud AS raw_pred,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS raw_prob
  FROM AI.PREDICT(
    (SELECT * EXCEPT(transaction_id) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_50_50`),
    (
      SELECT transaction_id, is_fraud AS actual_fraud, {feature_select_sql(False)}
      FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
      WHERE is_dev_val
    ),
    label_col => 'is_fraud',
    model => 'TabFM 1.1',
    n_ensembles => 4
  )
)
SELECT
  transaction_id,
  actual_fraud,
  raw_pred,
  raw_prob,
  {bayes_dev_expr} AS adjusted_prob,
  ({bayes_dev_expr} >= 0.50) AS adjusted_pred
FROM scored
''', job_config=NO_CACHE)
dev_50_job.result()
dev_50_lat = round(time.time() - t0, 2)
job_ledger['step3_dev_50_50'] = dev_50_job.job_id

t0 = time.time()
oot_50_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_oot_50_50` AS
WITH scored AS (
  SELECT
    transaction_id,
    actual_fraud,
    predicted_is_fraud AS raw_pred,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS raw_prob
  FROM AI.PREDICT(
    (SELECT * EXCEPT(transaction_id) FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_50_50`),
    (
      SELECT transaction_id, is_fraud AS actual_fraud, {feature_select_sql(False)}
      FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_oot`
    ),
    label_col => 'is_fraud',
    model => 'TabFM 1.1',
    n_ensembles => 4
  )
)
SELECT
  transaction_id,
  actual_fraud,
  raw_pred,
  raw_prob,
  {bayes_oot_expr} AS adjusted_prob,
  ({bayes_oot_expr} >= 0.50) AS adjusted_pred
FROM scored
''', job_config=NO_CACHE)
oot_50_job.result()
oot_50_lat = round(time.time() - t0, 2)
job_ledger['step3_oot_50_50'] = oot_50_job.job_id
print(f'Materialized dev_val (4,000 rows) in {dev_50_lat}s and OOT (100,000 rows) in {oot_50_lat}s.')

# 2. Zero-token threshold evaluation on materialized tables via ML.METRICS
ml_metrics_df = client.query(f'''
SELECT 'dev_val (raw 0.50)' AS cut, *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_dev_50_50`,
  predicted_col => 'raw_pred', actual_col => 'actual_fraud', task_type => 'classification'
)
UNION ALL
SELECT 'dev_val (Bayes 0.50)', *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_dev_50_50`,
  predicted_col => 'adjusted_pred', actual_col => 'actual_fraud', task_type => 'classification'
)
UNION ALL
SELECT 'OOT (raw 0.50)', *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_oot_50_50`,
  predicted_col => 'raw_pred', actual_col => 'actual_fraud', task_type => 'classification'
)
UNION ALL
SELECT 'OOT (Bayes 0.50)', *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_oot_50_50`,
  predicted_col => 'adjusted_pred', actual_col => 'actual_fraud', task_type => 'classification'
)
''').to_dataframe()
print('=== ML.METRICS on Materialized Predictions (Zero Extra TabFM Tokens) ===')
display(ml_metrics_df.round(4))

# 3. Full rare-event ranking & calibration summary
dev_50_df = client.query(f'SELECT actual_fraud, raw_prob, adjusted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_dev_50_50`').to_dataframe()
oot_50_df = client.query(f'SELECT actual_fraud, raw_prob, adjusted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_oot_50_50`').to_dataframe()

step3_rows = [
    {'split': 'dev_val', 'latency_s': dev_50_lat, **compute_fraud_metrics(dev_50_df['actual_fraud'], dev_50_df['raw_prob'], '50/50 4k Raw (TabFM 1.1)')},
    {'split': 'dev_val', 'latency_s': dev_50_lat, **compute_fraud_metrics(dev_50_df['actual_fraud'], dev_50_df['adjusted_prob'], '50/50 4k + Bayes (TabFM 1.1)')},
    {'split': 'oot', 'latency_s': oot_50_lat, **compute_fraud_metrics(oot_50_df['actual_fraud'], oot_50_df['raw_prob'], '50/50 4k Raw (TabFM 1.1)')},
    {'split': 'oot', 'latency_s': oot_50_lat, **compute_fraud_metrics(oot_50_df['actual_fraud'], oot_50_df['adjusted_prob'], '50/50 4k + Bayes (TabFM 1.1)')},
]
benchmark_rows.extend(step3_rows)

print('=== Ranking & Calibration Summary (Identical Rank Metrics, Dramatic Calibration Fix) ===')
display(pd.DataFrame(step3_rows)[[
    'split', 'config', 'roc_auc', 'pr_auc', 'ks', 'recall_top_1pct', 'recall_top_0_1pct',
    'brier', 'expected_frauds', 'frauds', 'flags_ge_0_50'
]])
```

---
## Step 4 — Why prior-odds adjustment is mandatory (live context ratio sweep)

Does Bayes adjustment only matter at `50/50`, or does every context ratio shift raw probabilities? Below we hold the context size fixed at `4,000` rows and the validation set fixed at the identical `4,000` `dev_val` rows (`10.0%` true fraud rate), sweeping the context fraud ratio across **`1%`, `5%`, `10%`, `25%`, and `50%`** (`40`, `200`, `400`, `1,000`, and `2,000` frauds). We also contrast raw vs. Bayes-adjusted false alarms on the `0.025%` OOT stream and plot **Chart 1**.

```python
# Sweep context fraud ratio on identical dev_val (4,000 rows, true fraud rate = 10%)
ratio_specs = [
    (0.01, 40, 3960),
    (0.05, 200, 3800),
    (0.10, 400, 3600),
    (0.25, 1000, 3000),
    (0.50, 2000, 2000),
]

sweep_records = []
for ctx_prior, n_pos, n_neg in ratio_specs:
    bayes_expr = sql_bayes_adjust_expr('raw_prob', ctx_prior=ctx_prior, pop_prior=DEV_PRIOR)
    df_r = client.query(f'''
    WITH ctx AS (
      (
        SELECT * EXCEPT(transaction_id, is_dev_val)
        FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
        WHERE NOT is_dev_val AND is_fraud = TRUE
        ORDER BY FARM_FINGERPRINT(transaction_id)
        LIMIT {n_pos}
      )
      UNION ALL
      (
        SELECT * EXCEPT(transaction_id, is_dev_val)
        FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
        WHERE NOT is_dev_val AND is_fraud = FALSE
        ORDER BY FARM_FINGERPRINT(transaction_id)
        LIMIT {n_neg}
      )
    ),
    scored AS (
      SELECT
        actual_fraud,
        COALESCE(
          (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
          0.0
        ) AS raw_prob
      FROM AI.PREDICT(
        (SELECT * FROM ctx),
        (
          SELECT is_fraud AS actual_fraud, {feature_select_sql(False)}
          FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
          WHERE is_dev_val
        ),
        label_col => 'is_fraud',
        model => 'TabFM 1.1',
        n_ensembles => 4
      )
    )
    SELECT actual_fraud, raw_prob, {bayes_expr} AS adjusted_prob
    FROM scored
    ''', job_config=NO_CACHE).to_dataframe()

    m_raw = compute_fraud_metrics(df_r['actual_fraud'], df_r['raw_prob'])
    m_adj = compute_fraud_metrics(df_r['actual_fraud'], df_r['adjusted_prob'])
    sweep_records.append({
        'ctx_fraud_pct': int(round(ctx_prior * 100)),
        'ctx_frauds': n_pos,
        'pr_auc': m_adj['pr_auc'],
        'roc_auc': m_adj['roc_auc'],
        'raw_mean_prob': m_raw['mean_prob'],
        'adj_mean_prob': m_adj['mean_prob'],
        'raw_brier': m_raw['brier'],
        'adj_brier': m_adj['brier'],
        'raw_flags_0_50': m_raw['flags_ge_0_50'],
        'adj_flags_0_50': m_adj['flags_ge_0_50'],
    })

ratio_sweep_df = pd.DataFrame(sweep_records)
print('=== Live Context Ratio Sweep on dev_val (True Base Rate = 0.10, 400 Frauds) ===')
display(ratio_sweep_df)

# Contrast raw vs adjusted false alarms on ultra-rare OOT (100,000 rows, 25 frauds)
oot_cut_rows = []
y_oot = oot_50_df['actual_fraud'].astype(bool)
for thr in [0.50, 0.10, 0.05, 0.01]:
    raw_mask = oot_50_df['raw_prob'] >= thr
    adj_mask = oot_50_df['adjusted_prob'] >= thr
    oot_cut_rows.append({
        'threshold': thr,
        'raw_alerts': int(raw_mask.sum()),
        'raw_tp': int((raw_mask & y_oot).sum()),
        'raw_fp': int((raw_mask & ~y_oot).sum()),
        'adj_alerts': int(adj_mask.sum()),
        'adj_tp': int((adj_mask & y_oot).sum()),
        'adj_fp': int((adj_mask & ~y_oot).sum()),
    })
print('=== OOT (0.025% Fraud, 25 Positives) Alert Volume: Raw vs. Bayes-Adjusted ===')
display(pd.DataFrame(oot_cut_rows))

# Chart 1: Raw vs. Bayes-adjusted mean predicted probability and Brier error across context ratios
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=120)
x = ratio_sweep_df['ctx_fraud_pct'].values

ax = axes[0]
ax.plot(x, ratio_sweep_df['raw_mean_prob'], 'o-', color='#d93025', linewidth=2.2, label='Raw AI.PREDICT')
ax.plot(x, ratio_sweep_df['adj_mean_prob'], 's-', color='#188038', linewidth=2.2, label='Bayes-adjusted')
ax.axhline(DEV_PRIOR, color='#5f6368', linestyle='--', linewidth=1.2, label='True dev_val rate (0.10)')
ax.set_title('Mean Predicted Probability vs. Context Ratio')
ax.set_xlabel('Context fraud ratio (%)')
ax.set_ylabel('Mean predicted probability on dev_val')
ax.set_xticks(x)
ax.legend(frameon=False, loc='upper left')

ax = axes[1]
ax.plot(x, ratio_sweep_df['raw_brier'], 'o-', color='#d93025', linewidth=2.2, label='Raw AI.PREDICT')
ax.plot(x, ratio_sweep_df['adj_brier'], 's-', color='#188038', linewidth=2.2, label='Bayes-adjusted')
for xi, pr, br in zip(x, ratio_sweep_df['pr_auc'], ratio_sweep_df['adj_brier']):
    offset_x = 10 if xi == 1 else 0
    ax.annotate(f'PR-AUC\n{pr:.3f}', (xi, br), textcoords='offset points', xytext=(offset_x, -26),
                ha='center', va='top', fontsize=8, color='#1a73e8')
ax.set_title('Brier Calibration Error vs. Context Ratio')
ax.set_xlabel('Context fraud ratio (%)')
ax.set_ylabel('Brier score (lower is better)')
ax.set_xticks(x)
ax.set_ylim(0, max(ratio_sweep_df['raw_brier'].max() * 1.18, 0.052))
ax.legend(frameon=False, loc='upper left')

plt.tight_layout()
plt.show()
```

### Two-rule operational guide for prior-odds adjustment

Chart 1 confirms the separation between ranking and calibration on `dev_val`. As the context fraud ratio climbs from `1%` to `50%`, raw `AI.PREDICT` mean probability drifts from `0.057301` to `0.202082` and raw Brier rises to `0.043258`. Meanwhile, Bayes-adjusted mean probability stays pinned near the true `0.10` base rate (`0.097302` to `0.108822`), and Brier drops monotonically down to `0.019025` as `PR-AUC` rises from `0.8853` to `0.9126`. On the `0.025%` OOT stream, Bayes adjustment cuts Brier error **`196x`** (`0.037157` down to `0.000190`) and lowers `p >= 0.05` alerts from `67,322` (`67,297` false positives) to `48` (`13` true positives, `35` false positives).

1. **Rule 1 — Rank-only queue slicing (adjustment optional, ranking invariant):** Because adding a constant log-odds shift is strictly monotonic, `ROC-AUC`, `PR-AUC`, `KS`, and `Top-K%` review queues are identical before and after Bayes recalibration. If a downstream workflow only sorts transactions and routes the top `K` alerts to analysts, raw scores and adjusted scores select the exact same rows.
2. **Rule 2 — Thresholds, expected-dollar-loss rules, calibration monitoring, and model blending (adjustment mandatory):** Whenever a score is compared to a probability threshold (`p >= 0.50` or `p >= 0.05`), multiplied by transaction dollar exposure (`p * amount > review_cost`), tracked via Brier or Expected Calibration Error (ECE) monitors, or blended with another classifier trained at a different class balance, inline Bayes log-odds adjustment is mandatory.

---
## Step 5 — Optimizing `TabFM 1.1` in BigQuery

Once the context is stratified and probabilities are recalibrated, four practical levers improve `TabFM 1.1` quality, cost efficiency, and explainability inside pure SQL:

### 5a. Keep ALL historical frauds and fill remaining slots with normals (scaling to `80,000` rows)
A fixed `50/50` context (`2,000` frauds + `2,000` normals) discards nearly `90%` of the normal training pool — including legitimate travelers, movers, and high-velocity e-commerce shoppers that define the hard-negative boundary. Because `TabFM 1.1` accepts up to **`80,000` context rows** (an `8x` expansion over `TabFM 1.0`), a better rule is to **keep every historical fraud (up to half the budget) and fill every remaining slot with deterministic normal rows.** Below we apply that `UNION ALL` + `CROSS JOIN fraud_stats` pattern to our `20,000`-row training pool (`2,000` frauds + `18,000` normals). On larger production archives, raise `20000` to `80000` with no structural SQL change.

### 5b. Heavy-tail `LOG1P` pre-conditioning in SQL
Step 1's `ML.DESCRIBE_DATA` profile showed wide right tails across swipe gaps, distances, merchant spend, and alert counts. Applying `LN(1.0 + GREATEST(CAST(col AS FLOAT64), 0.0))` identically to the 14 non-negative skewed features in both context and prediction subqueries compresses extreme outliers while leaving binary flags (`card_present`, `prev_chip_tx`), bounded ratios (`spend_share_24h`), and signed deltas (`call_alert_delta_14d`) untouched.

```python
# 5a. Build the canonical "keep ALL frauds + fill normals" context table
# (Exact SQL pattern scales unchanged by raising 20000 -> 80000 on larger archives)
CONTEXT_BUDGET = 20000

client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_all_frauds` AS
WITH frauds AS (
  SELECT * EXCEPT(is_dev_val)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
  WHERE NOT is_dev_val AND is_fraud = TRUE
  ORDER BY FARM_FINGERPRINT(transaction_id)
  LIMIT {CONTEXT_BUDGET // 2}
),
fraud_stats AS (
  SELECT COUNT(*) AS n_frauds FROM frauds
),
normals AS (
  SELECT
    s.* EXCEPT(is_dev_val),
    ROW_NUMBER() OVER (ORDER BY FARM_FINGERPRINT(s.transaction_id)) AS rn
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev` AS s
  WHERE NOT s.is_dev_val AND s.is_fraud = FALSE
)
SELECT * FROM frauds
UNION ALL
SELECT n.* EXCEPT(rn)
FROM normals AS n
CROSS JOIN fraud_stats AS fs
WHERE n.rn <= GREATEST(0, {CONTEXT_BUDGET} - fs.n_frauds)
''').result()

ctx_all_meta = client.query(f'''
SELECT COUNT(*) AS n_rows, COUNTIF(is_fraud) AS frauds, AVG(IF(is_fraud, 1.0, 0.0)) AS ctx_prior
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_all_frauds`
''').to_dataframe().iloc[0]
ALL_CTX_PRIOR = float(ctx_all_meta['ctx_prior'])
print(f"All-frauds context: {int(ctx_all_meta['n_rows'])} rows, {int(ctx_all_meta['frauds'])} frauds (prior = {ALL_CTX_PRIOR:.4f})")


def score_all_frauds(split_name: str, use_log1p: bool, pop_prior: float, materialize_table: str | None = None):
    feat_sql = feature_select_sql(use_log1p=use_log1p)
    bayes_expr = sql_bayes_adjust_expr('raw_prob', ctx_prior=ALL_CTX_PRIOR, pop_prior=pop_prior)
    pred_source = (
        f'SELECT transaction_id, is_fraud AS actual_fraud, {feat_sql} '
        f'FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev` WHERE is_dev_val'
        if split_name == 'dev_val'
        else f'SELECT transaction_id, is_fraud AS actual_fraud, {feat_sql} '
             f'FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_oot`'
    )
    select_body = f'''
    WITH scored AS (
      SELECT
        transaction_id,
        actual_fraud,
        COALESCE(
          (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
          0.0
        ) AS raw_prob
      FROM AI.PREDICT(
        (SELECT {feat_sql}, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_all_frauds`),
        ({pred_source}),
        label_col => 'is_fraud',
        model => 'TabFM 1.1',
        n_ensembles => 4
      )
    )
    SELECT transaction_id, actual_fraud, raw_prob, {bayes_expr} AS adjusted_prob
    FROM scored
    '''
    t0 = time.time()
    if materialize_table:
        job = client.query(
            f'CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{materialize_table}` AS {select_body}',
            job_config=NO_CACHE,
        )
        job.result()
        lat = round(time.time() - t0, 2)
        df = client.query(
            f'SELECT actual_fraud, raw_prob, adjusted_prob FROM `{PROJECT_ID}.{DATASET_ID}.{materialize_table}`'
        ).to_dataframe()
    else:
        job = client.query(select_body, job_config=NO_CACHE)
        df = job.to_dataframe()
        lat = round(time.time() - t0, 2)
    return df, lat, job.job_id


# Compare 50/50 (4k) vs All-Frauds (20k) Raw vs All-Frauds (20k) + LOG1P on dev_val and OOT
dev_all_raw_df, lat_dar, jid_dar = score_all_frauds('dev_val', use_log1p=False, pop_prior=DEV_PRIOR)
dev_all_log_df, lat_dal, jid_dal = score_all_frauds('dev_val', use_log1p=True, pop_prior=DEV_PRIOR)
oot_all_raw_df, lat_oar, jid_oar = score_all_frauds('oot', use_log1p=False, pop_prior=OOT_PRIOR)
oot_all_log_df, lat_oal, jid_oal = score_all_frauds(
    'oot', use_log1p=True, pop_prior=OOT_PRIOR,
    materialize_table='workflow_rare_fraud_pred_oot_all_log1p',
)
job_ledger['step5b_oot_all_log1p_e4'] = jid_oal

opt_rows = [
    {'split': 'dev_val', 'latency_s': dev_50_lat, **compute_fraud_metrics(dev_50_df['actual_fraud'], dev_50_df['adjusted_prob'], '50/50 4k + Bayes')},
    {'split': 'dev_val', 'latency_s': lat_dar, **compute_fraud_metrics(dev_all_raw_df['actual_fraud'], dev_all_raw_df['adjusted_prob'], 'All-Frauds 20k + Bayes')},
    {'split': 'dev_val', 'latency_s': lat_dal, **compute_fraud_metrics(dev_all_log_df['actual_fraud'], dev_all_log_df['adjusted_prob'], 'All-Frauds 20k + LOG1P + Bayes (e=4)')},
    {'split': 'oot', 'latency_s': oot_50_lat, **compute_fraud_metrics(oot_50_df['actual_fraud'], oot_50_df['adjusted_prob'], '50/50 4k + Bayes')},
    {'split': 'oot', 'latency_s': lat_oar, **compute_fraud_metrics(oot_all_raw_df['actual_fraud'], oot_all_raw_df['adjusted_prob'], 'All-Frauds 20k + Bayes')},
    {'split': 'oot', 'latency_s': lat_oal, **compute_fraud_metrics(oot_all_log_df['actual_fraud'], oot_all_log_df['adjusted_prob'], 'All-Frauds 20k + LOG1P + Bayes (e=4)')},
]
benchmark_rows.extend([opt_rows[1], opt_rows[2], opt_rows[4], opt_rows[5]])
display(pd.DataFrame(opt_rows)[[
    'split', 'config', 'latency_s', 'roc_auc', 'pr_auc', 'ks', 'recall_top_1pct', 'recall_top_0_1pct', 'brier', 'expected_frauds'
]])
```

### 5c. Live `n_ensembles` sweep and real token billing audit (`gen_ai_stats`)

On `TabFM 1.1`, `n_ensembles` defaults to **`4`** and accepts any integer in **`[1, 32]`** (passing `n_ensembles` to `'TabFM 1.0'` fails at query analysis time). TabFM token billing is active at **`$0.05 / 1M` input tokens** and **`$0.20 / 1M` output tokens** and scales linearly with `n_ensembles`. Sweeping `n_ensembles` across **`[1, 2, 4, 8]`** and auditing real billed tokens from `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (filtering `statement_type <> 'SCRIPT'`) exposes the exact cost-vs-quality knee.

Below we run all four `n_ensembles` values uncached on the `20,000`-row `All-Frauds + LOG1P` context scoring `dev_val` (`4,000` rows), pull real billed token counts from `gen_ai_stats` (plus our `100,000`-row OOT job from Step 5b), and plot **Chart 2**.

```python
# Sweep n_ensembles in [1, 2, 4, 8] with query cache disabled and pull real gen_ai_stats
feat_log_sql = feature_select_sql(use_log1p=True)
bayes_dev_all = sql_bayes_adjust_expr('raw_prob', ctx_prior=ALL_CTX_PRIOR, pop_prior=DEV_PRIOR)

ens_runs = []
ens_full_metrics = {}
for n_ens in [1, 2, 4, 8]:
    t0 = time.time()
    job = client.query(f'''
    WITH scored AS (
      SELECT
        actual_fraud,
        COALESCE(
          (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
          0.0
        ) AS raw_prob
      FROM AI.PREDICT(
        (SELECT {feat_log_sql}, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_all_frauds`),
        (
          SELECT is_fraud AS actual_fraud, {feat_log_sql}
          FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
          WHERE is_dev_val
        ),
        label_col => 'is_fraud',
        model => 'TabFM 1.1',
        n_ensembles => {n_ens}
      )
    )
    SELECT actual_fraud, {bayes_dev_all} AS adjusted_prob
    FROM scored
    ''', job_config=NO_CACHE)
    df_e = job.to_dataframe()
    lat = round(time.time() - t0, 2)
    m = compute_fraud_metrics(df_e['actual_fraud'], df_e['adjusted_prob'], f'All-Frauds 20k + LOG1P + Bayes (e={n_ens})')
    m['latency_s'] = lat
    ens_full_metrics[n_ens] = m
    ens_runs.append({
        'n_ensembles': n_ens,
        'job_id': job.job_id,
        'latency_s': lat,
        'roc_auc': m['roc_auc'],
        'pr_auc': m['pr_auc'],
        'ks': m['ks'],
        'brier': m['brier'],
    })

# Also score OOT at n_ensembles = 1 so Step 6 compares e=1 vs e=4 directly on OOT
t0 = time.time()
oot_e1_job = client.query(f'''
WITH scored AS (
  SELECT
    actual_fraud,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS raw_prob
  FROM AI.PREDICT(
    (SELECT {feat_log_sql}, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_all_frauds`),
    (SELECT is_fraud AS actual_fraud, {feat_log_sql} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_oot`),
    label_col => 'is_fraud',
    model => 'TabFM 1.1',
    n_ensembles => 1
  )
)
SELECT actual_fraud, {sql_bayes_adjust_expr('raw_prob', ALL_CTX_PRIOR, OOT_PRIOR)} AS adjusted_prob
FROM scored
''', job_config=NO_CACHE)
oot_e1_df = oot_e1_job.to_dataframe()
oot_e1_lat = round(time.time() - t0, 2)
job_ledger['step5c_oot_all_log1p_e1'] = oot_e1_job.job_id

m_oot_e1 = compute_fraud_metrics(oot_e1_df['actual_fraud'], oot_e1_df['adjusted_prob'], 'All-Frauds 20k + LOG1P + Bayes (e=1)')
m_oot_e1['latency_s'] = oot_e1_lat
benchmark_rows.append({'split': 'dev_val', **ens_full_metrics[1]})
benchmark_rows.append({'split': 'oot', **m_oot_e1})

# Pull real billed tokens from INFORMATION_SCHEMA.JOBS.gen_ai_stats
audit_ids = [r['job_id'] for r in ens_runs] + [
    job_ledger['step5c_oot_all_log1p_e1'],
    job_ledger['step5b_oot_all_log1p_e4'],
]
id_in = ', '.join(f"'{jid}'" for jid in audit_ids)

stats_sql = f'''
SELECT
  job_id,
  es.endpoint,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS billed_input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS billed_output_tokens
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({id_in})
  AND statement_type != 'SCRIPT'
  AND es.endpoint LIKE 'TabFM%'
'''

stats_df = pd.DataFrame()
for _ in range(10):
    time.sleep(2)
    stats_df = client.query(stats_sql).to_dataframe()
    if len(stats_df) >= len(audit_ids):
        break

ens_df = pd.DataFrame(ens_runs).merge(stats_df, on='job_id', how='left')
ens_df['job_usd'] = (
    ens_df['billed_input_tokens'] * INPUT_USD_PER_1M
    + ens_df['billed_output_tokens'] * OUTPUT_USD_PER_1M
) / 1_000_000.0

# Derive exact measured context overhead and marginal per-row tokens directly from gen_ai_stats
# by comparing the 100k OOT (e=1) job against the 4k dev_val (e=1) job on the same 20k context
oot_e1_stats = stats_df[stats_df['job_id'] == job_ledger['step5c_oot_all_log1p_e1']].iloc[0]
dev_e1_stats = ens_df[ens_df['n_ensembles'] == 1].iloc[0]
per_row_in_1x = (float(oot_e1_stats['billed_input_tokens']) - float(dev_e1_stats['billed_input_tokens'])) / (100_000 - 4_000)
per_row_out_1x = (float(oot_e1_stats['billed_output_tokens']) - float(dev_e1_stats['billed_output_tokens'])) / (100_000 - 4_000)
ctx_tokens_1x = float(dev_e1_stats['billed_input_tokens']) - 4_000 * per_row_in_1x

ens_df['usd_per_1m_rows'] = ens_df['n_ensembles'].apply(
    lambda ne: round(
        (
            ((ctx_tokens_1x + 1_000_000 * per_row_in_1x) * ne) * INPUT_USD_PER_1M
            + (1_000_000 * per_row_out_1x * ne) * OUTPUT_USD_PER_1M
        ) / 1_000_000.0,
        2,
    )
)
base_in = int(ens_df['billed_input_tokens'].min())
ens_df['token_scale'] = ens_df['billed_input_tokens'].apply(lambda v: f'{int(round(v / base_in))}x' if pd.notna(v) else None)

print(
    f"Measured per-pass token billing from gen_ai_stats: {int(round(ctx_tokens_1x)):,} context tokens + "
    f"{per_row_in_1x:.0f} input / {per_row_out_1x:.0f} output tokens per scored row"
)
print('=== Live n_ensembles Sweep with Real INFORMATION_SCHEMA.JOBS.gen_ai_stats Tokens ===')
display(ens_df[[
    'n_ensembles', 'endpoint', 'latency_s', 'pr_auc', 'brier',
    'billed_input_tokens', 'billed_output_tokens', 'token_scale', 'job_usd', 'usd_per_1m_rows'
]])

for lbl, jid in [('OOT 100k (e=1)', job_ledger['step5c_oot_all_log1p_e1']),
                 ('OOT 100k (e=4)', job_ledger['step5b_oot_all_log1p_e4'])]:
    sub = stats_df[stats_df['job_id'] == jid]
    if not sub.empty:
        r_o = sub.iloc[0]
        usd_o = (r_o['billed_input_tokens'] * INPUT_USD_PER_1M + r_o['billed_output_tokens'] * OUTPUT_USD_PER_1M) / 1_000_000.0
        print(
            f"{lbl}: {int(r_o['billed_input_tokens']):,} input tokens, "
            f"{int(r_o['billed_output_tokens']):,} output tokens -> ${usd_o:.4f} actual job cost"
        )

# Chart 2: Quality (PR-AUC and Brier) vs. Measured USD per 1M Rows across n_ensembles
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.0), dpi=120)
usd = ens_df['usd_per_1m_rows'].values
offsets = {1: (8, -18), 2: (6, 10), 4: (0, 10), 8: (-10, 10)}

ax = axes[0]
ax.plot(usd, ens_df['pr_auc'], 'o-', color='#1a73e8', linewidth=2.2)
for xi, yi, ne in zip(usd, ens_df['pr_auc'], ens_df['n_ensembles']):
    dx, dy = offsets[int(ne)]
    ax.annotate(f'e={ne} (${xi:.2f})', (xi, yi), textcoords='offset points', xytext=(dx, dy), ha='center', fontsize=9)
ax.set_title('dev_val PR-AUC vs. Token Spend per 1M Rows')
ax.set_xlabel('Measured USD per 1M scored rows (20k context, 18 features)')
ax.set_ylabel('PR-AUC (higher is better)')
ax.set_xlim(0.0, max(usd) * 1.14)
pad_pr = max((ens_df['pr_auc'].max() - ens_df['pr_auc'].min()) * 0.7, 0.006)
ax.set_ylim(ens_df['pr_auc'].min() - pad_pr, ens_df['pr_auc'].max() + pad_pr)

ax = axes[1]
ax.plot(usd, ens_df['brier'], 's-', color='#188038', linewidth=2.2)
for xi, yi, ne in zip(usd, ens_df['brier'], ens_df['n_ensembles']):
    dx, dy = offsets[int(ne)]
    ax.annotate(f'e={ne} (${xi:.2f})', (xi, yi), textcoords='offset points', xytext=(dx, dy), ha='center', fontsize=9)
ax.set_title('dev_val Bayes-Adjusted Brier vs. Token Spend')
ax.set_xlabel('Measured USD per 1M scored rows (20k context, 18 features)')
ax.set_ylabel('Brier score (lower is better)')
ax.set_xlim(0.0, max(usd) * 1.14)
pad_br = max((ens_df['brier'].max() - ens_df['brier'].min()) * 0.7, 0.0015)
ax.set_ylim(max(0.0, ens_df['brier'].min() - pad_br), ens_df['brier'].max() + pad_br)

plt.tight_layout()
plt.show()
```

### 5d. SQL post-process explainability: counterfactual reason codes and `AI.KEY_DRIVERS`

`AI.PREDICT` does not emit native SHapley Additive exPlanations (SHAP) values, but fraud operations need two distinct levels of explanation — both computable in pure BigQuery SQL over the materialized predictions:

1. **Per-alert counterfactual reason codes (single `AI.PREDICT` call):** For the top `10` flagged OOT alerts, replace each of the `18` features one at a time with its clean-population median (`10 * 19 = 190` probe rows scored in one call) and measure the exact log-odds drop $\Delta \operatorname{logit}_j = \operatorname{logit}(p_{\text{orig}}) - \operatorname{logit}(p_{-j})$. Because the Bayes prior-shift offset is additive in log-odds space, it cancels identically between $p_{\text{orig}}$ and $p_{-j}$, so raw and recalibrated reason codes agree to machine precision.
2. **Queue-level segment drivers (`1:1` balanced `functions/ai_key_drivers` (`AI.KEY_DRIVERS`)):** Pair the top `500` OOT TabFM alerts (`is_tabfm_alert = TRUE`) with `500` deterministic clean reference rows (`is_tabfm_alert = FALSE`). Balancing `1:1` ensures rare alert patterns exceed `min_apriori_support => 0.05` and surfaces the multi-feature risk combinations dominating the investigator queue.

```python
# Per-alert leave-one-feature-out counterfactual probes for the top 10 OOT alerts in ONE AI.PREDICT call
med_exprs = ',\n      '.join(
    f'APPROX_QUANTILES({col}, 100)[OFFSET(50)] AS med_{i}'
    for i, col in enumerate(FEATURE_COLS)
)

probe_feat_exprs = []
for i, col in enumerate(FEATURE_COLS):
    val_expr = f'IF(idx = {i}, m.med_{i}, r.{col})'
    if col in LOG1P_COLS:
        probe_feat_exprs.append(f'LN(1.0 + GREATEST(CAST({val_expr} AS FLOAT64), 0.0)) AS {col}')
    else:
        probe_feat_exprs.append(f'{val_expr} AS {col}')
probe_feat_sql = ',\n      '.join(probe_feat_exprs)

raw_val_case = '\n      '.join(
    f'WHEN {i} THEN CAST(r.{col} AS FLOAT64)' for i, col in enumerate(FEATURE_COLS)
)
med_val_case = '\n      '.join(
    f'WHEN {i} THEN CAST(m.med_{i} AS FLOAT64)' for i, col in enumerate(FEATURE_COLS)
)
name_case = '\n      '.join(
    f"WHEN {i} THEN '{col}'" for i, col in enumerate(FEATURE_COLS)
)

t0 = time.time()
cf_df = client.query(f'''
WITH clean_medians AS (
  SELECT
      {med_exprs}
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_dev`
  WHERE NOT is_dev_val AND is_fraud = FALSE
),
top_alerts AS (
  SELECT
    p.transaction_id,
    p.actual_fraud,
    p.adjusted_prob,
    s.* EXCEPT(transaction_id, is_fraud)
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_oot_all_log1p` AS p
  INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_oot` AS s USING (transaction_id)
  ORDER BY p.adjusted_prob DESC
  LIMIT 10
),
probes AS (
  SELECT
    CONCAT(r.transaction_id, '__', CAST(idx AS STRING)) AS probe_id,
    r.transaction_id,
    r.actual_fraud,
    r.adjusted_prob,
    idx,
    CASE idx
      {name_case}
      ELSE '__baseline__'
    END AS feature_name,
    CASE idx
      {raw_val_case}
      ELSE NULL
    END AS alert_val,
    CASE idx
      {med_val_case}
      ELSE NULL
    END AS clean_median,
    {probe_feat_sql}
  FROM top_alerts AS r
  CROSS JOIN clean_medians AS m
  CROSS JOIN UNNEST(GENERATE_ARRAY(-1, {len(FEATURE_COLS) - 1})) AS idx
),
scored AS (
  SELECT
    probe_id,
    COALESCE(
      (SELECT pr.prob FROM UNNEST(predicted_is_fraud_probs) AS pr WHERE LOWER(CAST(pr.label AS STRING)) = 'true'),
      0.0
    ) AS raw_prob
  FROM AI.PREDICT(
    (SELECT {feat_log_sql}, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_ctx_all_frauds`),
    (SELECT probe_id, {', '.join(FEATURE_COLS)} FROM probes),
    label_col => 'is_fraud',
    model => 'TabFM 1.1',
    n_ensembles => 4
  )
),
joined AS (
  SELECT
    p.transaction_id,
    p.actual_fraud,
    p.adjusted_prob,
    p.idx,
    p.feature_name,
    p.alert_val,
    p.clean_median,
    LN(LEAST(GREATEST(s.raw_prob, 1e-12), 1.0 - 1e-12)
       / (1.0 - LEAST(GREATEST(s.raw_prob, 1e-12), 1.0 - 1e-12))) AS raw_logit
  FROM probes AS p
  INNER JOIN scored AS s USING (probe_id)
),
base AS (
  SELECT transaction_id, raw_logit AS base_logit
  FROM joined
  WHERE idx = -1
)
SELECT
  j.transaction_id,
  j.actual_fraud,
  ROUND(j.adjusted_prob, 4) AS adjusted_prob,
  j.feature_name,
  ROUND(j.alert_val, 2) AS alert_val,
  ROUND(j.clean_median, 2) AS clean_median,
  ROUND(b.base_logit - j.raw_logit, 4) AS delta_logit
FROM joined AS j
INNER JOIN base AS b USING (transaction_id)
WHERE j.idx >= 0
ORDER BY j.adjusted_prob DESC, delta_logit DESC
''', job_config=NO_CACHE).to_dataframe()
cf_lat = round(time.time() - t0, 2)
print(f'Scored 190 counterfactual probes (10 alerts x 19) in {cf_lat}s.')

# Summarize Top-3 reason codes for the top 5 flagged OOT alerts
top_alert_ids = cf_df[['transaction_id', 'adjusted_prob']].drop_duplicates().head(5)['transaction_id'].tolist()
reason_rows = []
for tid in top_alert_ids:
    sub = cf_df[cf_df['transaction_id'] == tid].sort_values('delta_logit', ascending=False)
    top3 = sub.head(3)
    codes = '; '.join(
        f"{r.feature_name}={r.alert_val:g} (med {r.clean_median:g}, +{r.delta_logit:.2f})"
        for r in top3.itertuples()
    )
    reason_rows.append({
        'transaction_id': tid,
        'actual_fraud': bool(sub.iloc[0]['actual_fraud']),
        'adjusted_prob': float(sub.iloc[0]['adjusted_prob']),
        'top_3_reason_codes': codes,
    })
display(pd.DataFrame(reason_rows))

# Chart 3: Top-8 counterfactual log-odds reason codes for the highest-risk confirmed OOT alert
confirmed = cf_df[cf_df['actual_fraud'] == True]
focus_tid = confirmed.iloc[0]['transaction_id'] if not confirmed.empty else top_alert_ids[0]
focus_df = cf_df[cf_df['transaction_id'] == focus_tid].copy()
focus_df['abs_delta'] = focus_df['delta_logit'].abs()
plot_df = focus_df.sort_values('abs_delta', ascending=False).head(8).sort_values('delta_logit', ascending=True)

fig, ax = plt.subplots(figsize=(8.8, 4.0), dpi=120)
colors = ['#d93025' if v > 0 else '#1a73e8' for v in plot_df['delta_logit']]
labels = [
    f"{r.feature_name} ({r.alert_val:g} vs med {r.clean_median:g})"
    for r in plot_df.itertuples()
]
ax.barh(labels, plot_df['delta_logit'], color=colors, height=0.62)
ax.axvline(0.0, color='#5f6368', linewidth=1.0)
ax.set_title(
    f"Counterfactual Reason Codes for Alert {focus_tid} "
    f"(actual_fraud={bool(plot_df.iloc[0]['actual_fraud'])}, p_adj={plot_df.iloc[0]['adjusted_prob']:.4f})"
)
ax.set_xlabel('Log-odds contribution: logit(p_orig) - logit(p_without_feature)')
plt.tight_layout()
plt.show()
```

```python
# Queue-level segment drivers via 1:1 balanced AI.KEY_DRIVERS (Top 500 OOT alerts vs 500 clean reference rows)
t0 = time.time()
kd_df = client.query(f'''
WITH ranked AS (
  SELECT
    transaction_id,
    ROW_NUMBER() OVER (ORDER BY adjusted_prob DESC) AS rk
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_pred_oot_all_log1p`
),
balanced_cohort AS (
  SELECT
    (r.rk <= 500) AS is_tabfm_alert,
    1 AS alert_weight,
    IF(s.caller_id_mismatch_14d >= 1, '>=1', '0') AS caller_mismatch_14d,
    IF(s.call_center_alerts_30d >= 1, '>=1', '0') AS call_alert_30d,
    IF(s.profile_changes_14d >= 1, '>=1', '0') AS profile_edit_14d,
    IF(s.token_provisions_14d >= 1, '>=1', '0') AS token_prov_14d,
    IF(s.seconds_between_swipes <= 1800, '<=30m', '>30m') AS swipe_gap,
    IF(s.dist_between_swipes_mi >= 40.0, '>=40mi', '<40mi') AS swipe_jump
  FROM ranked AS r
  INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_rare_fraud_oot` AS s USING (transaction_id)
  WHERE r.rk <= 500 OR (r.rk > 500 AND MOD(r.rk, 199) = 0)
)
SELECT
  ARRAY_TO_STRING(drivers, ', ') AS alert_segment,
  CAST(metric_interest AS INT64) AS alerts_in_segment,
  CAST(metric_reference AS INT64) AS clean_ref_in_segment,
  ROUND(CAST(unexpected_difference AS FLOAT64), 1) AS unexpected_diff,
  ROUND(CAST(relative_difference AS FLOAT64), 2) AS relative_lift,
  ROUND(CAST(apriori_support AS FLOAT64), 3) AS support
FROM AI.KEY_DRIVERS(
  (SELECT * FROM balanced_cohort),
  metric_col => 'alert_weight',
  dimension_cols => ['caller_mismatch_14d', 'call_alert_30d', 'profile_edit_14d', 'token_prov_14d', 'swipe_gap', 'swipe_jump'],
  interest_label_col => 'is_tabfm_alert',
  min_apriori_support => 0.05
)
WHERE unexpected_difference > 0
  AND relative_difference >= 0.50
  AND ARRAY_TO_STRING(drivers, ',') != 'all'
ORDER BY unexpected_difference DESC
LIMIT 10
''').to_dataframe()
kd_lat = round(time.time() - t0, 2)
print(f'AI.KEY_DRIVERS surfaced {len(kd_df)} high-lift alert segments in {kd_lat}s:')
display(kd_df)
```

### 5e. Production scaling notes: wide schemas and multi-million-row sharding

Two structural limits govern taking this SQL pattern from `100,000` rows to multi-million-row daily payment logs:

- **Wide feature tables (`<= 128` features hard ceiling):** `TabFM 1.1` enforces a strict `128`-feature cap at query analysis time (`129` features fails immediately before billing). If your banking feature store holds `200+` velocity and account-history signals, pre-select the top `<= 128` columns (by mutual information, tree gain, or domain grouping) in a view or CTE before calling `AI.PREDICT`.
- **Multi-million-row batch scoring (`16`-way hash sharding):** Although `AI.PREDICT` can score large tables in one query, partitioning multi-million-row scoring tables into deterministic shards (`WHERE MOD(ABS(FARM_FINGERPRINT(transaction_id)), 16) = shard_id`) bounds per-job wall time and retry blast radius. Because each shard receives the same `<= 80,000`-row context, amortizing the context across hundreds of thousands of rows per shard keeps marginal token cost close to the linear per-row curve measured in Step 5c.

---
## Step 6 — Closing comparison and where to go next

First, print the consolidated live leaderboard across every TabFM configuration measured in Steps 2–5 on both `dev_val` (`10%` fraud) and `oot` (`0.025%` fraud with concept drift).

```python
summary_df = pd.DataFrame(benchmark_rows)
dev_summary = summary_df[summary_df['split'] == 'dev_val'][[
    'config', 'latency_s', 'roc_auc', 'pr_auc', 'ks', 'recall_top_1pct', 'brier', 'expected_frauds', 'flags_ge_0_50'
]].reset_index(drop=True)
oot_summary = summary_df[summary_df['split'] == 'oot'][[
    'config', 'latency_s', 'roc_auc', 'pr_auc', 'ks',
    'recall_top_1pct', 'recall_top_0_1pct', 'brier', 'expected_frauds', 'flags_ge_0_50'
]].reset_index(drop=True)

print('=== Live dev_val (4,000 rows, 10% fraud, 400 positives) Configurations ===')
display(dev_summary)
print('=== Live OOT (100,000 rows, 0.025% fraud, 25 positives) Configurations ===')
display(oot_summary)
```

### Decision table across measured TabFM configurations

Every metric below comes directly from this notebook's live BigQuery runs on `dev_val` (`4,000` rows, `400` frauds) and `oot` (`100,000` rows, `25` frauds with concept drift). In Step 2, `TabFM 1.1` ran `AI.EVALUATE` on `dev_val` in `2.58s` vs. `68.83s` for `TabFM 1.0` (`26.7x` faster), and only `TabFM 1.1` supports `n_ensembles`.

| Dimension | Naive uniform `10k` (`TabFM 1.1`) | `50/50` `4k` Raw (`TabFM 1.1`) | `50/50` `4k` + Bayes (`TabFM 1.1`) | All-Frauds `20k` + `LOG1P` + Bayes (`e=1`) | All-Frauds `20k` + `LOG1P` + Bayes (`e=4`, default) |
|---|---|---|---|---|---|
| **Context design** | Unstratified `10,000` rows (`2` frauds) | `2,000` frauds + `2,000` normals (`50%`) | `2,000` frauds + `2,000` normals (`50%`) | All `2,000` frauds + `18,000` normals (`10%`) + `LOG1P` | All `2,000` frauds + `18,000` normals (`10%`) + `LOG1P` |
| **`dev_val` PR-AUC / Brier** | `0.5469` / `0.098962` (`0` flags >= `0.50`) | `0.9126` / `0.043259` | `0.9126` / `0.019023` | `0.9045` / `0.020236` | `0.9043` / `0.020263` |
| **OOT Recall @ Top `1%` / `0.1%`** | Not run (collapsed on `dev_val`) | `0.72` / `0.60` | `0.72` / `0.60` | `0.80` / `0.68` | `0.84` / `0.68` |
| **OOT Brier / Expected frauds (vs. `25`)** | Collapsed | `0.037157` / `12452.47` (`3710` flags >= `0.50`) | `0.000190` / `18.03` (`1` flag >= `0.50`) | `0.000189` / `23.25` (`8` flags >= `0.50`) | `0.000183` / `23.63` (`10` flags >= `0.50`) |
| **Measured token spend (`gen_ai_stats`)** | `1x` (`n_ensembles => 1`) | `4x` (`n_ensembles => 4`) | `4x` (`n_ensembles => 4`) | `$0.1126` / `100k` OOT (`$1.10` / `1M` rows) | `$0.4506` / `100k` OOT (`$4.41` / `1M` rows; `e=8` = `$8.82`) |
| **Explainability** | None | None | Materialized table ready for `ML.METRICS` | Counterfactual `AI.PREDICT` + `AI.KEY_DRIVERS` | Counterfactual `AI.PREDICT` + `AI.KEY_DRIVERS` |
| **Best for** | Never use in production — shows why uniform sampling collapses on rare events | Rank-only prototyping when no threshold or expected-loss rule is applied | Fast `50/50` cold-start baseline with calibrated probabilities and zero training | High-volume full-table daily scans at the `e=1` cost knee (`4x` lower token spend) | Highest OOT tail recall (`84%` at Top `1%`), investigator triage, and Stage-2 cascade re-ranking |

### Where to go next: bridging to trained BigQuery ML models and a two-stage cascade

Zero-training `TabFM 1.1` shines when a new fraud vector appears overnight, a schema changes weekly, or a team needs a calibrated baseline in a single SQL query without a training lifecycle. When scoring tens of millions of transactions per day on a stable schema, however, paying per-token inference on the `99%` of obviously clean transactions is unnecessary.

In mature fraud systems, pair `TabFM 1.1` with trained BigQuery ML models in a **two-stage cascade** (implemented and benchmarked end-to-end on real card transactions in `bigquery-ml/workflows/two_stage_fraud_cascade` (`bigquery-ml/workflows/two_stage_fraud_cascade/`)):
1. **Stage 1 (fast BigQuery ML filter, pure slot cost):** Train a supervised `bigquery-ml/models/boosted_tree_classifier` (`BOOSTED_TREE_CLASSIFIER`) or import a deep tabular model via `bigquery-ml/models/imported` (`IMPORTED` ONNX models) to clear `99%` of routine traffic inside BigQuery at zero token spend (see `bigquery-ml/workflows/anomaly_fraud_detection` (`bigquery-ml/workflows/anomaly_fraud_detection/`) for unsupervised vs. supervised credit-card fraud comparisons).
2. **Stage 2 (`TabFM 1.1` grey-zone re-ranker, ~`100x` lower token spend):** Route only the `Top 1%` grey-zone transactions to `AI.PREDICT(..., model => 'TabFM 1.1', n_ensembles => 4)` conditioned on the freshest labeled frauds (up to `80,000` rows), then apply inline Bayes prior-odds adjustment and generate counterfactual reason codes on top alerts. Track ongoing feature drift and calibration with `bigquery-ml/functions/evaluation` (`ML.METRICS`) and `bigquery-ml/functions/model_monitoring` (`model_monitoring`).
