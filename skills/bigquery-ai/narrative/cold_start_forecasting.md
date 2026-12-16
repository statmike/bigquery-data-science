> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/workflows/cold_start_forecasting/cold_start_forecasting.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/cold_start_forecasting/cold_start_forecasting.ipynb)

# Cold-Start and Demand-Regime Forecasting — BigQuery AI Functions

Standard forecasting pipelines fail silently on two everyday retail catalog realities. First, intermittent and lumpy Stock-Keeping Units (SKUs) carry `40%` to `75%` zero-sale days, causing standard Mean Absolute Percentage Error (MAPE) to divide by zero or silently discard most of the calendar. Second, newly launched cold-start SKUs have `0` to `7` days of sales history, where univariate time-series models mistake a single week's seasonal swing for a linear trend.

This workflow solves both traps end-to-end inside BigQuery SQL. A reusable pre-flight query classifies every SKU using Syntetos-Boylan Classification (SBC) — Average Demand Interval (ADI) and Squared Coefficient of Variation (CV²) — while quarantining flatline and cold-start series. For newly launched SKUs, built-in `AI.EMBED` (`embeddinggemma-300m`, zero billed AI tokens) and `VECTOR_SEARCH` retrieve the top-`3` semantically matched mature donors to transfer weekly seasonality on Day `0`, blend observed launch levels via Empirical-Bayes shrinkage on Day `7`, and warm-start covariate-aware `AI.FORECAST` (`TimesFM 3.0`) with `80%` prediction intervals.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    CAT["<b>1. 24-SKU Catalog &amp; Sales</b><br/>20 mature (180d) + 4 launches (7d obs / 21d holdout)"]
    SBC["<b>2. SQL Pre-Flight Router</b><br/>active_days &lt; 14, STDDEV_POP = 0, ADI &amp; CV2"]
    CAT --> SBC

    FLAT["<b>Quarantine: Flatline</b><br/>All-zero or constant allocation<br/>(Exclude from donor pool)"]
    MAT["<b>Mature Active (18 SKUs)</b><br/>Smooth &amp; Erratic -> Forecasting<br/>Intermittent &amp; Lumpy -> WAPE/MASE"]
    COLD["<b>Cold-Start (&lt; 14d, 4 SKUs)</b><br/>AI.EMBED (embeddinggemma-300m)<br/>+ VECTOR_SEARCH top-3 donors"]

    SBC --> FLAT
    SBC --> MAT
    SBC --> COLD

    MAT -->|"18 active mature donors"| COLD
    COLD --> COMP["<b>3. 4-Way Launch Evaluation (Days 8-28)</b><br/>Flat Mean vs. Day-0 Donor vs. Day-7 EB<br/>vs. Warm-Start TimesFM 3.0 + Covariate"]
    COMP --> MATRIX["<b>4. Operational Routing Matrix</b><br/>WAPE, MASE, Bias, ML.METRICS &amp; Cleanup"]

    classDef data fill:#E8F0FE,stroke:#4285F4,color:#174EA6
    classDef warn fill:#FCE8E6,stroke:#EA4335,color:#A50E0E
    classDef ai fill:#E6F4EA,stroke:#34A853,color:#0D652D
    classDef eval fill:#FEF7E0,stroke:#F9AB00,color:#7A5A00
    class CAT,SBC data
    class FLAT warn
    class COLD,MAT ai
    class COMP,MATRIX eval
```

### Compared cold-start forecasting methods

All approaches evaluated on held-out launch days `8` through `28` are introduced once below and referenced by their short names throughout this notebook:

| Short name | History required | Mechanism in BigQuery SQL | Uncertainty bands & AI billing |
| :--- | :--- | :--- | :--- |
| **Flat Launch Mean** | Days `1–7` | Constant average of each launch SKU's first `7` observed days | Point only; `0` AI tokens (pure SQL) |
| **Day-0 Semantic Donor Transfer** | `0` days | Inverse-distance-weighted raw daily demand of top-`3` mature donors matched via `AI.EMBED` + `VECTOR_SEARCH` | Point only; `0` AI tokens (`embeddinggemma-300m` runs on BigQuery slots) |
| **Day-7 Empirical-Bayes Donor Scale** | Days `1–7` | Multiplies the top-`3` donors' normalized `donor_seasonal_index` by a shrunk Day-`1–7` level ratio `(n * obs_mean + k * donor_mean) / (n + k)` | Point only; `0` AI tokens (pure SQL) |
| **TimesFM 3.0 + Donor Covariate** | Days `1–7` + `56d` donor warm-start | `AI.FORECAST(..., model => 'TimesFM 3.0', future_covariate_cols => ['donor_seasonal_index'])` warm-started with `56` days of winsorized, level-aligned donor history | Native `80%` prediction intervals; meters `TimesFM-3.0` tokens in `gen_ai_stats` |
| **TimesFM 3.0 (Raw 7d Audit)** | Days `1–7` only | Identical `AI.FORECAST` call without donor warm-start history; diagnostic proving why `< 14`-day series must be warm-started | Native `80%` intervals; meters `TimesFM-3.0` tokens in `gen_ai_stats` |

### Walkthrough stages

1. **Generate the 24-SKU multi-regime catalog and run the Syntetos-Boylan pre-flight router** — build `workflow_csf_catalog` and `workflow_csf_sales` (`3,712` rows), run one reusable ~`20`-line SQL query computing `ADI`, `CV²`, flatline quarantine, and cold-start flags, prove live why `MAPE` fails on intermittent/lumpy series while volume-pooled Weighted Absolute Percentage Error (WAPE) and Mean Absolute Scaled Error (MASE) stay finite, and inspect the `4`-quadrant classification plot.
2. **Match cold-start SKUs to mature analog donors (`AI.EMBED` + `VECTOR_SEARCH`)** — embed all `24` SKU descriptions with built-in `embeddinggemma-300m` (`768` dimensions, `0` billed AI tokens verified in `gen_ai_stats`), run batch `VECTOR_SEARCH` (`top_k => 3`, cosine distance) against the `18` active mature non-flatline donors, and build each cold-start SKU's composite day-of-week `donor_seasonal_index` in SQL.
3. **Evaluate four cold-start strategies across held-out launch days `8–28`** — score all `4` launch SKUs (`84` evaluation points) with pooled `WAPE`, `MASE`, signed `Bias`, deterministic `ML.METRICS` (Mean Absolute Error, `MAE`, and Root Mean Squared Error, `RMSE`), live `TimesFM-3.0` token telemetry, and a `2`-panel launch trajectory comparison chart.
4. **Apply the regime-routing decision matrix and clean up resources** — summarize exact SQL routing rules across all `6` demand regimes, present the closing comparison table ending in a `**Best for**` row, and drop every `workflow_csf_*` table.

**Functions used:** `functions/ai_embed` (`AI.EMBED`) | `functions/vector_search` (`VECTOR_SEARCH`) | `functions/ai_forecast` (`AI.FORECAST`)

**Compare with BigQuery ML / AI:** `bigquery-ml/functions/evaluation` (`ML.METRICS`) | `workflows/timesfm_backtesting` (`TimesFM Backtesting`) | `bigquery-ml/workflows/arima_backtesting` (`ARIMA Backtesting`)

**Launch stage:** Built-in `AI.EMBED` (`embeddinggemma-300m`) and batch `VECTOR_SEARCH` are GA; multivariate `AI.FORECAST` (`TimesFM 3.0`, `target_cols`, `future_covariate_cols`) and `ML.METRICS` are Preview.

**Prerequisites:** `setup` (Setup guide) | `RESOURCES.md` (Function reference)

---
## Setup

Set your project and location, authenticate with Application Default Credentials (ADC), and ensure the shared `bq_ai_functions` dataset exists.

> Built-in `AI.EMBED` (`embeddinggemma-300m`), `VECTOR_SEARCH`, `AI.FORECAST`, and `ML.METRICS` all run on End-User Credentials (EUC) directly inside BigQuery — no Cloud resource connection, `CREATE MODEL`, or Vertex AI endpoint is required.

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
import time
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from google.api_core.exceptions import BadRequest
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

# Published reference token pricing (USD per 1M tokens)
TIMESFM3_INPUT_USD_PER_1M = 0.05
TIMESFM3_OUTPUT_USD_PER_1M = 0.20

# Track uncached BigQuery job IDs and latency for gen_ai_stats auditing
job_ledger: dict[str, dict[str, object]] = {}
```

---
## Step 1 — Build the 24-SKU multi-regime catalog and run the Syntetos-Boylan pre-flight classifier

Before choosing any forecasting model, every retail catalog needs a fast SQL triage step that separates well-behaved daily staples from sparse, erratic, flatline, and newly launched products. We begin by generating a deterministic `24`-SKU generic retail catalog (`workflow_csf_catalog`, zero brand names) and a `3,712`-row daily unit-sales table (`workflow_csf_sales`) anchored at a pre-flight cutoff date of `2026-02-08` (Sunday):

- **`20` mature SKUs (`180` daily observations each, `2025-08-13` through `2026-02-08`, `3,600` rows):** Twelve mature SKUs span four distinct product subcategories with realistic weekly demand signatures — **Commuter Coffee** (strong Mon–Fri weekday peak), **Trail & Camping** (strong Fri–Sun weekend spike), **Desk Ergonomics** (Mon–Wed early-week peak), and **Home Baking** (Thu–Sat entertaining peak). Eight additional mature SKUs represent erratic event supplies, intermittent replacement parts, lumpy commercial hardware, and two flatline edge cases (one discontinued all-zero SKU and one fixed-contract `5`-unit constant allocation).
- **`4` cold-start launch SKUs (`28` daily observations each, `2026-02-02` through `2026-03-01`, `112` rows):** One newly launched product enters each of the four seasonal subcategories. On cutoff date `2026-02-08`, each launch SKU has exactly `7` observed days (`2026-02-02` Mon through `2026-02-08` Sun) and `21` strictly held-out evaluation days (`2026-02-09` through `2026-03-01`, `84` total holdout rows). Each cold-start SKU shares its category's weekly seasonal shape while selling at a distinctly higher or lower daily volume than its mature category peers.

Every random draw uses `FARM_FINGERPRINT` so counts, regimes, and metrics reproduce identically across projects.

```python
catalog_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_catalog` AS
SELECT * FROM UNNEST([
  -- Archetype 1: Commuter Coffee & Morning Beverage Gear (Mon-Fri weekday peak)
  STRUCT('SKU-01' AS sku_id, 'Insulated Stainless Commuter Travel Mug 16oz' AS product_name,
         'Beverageware' AS category, 'Commuter Coffee' AS subcategory, 'Mid' AS price_tier,
         'Double-wall vacuum insulated stainless steel commuter coffee travel mug 16oz with leakproof flip lid for morning weekday office commute and hot espresso drinks.' AS description,
         'mature' AS cohort, 'coffee_weekday' AS archetype, 62.0 AS base_units, 1.00 AS nonzero_prob, 0.10 AS cv_noise, FALSE AS erratic_spike, FALSE AS is_zero_flat, FALSE AS is_const_flat),
  STRUCT('SKU-02', 'Single-Serve Pour-Over Coffee Dripper Kit',
         'Beverageware', 'Commuter Coffee', 'Mid',
         'Borosilicate glass single-serve pour-over coffee dripper carafe with stainless mesh filter for daily morning brew routine at home and office kitchen.',
         'mature', 'coffee_weekday', 48.0, 0.96, 0.18, FALSE, FALSE, FALSE),
  STRUCT('SKU-03', 'Compact Conical Burr Coffee Grinder Countertop',
         'Beverageware', 'Commuter Coffee', 'Upper',
         'Compact electric conical burr coffee bean grinder with 18 grind settings for weekday morning drip coffee, pour-over brewing, and commuter tumblers.',
         'mature', 'coffee_weekday', 36.0, 0.88, 0.24, FALSE, FALSE, FALSE),

  -- Archetype 2: Weekend Outdoor Trail & Camping Gear (Fri-Sun weekend peak)
  STRUCT('SKU-04', 'Ultralight 2-Person Backpacking Dome Tent',
         'Outdoor Recreation', 'Trail & Camping', 'Upper',
         'Weatherproof ultralight two-person backpacking dome tent with aluminum poles and rainfly built for weekend mountain trail camping and backcountry trips.',
         'mature', 'outdoor_weekend', 42.0, 0.92, 0.20, FALSE, FALSE, FALSE),
  STRUCT('SKU-05', 'Waterproof 35L Daypack Hiking Backpack',
         'Outdoor Recreation', 'Trail & Camping', 'Mid',
         'Ripstop nylon 35-liter waterproof hiking daypack backpack with hydration sleeve, hip belt, and trekking pole loops for weekend outdoor trail adventures.',
         'mature', 'outdoor_weekend', 58.0, 0.98, 0.14, FALSE, FALSE, FALSE),
  STRUCT('SKU-06', 'Rechargeable LED Camp Lantern and Headlamp Set',
         'Outdoor Recreation', 'Trail & Camping', 'Value',
         'USB-rechargeable waterproof LED camping lantern and trail headlamp combo pack for weekend tent camping, hiking paths, and outdoor backcountry nights.',
         'mature', 'outdoor_weekend', 50.0, 0.85, 0.28, FALSE, FALSE, FALSE),

  -- Archetype 3: Home Office & Desk Productivity Accessories (Mon-Wed early-week peak)
  STRUCT('SKU-07', 'Ergonomic Aluminum Laptop Riser Desk Stand',
         'Office Equipment', 'Desk Ergonomics', 'Mid',
         'Ventilated anodized aluminum ergonomic laptop riser desk stand raising notebook screens to eye level for comfortable workstation posture and desk productivity.',
         'mature', 'office_earlyweek', 74.0, 1.00, 0.12, FALSE, FALSE, FALSE),
  STRUCT('SKU-08', 'Wireless Low-Profile Mechanical Desk Keyboard',
         'Office Equipment', 'Desk Ergonomics', 'Upper',
         'Multi-device Bluetooth low-profile tactile mechanical keyboard with rechargeable battery built for quiet home office desk typing and daily workstation setup.',
         'mature', 'office_earlyweek', 64.0, 0.94, 0.22, FALSE, FALSE, FALSE),
  STRUCT('SKU-09', 'Dual-Display USB-C Workstation Docking Hub',
         'Office Equipment', 'Desk Ergonomics', 'Upper',
         'Compact aluminum USB-C desk docking station with dual 4K display output, Ethernet, and power delivery for home office laptop workstation setups.',
         'mature', 'office_earlyweek', 78.0, 0.94, 0.14, TRUE, FALSE, FALSE),

  -- Archetype 4: Weekend Home Baking & Kitchen Entertaining (Thu-Sat peak)
  STRUCT('SKU-10', 'Enameled Cast Iron Artisan Bread Dutch Oven 5qt',
         'Kitchen & Dining', 'Home Baking', 'Upper',
         'Heavy-duty 5-quart enameled cast iron Dutch oven pot with tight lid for crusty sourdough bread baking, weekend oven roasts, and kitchen entertaining.',
         'mature', 'baking_thusat', 38.0, 0.89, 0.26, FALSE, FALSE, FALSE),
  STRUCT('SKU-11', 'Heavy-Gauge Nonstick Sourdough Baking Sheet Set',
         'Kitchen & Dining', 'Home Baking', 'Mid',
         'Three-piece carbon steel nonstick rimmed baking sheet and loaf pan set engineered for even oven heat distribution during weekend pastry and bread baking.',
         'mature', 'baking_thusat', 50.0, 0.87, 0.16, TRUE, FALSE, FALSE),
  STRUCT('SKU-12', 'Digital Precision Kitchen Baking Scale and Mixing Bowls',
         'Kitchen & Dining', 'Home Baking', 'Mid',
         'Gram-accurate digital kitchen food baking scale paired with nested stainless steel mixing bowls for measuring flour, dough hydration, and pastry recipes.',
         'mature', 'baking_thusat', 44.0, 0.96, 0.14, TRUE, FALSE, FALSE),

  -- Additional Mature Erratic SKU (Event Supplies)
  STRUCT('SKU-13', 'Heavy-Duty Folding Utility Banquet Table 6ft',
         'Event Supplies', 'Commercial Furniture', 'Upper',
         'Six-foot blow-molded folding banquet utility table with steel locking legs purchased in variable bulk quantities for catering halls and trade exhibitions.',
         'mature', 'flat_weekly', 26.0, 0.84, 0.16, TRUE, FALSE, FALSE),

  -- Mature Intermittent SKUs (high ADI >= 1.32, low CV^2 < 0.49)
  STRUCT('SKU-14', 'Replacement True-HEPA Air Purifier Filter Cartridge',
         'Home Maintenance', 'Air Filtration', 'Value',
         'Three-stage replacement HEPA and activated carbon air purifier cartridge ordered periodically every few days for residential HVAC allergen maintenance.',
         'mature', 'flat_weekly', 4.5, 0.45, 0.62, FALSE, FALSE, FALSE),
  STRUCT('SKU-15', 'Braided Stainless Steel Dishwasher Water Supply Hose 6ft',
         'Plumbing Hardware', 'Appliance Parts', 'Value',
         'Burst-resistant braided stainless steel 6-foot dishwasher water supply inlet line with brass compression fittings for occasional appliance repair replacements.',
         'mature', 'flat_weekly', 3.5, 0.30, 0.78, FALSE, FALSE, FALSE),
  STRUCT('SKU-16', 'Multi-Fit Automotive Cabin Air Filter Two-Pack',
         'Auto Maintenance', 'Replacement Filters', 'Value',
         'Activated charcoal automotive cabin ventilation air filter replacement two-pack ordered intermittently for routine passenger vehicle service.',
         'mature', 'flat_weekly', 5.5, 0.56, 0.52, FALSE, FALSE, FALSE),

  -- Mature Lumpy SKUs (high ADI >= 1.32, high CV^2 >= 0.49)
  STRUCT('SKU-17', 'Commercial Outdoor Patio Propane Space Heater 48000 BTU',
         'Commercial Facilities', 'Heating Equipment', 'Upper',
         'Tall stainless steel 48000 BTU commercial patio propane heater bought infrequently in erratic multi-unit restaurant courtyard and hospitality restock orders.',
         'mature', 'flat_weekly', 3.5, 0.28, 0.24, TRUE, FALSE, FALSE),
  STRUCT('SKU-18', 'Industrial Warehouse Pallet Jack Polyurethane Wheel Kit',
         'Facility Hardware', 'Material Handling', 'Mid',
         'Heavy-load polyurethane steer and load roller wheel rebuild kit for warehouse pallet trucks ordered sporadically in irregular fleet maintenance batches.',
         'mature', 'flat_weekly', 4.5, 0.40, 0.26, TRUE, FALSE, FALSE),

  -- Mature Flatline Quarantine SKUs (STDDEV_POP = 0)
  STRUCT('SKU-19', 'Legacy 3G Cellular Signal Repeater Kit (Discontinued)',
         'Legacy Telecom', 'Discontinued', 'Upper',
         'Discontinued legacy 3G indoor cellular signal repeater amplifier unit delisted from active catalog with zero ongoing customer demand.',
         'mature', 'flat_weekly', 0.0, 0.0, 0.0, FALSE, TRUE, FALSE),
  STRUCT('SKU-20', 'Fixed-Contract Retail Shelf Price Label Cartridge',
         'Store Operations', 'Standing Allocation', 'Value',
         'Standing automated weekly store-operations replenishment cartridge shipped at a fixed constant daily allocation of exactly five units.',
         'mature', 'flat_weekly', 5.0, 1.0, 0.0, FALSE, FALSE, TRUE),

  -- 4 Cold-Start New Product Launches (7 observed days <= 2026-02-08, 21 held-out days > 2026-02-08)
  STRUCT('SKU-21', 'Ceramic-Lined Insulated Travel Coffee Tumbler 20oz',
         'Beverageware', 'Commuter Coffee', 'Mid',
         'Ceramic-coated vacuum insulated stainless coffee travel tumbler 20oz with splash-proof sip lid designed for daily weekday morning office commuters and hot brew.',
         'cold_start', 'coffee_weekday', 64.0, 1.0, 0.07, FALSE, FALSE, FALSE),
  STRUCT('SKU-22', 'Ultralight Carbon Fiber Collapsible Hiking Trekking Poles',
         'Outdoor Recreation', 'Trail & Camping', 'Mid',
         'Collapsible carbon fiber trekking poles with cork grips and carbide tips built for weekend mountain trail hiking, backpacking trips, and steep camp approaches.',
         'cold_start', 'outdoor_weekend', 34.0, 1.0, 0.07, FALSE, FALSE, FALSE),
  STRUCT('SKU-23', 'Vertical Ergonomic Wireless Desk Mouse Rechargeable',
         'Office Equipment', 'Desk Ergonomics', 'Mid',
         'Rechargeable Bluetooth vertical ergonomic mouse sculpted for neutral wrist alignment during daily home office desk work and laptop workstation productivity.',
         'cold_start', 'office_earlyweek', 92.0, 1.0, 0.07, FALSE, FALSE, FALSE),
  STRUCT('SKU-24', 'Silicone Pastry Mat and Stainless Dough Scraper Baking Kit',
         'Kitchen & Dining', 'Home Baking', 'Value',
         'Nonstick measurement-marked silicone pastry rolling mat paired with stainless bench dough scraper for weekend artisan sourdough bread baking and kitchen prep.',
         'cold_start', 'baking_thusat', 68.0, 1.0, 0.07, FALSE, FALSE, FALSE)
])
'''

sales_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS
WITH date_grid AS (
  SELECT
    c.*,
    d AS sale_date,
    EXTRACT(DAYOFWEEK FROM d) AS dow,  -- 1=Sun, 2=Mon, ..., 7=Sat
    d > DATE '2026-02-08' AS is_holdout
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_catalog` AS c
  CROSS JOIN UNNEST(
    IF(
      c.cohort = 'mature',
      GENERATE_DATE_ARRAY(DATE '2025-08-13', DATE '2026-02-08'),
      GENERATE_DATE_ARRAY(DATE '2026-02-02', DATE '2026-03-01')
    )
  ) AS d
),
seasonality AS (
  SELECT
    *,
    CASE archetype
      -- Weekly seasonal profiles averaging 1.00 across Mon-Sun
      WHEN 'coffee_weekday' THEN
        CASE dow WHEN 1 THEN 0.56 WHEN 2 THEN 1.24 WHEN 3 THEN 1.28 WHEN 4 THEN 1.22 WHEN 5 THEN 1.18 WHEN 6 THEN 1.00 WHEN 7 THEN 0.52 END
      WHEN 'outdoor_weekend' THEN
        CASE dow WHEN 1 THEN 1.48 WHEN 2 THEN 0.58 WHEN 3 THEN 0.54 WHEN 4 THEN 0.62 WHEN 5 THEN 0.86 WHEN 6 THEN 1.38 WHEN 7 THEN 1.54 END
      WHEN 'office_earlyweek' THEN
        CASE dow WHEN 1 THEN 0.48 WHEN 2 THEN 1.46 WHEN 3 THEN 1.42 WHEN 4 THEN 1.26 WHEN 5 THEN 1.04 WHEN 6 THEN 0.84 WHEN 7 THEN 0.50 END
      WHEN 'baking_thusat' THEN
        CASE dow WHEN 1 THEN 0.96 WHEN 2 THEN 0.56 WHEN 3 THEN 0.60 WHEN 4 THEN 0.82 WHEN 5 THEN 1.32 WHEN 6 THEN 1.44 WHEN 7 THEN 1.30 END
      ELSE 1.00
    END AS dow_mult,
    MOD(ABS(FARM_FINGERPRINT(CONCAT(sku_id, '|p|', CAST(sale_date AS STRING)))), 10000) / 10000.0 AS u_occur,
    MOD(ABS(FARM_FINGERPRINT(CONCAT(sku_id, '|z|', CAST(sale_date AS STRING)))), 10000) / 10000.0 AS u_noise,
    MOD(ABS(FARM_FINGERPRINT(CONCAT(sku_id, '|s|', CAST(sale_date AS STRING)))), 10000) / 10000.0 AS u_spike
  FROM date_grid
)
SELECT
  sku_id,
  cohort,
  sale_date,
  dow,
  is_holdout,
  CASE
    WHEN is_zero_flat THEN 0.0
    WHEN is_const_flat THEN base_units
    WHEN u_occur > nonzero_prob THEN 0.0
    ELSE ROUND(GREATEST(
      1.0,
      base_units * dow_mult
      * (1.0 + (u_noise - 0.5) * 2.0 * cv_noise)
      * IF(erratic_spike AND u_spike < 0.14, 3.8 + 1.4 * u_noise, 1.0)
    ), 1)
  END AS daily_units
FROM seasonality
'''

client.query(catalog_sql, job_config=NO_CACHE).result()
client.query(sales_sql, job_config=NO_CACHE).result()

summary_df = client.query(f'''
SELECT
  cohort,
  is_holdout,
  COUNT(DISTINCT sku_id) AS n_skus,
  COUNT(*) AS n_rows,
  MIN(sale_date) AS min_date,
  MAX(sale_date) AS max_date
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
GROUP BY cohort, is_holdout
ORDER BY cohort DESC, is_holdout
''').to_dataframe()

print('=== 24-SKU Sales Panel Split (Cutoff: 2026-02-08) ===')
display(summary_df)
```

### Reusable SQL Syntetos-Boylan (`ADI` / `CV²`) and pre-flight routing query

Next, we run a single reusable ~`20`-line SQL query (`workflow_csf_regimes`) strictly over pre-cutoff history (`NOT is_holdout`) to assign every SKU to one of six operational routing buckets:

- **Pre-flight gates run first:** Any SKU with fewer than `14` active days (`active_days < 14`) routes to **`Cold-Start`** even if its first week looks smooth. Any mature SKU with zero variance (`STDDEV_POP(daily_units) = 0`) routes to **`Flatline`** quarantine so dead or fixed-allocation products never waste model slots or pollute donor pools.
- **Syntetos-Boylan Classification (SBC) quadrants:** For active mature SKUs, **Average Demand Interval (ADI)** measures average calendar days between non-zero sales (`total_days / nonzero_days`, threshold `1.32`), while **Squared Coefficient of Variation (CV²)** measures demand-size volatility on non-zero days (`POWER(STDDEV_POP(nonzero_y) / AVG(nonzero_y), 2)`, threshold `0.49`). Crossing those two thresholds yields **`Smooth`**, **`Erratic`**, **`Intermittent`**, and **`Lumpy`**.

```python
# Reusable ~20-line SQL Syntetos-Boylan (ADI / CV^2) + Flatline + Cold-Start pre-flight router
regime_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_regimes` AS
WITH sbc AS (
  SELECT
    sku_id,
    COUNT(*) AS active_days,
    COUNTIF(daily_units > 0) AS nonzero_days,
    ROUND(100.0 * COUNTIF(daily_units = 0) / COUNT(*), 1) AS zero_share_pct,
    ROUND(AVG(daily_units), 2) AS mean_daily_units,
    ROUND(STDDEV_POP(daily_units), 3) AS std_all_days,
    SAFE_DIVIDE(COUNT(*), NULLIF(COUNTIF(daily_units > 0), 0)) AS adi,
    POWER(SAFE_DIVIDE(STDDEV_POP(IF(daily_units > 0, daily_units, NULL)),
                      AVG(IF(daily_units > 0, daily_units, NULL))), 2) AS cv2
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
  WHERE NOT is_holdout
  GROUP BY sku_id
)
SELECT
  c.sku_id, c.product_name, c.category, c.subcategory,
  s.active_days, s.nonzero_days, s.zero_share_pct, s.mean_daily_units, s.std_all_days,
  ROUND(s.adi, 3) AS adi,
  ROUND(s.cv2, 3) AS cv2,
  CASE
    WHEN s.active_days < 14 THEN 'Cold-Start'
    WHEN COALESCE(s.std_all_days, 0) = 0 THEN 'Flatline'
    WHEN s.adi < 1.32 AND s.cv2 < 0.49 THEN 'Smooth'
    WHEN s.adi < 1.32 AND s.cv2 >= 0.49 THEN 'Erratic'
    WHEN s.adi >= 1.32 AND s.cv2 < 0.49 THEN 'Intermittent'
    ELSE 'Lumpy'
  END AS demand_regime
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_catalog` AS c
JOIN sbc AS s USING (sku_id)
ORDER BY c.sku_id
'''
client.query(regime_sql, job_config=NO_CACHE).result()

regimes_df = client.query(f'SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_regimes` ORDER BY sku_id').to_dataframe()
regime_counts_df = client.query(f'''
SELECT
  demand_regime,
  COUNT(*) AS sku_count,
  ROUND(AVG(zero_share_pct), 1) AS avg_zero_pct,
  ROUND(AVG(adi), 2) AS avg_adi,
  ROUND(AVG(cv2), 3) AS avg_cv2
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_regimes`
GROUP BY demand_regime
ORDER BY CASE demand_regime
  WHEN 'Smooth' THEN 1 WHEN 'Erratic' THEN 2 WHEN 'Intermittent' THEN 3
  WHEN 'Lumpy' THEN 4 WHEN 'Flatline' THEN 5 ELSE 6 END
''').to_dataframe()

print('=== Pre-Flight Demand Regime Summary (24 SKUs) ===')
display(regime_counts_df)
print('=== Full 24-SKU Classification Table ===')
display(regimes_df[['sku_id', 'subcategory', 'active_days', 'zero_share_pct', 'mean_daily_units', 'adi', 'cv2', 'demand_regime']])
```

### Live proof: why `MAPE` breaks on Intermittent and Lumpy SKUs while `WAPE` and `MASE` stay finite

To verify why metric selection must follow the demand regime, we score a simple causal `4`-week same-weekday average across the trailing `28` pre-cutoff days (`2026-01-12` through `2026-02-08`) on all `18` active mature SKUs (`Smooth`, `Erratic`, `Intermittent`, and `Lumpy`):

1. **Raw Mean Absolute Percentage Error (`MAPE`, `ABS(y_true - y_hat) / y_true`):** First we run unguarded division directly in BigQuery on the `Intermittent` regime to confirm the live `400 Division by zero` failure triggered by zero-sale days.
2. **Non-zero-only `MAPE` (`SAFE_DIVIDE(..., NULLIF(y_true, 0))`):** The most common SQL workaround silently drops every `y_true = 0` row — hiding over-forecasting on zero-sale days and masking true unit error.
3. **Pooled Weighted Absolute Percentage Error (`WAPE`) and Mean Absolute Scaled Error (`MASE`):** Both metrics keep `100%` of zero-sale days, stay finite for every non-zero-volume SKU, and measure error on an actionable inventory scale (`MASE` scales each SKU's Mean Absolute Error, `MAE`, by its in-sample lag-`1` naive `MAE`).

```python
# 1. Live proof: unguarded MAPE throws a BigQuery Division by zero error on Intermittent SKUs
raw_mape_sql = f'''
WITH trailing_fc AS (
  SELECT
    r.demand_regime,
    s.sale_date,
    s.daily_units AS y_true,
    AVG(s.daily_units) OVER (
      PARTITION BY s.sku_id, s.dow
      ORDER BY UNIX_DATE(s.sale_date)
      ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
    ) AS y_hat
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_regimes` AS r USING (sku_id)
  WHERE r.demand_regime = 'Intermittent'
)
SELECT 100.0 * AVG(ABS(y_true - y_hat) / y_true) AS raw_mape_pct
FROM trailing_fc
WHERE sale_date >= DATE '2026-01-12'
'''
try:
    client.query(raw_mape_sql, job_config=NO_CACHE).result()
except BadRequest as exc:
    print('Unguarded MAPE on Intermittent SKUs ->', exc.message.splitlines()[0])

# 2. Side-by-side regime comparison: zero-day drop rate, nonzero-only MAPE, pooled WAPE, and MASE
mape_vs_wape_sql = f'''
WITH mature_eval AS (
  SELECT
    r.demand_regime,
    s.sku_id,
    s.sale_date,
    s.daily_units AS y_true,
    AVG(s.daily_units) OVER (
      PARTITION BY s.sku_id, s.dow
      ORDER BY UNIX_DATE(s.sale_date)
      ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING
    ) AS y_hat,
    ABS(s.daily_units - LAG(s.daily_units, 1) OVER (PARTITION BY s.sku_id ORDER BY s.sale_date)) AS d1_abs_diff
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_regimes` AS r USING (sku_id)
  WHERE r.demand_regime IN ('Smooth', 'Erratic', 'Intermittent', 'Lumpy')
),
in_sample_scale AS (
  SELECT sku_id, AVG(d1_abs_diff) AS in_sample_d1_mae
  FROM mature_eval
  WHERE sale_date < DATE '2026-01-12' AND d1_abs_diff IS NOT NULL
  GROUP BY sku_id
),
scored AS (
  SELECT e.*, m.in_sample_d1_mae
  FROM mature_eval AS e
  JOIN in_sample_scale AS m USING (sku_id)
  WHERE e.sale_date >= DATE '2026-01-12'
)
SELECT
  demand_regime,
  COUNT(DISTINCT sku_id) AS n_skus,
  COUNT(*) AS eval_days,
  COUNTIF(y_true = 0) AS zero_actual_days,
  ROUND(100.0 * COUNTIF(y_true = 0) / COUNT(*), 1) AS days_dropped_by_mape_pct,
  ROUND(100.0 * AVG(SAFE_DIVIDE(ABS(y_true - y_hat), NULLIF(y_true, 0))), 1) AS nonzero_only_mape_pct,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))), 1) AS wape_pct,
  ROUND(AVG(SAFE_DIVIDE(ABS(y_true - y_hat), in_sample_d1_mae)), 3) AS mase,
  ROUND(100.0 * SAFE_DIVIDE(SUM(IF(y_true = 0, ABS(y_hat), 0.0)), SUM(ABS(y_true - y_hat))), 1) AS zero_day_error_share_pct
FROM scored
GROUP BY demand_regime
ORDER BY CASE demand_regime
  WHEN 'Smooth' THEN 1 WHEN 'Erratic' THEN 2 WHEN 'Intermittent' THEN 3 ELSE 4 END
'''
mape_df = client.query(mape_vs_wape_sql, job_config=NO_CACHE).to_dataframe()
print('\n=== Trailing 28-Day Metric Behavior by Syntetos-Boylan Regime ===')
display(mape_df)
```

```python
# Chart 1: Four-Quadrant Syntetos-Boylan Scatter Plot (Full Plane + Zoomed Regular-Demand Cluster)
fig, (ax_full, ax_zoom) = plt.subplots(
    1, 2, figsize=(12.8, 5.4), dpi=130, gridspec_kw={'width_ratios': [1.35, 1.0]}
)

REGIME_STYLE = {
    'Smooth':       {'color': '#188038', 'edge': '#0d652d', 'marker': 'o', 'size': 72},
    'Erratic':      {'color': '#e37400', 'edge': '#b06000', 'marker': 's', 'size': 74},
    'Intermittent': {'color': '#1a73e8', 'edge': '#174ea6', 'marker': 'D', 'size': 72},
    'Lumpy':        {'color': '#d93025', 'edge': '#a50e0e', 'marker': '^', 'size': 86},
    'Flatline':     {'color': '#5f6368', 'edge': '#202124', 'marker': 'X', 'size': 92},
    'Cold-Start':   {'color': '#7b1fa2', 'edge': '#4a148c', 'marker': '*', 'size': 155},
}

plottable = regimes_df[regimes_df['adi'].notna() & regimes_df['cv2'].notna()].copy()

# --- Left Panel: Full 4-Quadrant Syntetos-Boylan Plane ---
ax_full.axvspan(0.76, 1.32, ymin=0.0, ymax=(0.49 + 0.08) / (1.26 + 0.08), color='#e6f4ea', alpha=0.45, zorder=0)
ax_full.axvspan(0.76, 1.32, ymin=(0.49 + 0.08) / (1.26 + 0.08), ymax=1.0, color='#fef7e0', alpha=0.55, zorder=0)
ax_full.axvspan(1.32, 4.15, ymin=0.0, ymax=(0.49 + 0.08) / (1.26 + 0.08), color='#e8f0fe', alpha=0.45, zorder=0)
ax_full.axvspan(1.32, 4.15, ymin=(0.49 + 0.08) / (1.26 + 0.08), ymax=1.0, color='#fce8e6', alpha=0.45, zorder=0)

ax_full.axvline(1.32, color='#3c4043', linestyle='--', linewidth=1.3, zorder=2)
ax_full.axhline(0.49, color='#3c4043', linestyle='--', linewidth=1.3, zorder=2)

for regime, st in REGIME_STYLE.items():
    sub = plottable[plottable['demand_regime'] == regime]
    if sub.empty:
        continue
    ax_full.scatter(
        sub['adi'], sub['cv2'],
        c=st['color'], edgecolors=st['edge'], marker=st['marker'],
        s=st['size'], linewidths=0.9, zorder=4, label=f"{regime} ({len(regimes_df[regimes_df['demand_regime'] == regime])})"
    )

# Quadrant labels in clear corners
ax_full.text(0.80, 1.22, 'ERRATIC\nADI < 1.32\nCV² ≥ 0.49', fontsize=8.3, fontweight='bold', color='#b06000', va='top')
ax_full.text(4.08, 1.22, 'LUMPY\n(ADI ≥ 1.32, CV² ≥ 0.49)', fontsize=8.5, fontweight='bold', color='#a50e0e', va='top', ha='right')
ax_full.text(4.08, -0.04, 'INTERMITTENT\n(ADI ≥ 1.32, CV² < 0.49)', fontsize=8.5, fontweight='bold', color='#174ea6', va='bottom', ha='right')
ax_full.text(1.36, 0.505, 'CV² = 0.49', fontsize=8, color='#3c4043', va='bottom')
ax_full.text(1.35, 0.36, 'ADI = 1.32', fontsize=8, color='#3c4043', rotation=90, va='center')

# Label Erratic, Intermittent, and Lumpy points cleanly on the full panel
full_offsets = {
    'SKU-09': (10, -2),
    'SKU-11': (10, -2),
    'SKU-12': (10, 2),
    'SKU-13': (10, -3),
    'SKU-14': (8, 5),
    'SKU-15': (-14, 10),
    'SKU-16': (8, -4),
    'SKU-17': (-18, 10),
    'SKU-18': (8, 4),
}
for sku_id, (dx, dy) in full_offsets.items():
    row = plottable[plottable['sku_id'] == sku_id].iloc[0]
    ax_full.annotate(
        sku_id, (row['adi'], row['cv2']),
        xytext=(dx, dy), textcoords='offset points',
        fontsize=8, color='#202124', fontweight='normal'
    )

# Dashed zoom box around the Smooth / Cold-Start / Constant-Flatline cluster
zoom_box = Rectangle((0.95, -0.04), 0.32, 0.30, fill=False, edgecolor='#4a148c', linestyle=':', linewidth=1.4, zorder=5)
ax_full.add_patch(zoom_box)
ax_full.annotate(
    'Zoomed at right\n(9 Smooth, 4 Cold-Start,\n1 Constant Flatline)',
    xy=(1.27, 0.24), xytext=(1.78, 0.34),
    fontsize=8, color='#4a148c', fontweight='normal',
    arrowprops=dict(arrowstyle='->', color='#4a148c', lw=1.0),
    bbox=dict(boxstyle='round,pad=0.3', facecolor='white', edgecolor='#ce93d8', alpha=0.95)
)

# Callout for all-zero quarantined SKU-19 (undefined ADI / CV^2)
ax_full.text(
    2.65, 0.78,
    'Off-chart Flatline Quarantine:\nSKU-19 (Discontinued 3G Repeater)\n100% zeros -> ADI & CV² undefined',
    fontsize=8, color='#3c4043', ha='center', va='center',
    bbox=dict(boxstyle='round,pad=0.38', facecolor='#f1f3f4', edgecolor='#5f6368', linewidth=1.0)
)

ax_full.set_xlim(0.76, 4.15)
ax_full.set_ylim(-0.08, 1.26)
ax_full.set_xlabel('Average Demand Interval (ADI = total_days / nonzero_days)')
ax_full.set_ylabel('Squared Coefficient of Variation (CV² on non-zero days)')
ax_full.set_title('Syntetos-Boylan Demand Regimes (24-SKU Catalog)', fontsize=11, fontweight='bold', pad=10)
ax_full.legend(loc='upper center', bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=True, facecolor='white', edgecolor='#dadce0', fontsize=8.5)

# --- Right Panel: Zoomed Regular-Demand Zone (Smooth + Cold-Start + Constant Flatline) ---
zoom_sub = plottable[(plottable['adi'] < 1.30) & (plottable['cv2'] < 0.26)].copy()
ax_zoom.set_facecolor('#f6fbf7')
for regime in ['Smooth', 'Flatline', 'Cold-Start']:
    st = REGIME_STYLE[regime]
    sub = zoom_sub[zoom_sub['demand_regime'] == regime]
    if sub.empty:
        continue
    ax_zoom.scatter(
        sub['adi'], sub['cv2'],
        c=st['color'], edgecolors=st['edge'], marker=st['marker'],
        s=st['size'] * 1.15, linewidths=0.9, zorder=4
    )

# Explicit non-overlapping offsets for every SKU in the dense Smooth + Cold-Start cluster
zoom_offsets = {
    'SKU-01': (9, 4),
    'SKU-02': (8, 4),
    'SKU-03': (8, -6),
    'SKU-04': (8, 3),
    'SKU-05': (9, 4),
    'SKU-06': (-16, 10),
    'SKU-07': (9, 4),
    'SKU-08': (8, -7),
    'SKU-10': (8, 4),
    'SKU-20': (10, 4),
    'SKU-21': (-46, -6),
    'SKU-22': (-46, 5),
    'SKU-23': (-46, -4),
    'SKU-24': (-46, 0),
}
for _, row in zoom_sub.iterrows():
    sid = row['sku_id']
    dx, dy = zoom_offsets.get(sid, (8, 3))
    col = '#4a148c' if row['demand_regime'] == 'Cold-Start' else ('#3c4043' if row['demand_regime'] == 'Flatline' else '#0d652d')
    weight = 'bold' if row['demand_regime'] != 'Smooth' else 'normal'
    label = f'{sid} (const)' if sid == 'SKU-20' else sid
    ax_zoom.annotate(
        label, (row['adi'], row['cv2']),
        xytext=(dx, dy), textcoords='offset points',
        fontsize=8, color=col, fontweight=weight
    )

ax_zoom.text(
    1.135, 0.025,
    'Pre-flight rule catches all 4 Cold-Start\nSKUs (active_days < 14) and SKU-20\n(STDDEV_POP = 0) before SBC routing',
    fontsize=8, color='#4a148c', ha='center', va='center',
    bbox=dict(boxstyle='round,pad=0.35', facecolor='white', edgecolor='#ce93d8', alpha=0.95)
)

ax_zoom.set_xlim(0.955, 1.255)
ax_zoom.set_ylim(-0.025, 0.245)
ax_zoom.set_xlabel('Average Demand Interval (ADI — zoomed)')
ax_zoom.set_ylabel('Squared Coefficient of Variation (CV² — zoomed)')
ax_zoom.set_title('Zoomed Smooth Zone: Cold-Start & Flatline Intercept', fontsize=11, fontweight='bold', pad=10)

plt.tight_layout()
plt.subplots_adjust(bottom=0.22)
plt.show()
```

Step 1's pre-flight query and Chart 1 surface three practical rules that prevent silent forecasting failures before any model runs:

- **Intercept `Cold-Start` and `Flatline` before SBC quadrants:** As the zoomed right panel of Chart 1 shows, all `4` new launches (`SKU-21` through `SKU-24`) sit inside the `Smooth` quadrant on Week-`1` `ADI` (`1.000`) and `CV²` (`0.088` to `0.169`), and fixed-allocation `SKU-20` sits at `ADI = 1.000`, `CV² = 0.000`. Checking `active_days < 14` and `STDDEV_POP(daily_units) = 0` first isolates all `4` cold-start SKUs and quarantines both flatline SKUs (`SKU-19` all-zero discontinued with undefined `ADI`/`CV²` and `SKU-20` fixed `5.00`-unit constant allocation) cleanly.
- **Why `MAPE` breaks on sparse regimes:** Running unguarded `MAPE` on `Intermittent` SKUs fails immediately in BigQuery with `division by zero: 0.6 / 0`. Switching to `SAFE_DIVIDE(..., NULLIF(y_true, 0))` avoids the crash only by silently dropping `56.0%` of `Intermittent` days (`47` of `84` days) and `73.2%` of `Lumpy` days (`41` of `56` days). That hides `47.4%` of total unit error on `Intermittent` SKUs and `53.4%` of total unit error on `Lumpy` SKUs, making a `98.7%`-WAPE `Intermittent` forecast appear as `52.0%` error and a `160.9%`-WAPE `Lumpy` forecast appear as `70.3%` error.
- **Why pooled `WAPE` and `MASE` stay reliable across all regimes:** Both metrics retain `100%` of zero-sale days and remain finite on every active cohort (`Smooth` `17.5%` WAPE / `0.447` MASE, `Erratic` `66.4%` / `0.952`, `Intermittent` `98.7%` / `0.779`, and `Lumpy` `160.9%` / `0.867`).

---
## Step 2 — Day-0 semantic analog donor matching (`AI.EMBED` + `VECTOR_SEARCH`)

On launch day (`Day 0`), a new SKU has zero sales history, and even by `Day 7` it has observed only a single calendar week — too short to separate weekly seasonality from trend. Rather than defaulting to a flat guess or manual category lookups, we transfer seasonal structure from semantically similar mature products purely in BigQuery SQL:

1. **In-BigQuery embeddings (`AI.EMBED` with `embeddinggemma-300m`):** Built-in `embeddinggemma-300m` (GA) produces `768`-dimension text embeddings directly on BigQuery slots with zero Vertex AI endpoint setup and zero billed AI tokens. We embed all `24` SKU descriptions (`category | subcategory | product_name (price_tier): description`) into `workflow_csf_embeddings`.
2. **Quarantine-aware donor pool (`workflow_csf_donor_pool`):** Using Step 1's regime table, we filter out both `Cold-Start` launches (`4` SKUs) and quarantined `Flatline` items (`2` SKUs), materializing the `18` active mature donor SKUs as the `VECTOR_SEARCH` base table.
3. **Batch `VECTOR_SEARCH` and inverse-distance seasonal profile:** We retrieve the `top_k => 3` closest mature donors (`distance_type => 'COSINE'`) for each of the `4` Cold-Start SKUs, compute each donor's median-robust normalized day-of-week seasonal index (`donor_dow_index`), and combine the top-`3` donors via inverse-distance weights (`1 / (cosine_distance + 0.05)`) into `workflow_csf_donor_profile`.

```python
# 2a. Embed all 24 SKU catalog descriptions with built-in embeddinggemma-300m (zero Vertex AI charges)
embed_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_embeddings` AS
SELECT
  c.sku_id,
  c.product_name,
  c.category,
  c.subcategory,
  c.price_tier,
  r.demand_regime,
  CONCAT(c.category, ' | ', c.subcategory, ' | ', c.product_name, ' (', c.price_tier, ' tier): ', c.description) AS catalog_text,
  (AI.EMBED(
    content => CONCAT(c.category, ' | ', c.subcategory, ' | ', c.product_name, ' (', c.price_tier, ' tier): ', c.description),
    model => 'embeddinggemma-300m'
  )).result AS embedding
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_catalog` AS c
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_regimes` AS r USING (sku_id)
'''
t0 = time.time()
embed_job = client.query(embed_sql, job_config=NO_CACHE)
embed_job.result()
embed_lat = round(time.time() - t0, 2)
job_ledger['AI.EMBED (24 SKUs · embeddinggemma-300m)'] = {
    'job_id': embed_job.job_id,
    'latency_s': embed_lat,
}

# Materialize the 18 active mature non-flatline donor embeddings (excluding Cold-Start and Flatline)
donor_pool_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_pool` AS
SELECT *
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_embeddings`
WHERE demand_regime NOT IN ('Cold-Start', 'Flatline')
'''
client.query(donor_pool_sql, job_config=NO_CACHE).result()

embed_check_df = client.query(f'''
SELECT
  COUNT(*) AS embedded_skus,
  MIN(ARRAY_LENGTH(embedding)) AS min_dims,
  MAX(ARRAY_LENGTH(embedding)) AS max_dims,
  COUNTIF(demand_regime NOT IN ('Cold-Start', 'Flatline')) AS active_mature_donors,
  COUNTIF(demand_regime = 'Flatline') AS quarantined_flatline_excluded,
  COUNTIF(demand_regime = 'Cold-Start') AS cold_start_queries
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_embeddings`
''').to_dataframe()
print(f'=== Embedding Verification ({embed_lat}s) ===')
display(embed_check_df)

# Verify gen_ai_stats telemetry for embeddinggemma-300m (filter statement_type != 'SCRIPT')
embed_stats_sql = f'''
SELECT
  STRING_AGG(DISTINCT REGEXP_EXTRACT(es.endpoint, r'[^/]+$'), ', ' ORDER BY REGEXP_EXTRACT(es.endpoint, r'[^/]+$')) AS endpoint_logged,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d)) AS prompt_tokens,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d)) AS candidates_tokens,
  ANY_VALUE(total_bytes_processed) AS bytes_processed,
  ANY_VALUE(total_slot_ms) AS slot_ms
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id = '{embed_job.job_id}'
  AND statement_type != 'SCRIPT'
GROUP BY job_id
'''
embed_stats_df = pd.DataFrame()
for _ in range(8):
    time.sleep(2)
    embed_stats_df = client.query(embed_stats_sql).to_dataframe()
    if len(embed_stats_df) >= 1:
        break
print('=== Live gen_ai_stats Telemetry — AI.EMBED (embeddinggemma-300m) ===')
display(embed_stats_df)
```

```python
# 2b. Batch VECTOR_SEARCH from the 4 Cold-Start SKUs against the 18 active mature non-flatline donors
matches_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_matches` AS
SELECT
  query.sku_id AS cold_sku_id,
  query.product_name AS cold_product_name,
  query.subcategory AS cold_subcategory,
  base.sku_id AS donor_sku_id,
  base.product_name AS donor_product_name,
  base.subcategory AS donor_subcategory,
  base.demand_regime AS donor_regime,
  ROUND(distance, 4) AS cosine_distance,
  ROUND(1.0 / (distance + 0.05), 4) AS inv_dist_weight
FROM VECTOR_SEARCH(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_pool`,
  'embedding',
  (SELECT sku_id, product_name, subcategory, embedding
   FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_embeddings`
   WHERE demand_regime = 'Cold-Start'),
  top_k => 3,
  distance_type => 'COSINE'
)
ORDER BY cold_sku_id, cosine_distance ASC
'''
client.query(matches_sql, job_config=NO_CACHE).result()

# 2c. Compute each donor's median-robust normalized day-of-week index and inverse-distance composite profile
profile_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile` AS
WITH donor_overall AS (
  SELECT
    sku_id AS donor_sku_id,
    AVG(daily_units) AS donor_mean_units,
    APPROX_QUANTILES(daily_units, 100)[OFFSET(50)] AS donor_median_units
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
  WHERE NOT is_holdout
  GROUP BY sku_id
),
donor_dow_raw AS (
  SELECT
    sku_id AS donor_sku_id,
    dow,
    AVG(daily_units) AS donor_dow_units,
    APPROX_QUANTILES(daily_units, 100)[OFFSET(50)] AS donor_dow_median
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
  WHERE NOT is_holdout
  GROUP BY sku_id, dow
),
donor_dow AS (
  SELECT
    donor_sku_id,
    dow,
    donor_dow_units,
    -- Median-based index protects weekly seasonality when a matched donor is Erratic
    SAFE_DIVIDE(donor_dow_median, AVG(donor_dow_median) OVER (PARTITION BY donor_sku_id)) AS donor_dow_index
  FROM donor_dow_raw
)
SELECT
  m.cold_sku_id,
  d.dow,
  CASE d.dow
    WHEN 1 THEN 'Sun' WHEN 2 THEN 'Mon' WHEN 3 THEN 'Tue' WHEN 4 THEN 'Wed'
    WHEN 5 THEN 'Thu' WHEN 6 THEN 'Fri' ELSE 'Sat'
  END AS day_name,
  ROUND(SAFE_DIVIDE(SUM(m.inv_dist_weight * d.donor_dow_units), SUM(m.inv_dist_weight)), 3) AS donor_weighted_units,
  ROUND(SAFE_DIVIDE(SUM(m.inv_dist_weight * d.donor_dow_index), SUM(m.inv_dist_weight)), 4) AS donor_seasonal_index,
  ROUND(SAFE_DIVIDE(SUM(m.inv_dist_weight * o.donor_mean_units), SUM(m.inv_dist_weight)), 3) AS donor_prior_mean
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_matches` AS m
JOIN donor_dow AS d USING (donor_sku_id)
JOIN donor_overall AS o USING (donor_sku_id)
GROUP BY m.cold_sku_id, d.dow
ORDER BY m.cold_sku_id, d.dow
'''
client.query(profile_sql, job_config=NO_CACHE).result()

matches_df = client.query(f'''
SELECT
  cold_sku_id, cold_subcategory, donor_sku_id, donor_product_name,
  donor_subcategory, donor_regime, cosine_distance, inv_dist_weight
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_matches`
ORDER BY cold_sku_id, cosine_distance
''').to_dataframe()

exact_hits = int((matches_df['cold_subcategory'] == matches_df['donor_subcategory']).sum())
print(f'=== Batch VECTOR_SEARCH Top-3 Mature Donors ({exact_hits}/{len(matches_df)} exact subcategory matches) ===')
display(matches_df)

profile_df = client.query(f'SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile` ORDER BY cold_sku_id, dow').to_dataframe()
dow_order = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
pivot_idx = profile_df.pivot(index='cold_sku_id', columns='day_name', values='donor_seasonal_index')[dow_order]
print('=== Composite Inverse-Distance Donor Seasonal Index (Mon-Sun, Mean = 1.00) ===')
display(pivot_idx)
```

`AI.EMBED` (`embeddinggemma-300m`) embeds all `24` catalog descriptions into `768`-dimension vectors directly inside BigQuery at `0` billed AI tokens (`EMBEDDINGGEMMA-300M` logged in `gen_ai_stats`, `6,489` bytes processed), and batch `VECTOR_SEARCH` retrieves `12/12` (`100%`) exact subcategory donor matches across the `4` new launches (cosine distances from `0.1405` for `SKU-21` -> `SKU-01` to `0.4607` for `SKU-24` -> `SKU-10`).

Inspecting the composite `donor_seasonal_index` table confirms that every product archetype's weekly shape transfers cleanly:

- **`SKU-21` (Commuter Coffee):** Peaks Monday through Thursday (`1.1689` to `1.2681`) and drops on weekends (`0.5232` Saturday, `0.5565` Sunday).
- **`SKU-22` (Trail & Camping):** Peaks Friday through Sunday (`1.3310` to `1.5360`) and drops Monday through Wednesday (`0.5439` to `0.6249`).
- **`SKU-23` (Desk Ergonomics):** Peaks Monday through Wednesday (`1.2714` to `1.4863`) and tapers sharply into the weekend (`0.4865` Saturday, `0.4738` Sunday).
- **`SKU-24` (Home Baking):** Peaks Thursday through Saturday (`1.3172` to `1.4458`) despite matching two `Erratic` donors (`SKU-11` and `SKU-12`), because taking each donor's day-of-week median (`APPROX_QUANTILES(..., 100)[OFFSET(50)]`) insulates the seasonal shape from bulk-order spikes.

---
## Step 3 — Four-way cold-start launch evaluation (held-out days `8` through `28`)

We now score all `4` newly launched Cold-Start SKUs across their `21` strictly held-out evaluation days (`2026-02-09` through `2026-03-01`, `4 × 21 = 84` evaluation points) using pooled Weighted Absolute Percentage Error (`WAPE`), Mean Absolute Scaled Error (`MASE`), signed `Bias`, and deterministic `ML.METRICS` (Mean Absolute Error `MAE` and Root Mean Squared Error `RMSE`) across four deployable cold-start approaches plus a live unbackfilled foundation-model audit:

1. **`Flat Launch Mean`:** Constant average of observed launch days `1–7` (`2026-02-02` through `2026-02-08`).
2. **`Day-0 Semantic Donor Transfer`:** Inverse-distance-weighted raw daily demand (`donor_weighted_units`) of the top-`3` mature donors — usable before a single unit sells.
3. **`Day-7 Empirical-Bayes Donor Scale`:** Multiplies each launch SKU's normalized `donor_seasonal_index` by a shrunk launch-level estimate `((n * obs_mean + k * donor_prior_mean) / (n + k))` with prior strength `k = 3` days (`70%` weight on the observed launch week, `30%` on the mature donor prior).
4. **`TimesFM 3.0 + Donor Covariate`:** Calls `AI.FORECAST(..., model => 'TimesFM 3.0', target_cols => ['daily_units'], future_covariate_cols => ['donor_seasonal_index'], horizon => 21, confidence_level => 0.80)` with days `8–28` `daily_units` masked to `NULL` and `donor_seasonal_index` populated. Crucially, to give the foundation transformer multi-week seasonal context while emitting native `80%` prediction intervals, we prepend `56` days (`8` weeks, `2025-12-08` through `2026-02-01`) of winsorized, Empirical-Bayes-aligned historical donor demand right before the `7` real launch days (`2026-02-02` through `2026-02-08`).
5. **`TimesFM 3.0 (Raw 7d Audit)`:** Runs the exact same `AI.FORECAST` query on ONLY the `7` observed launch days without donor warm-start history to test what happens when a foundation model receives less than two full seasonal cycles.

```python
# 3a. Warm-Start TimesFM 3.0 + Donor Covariate (56d winsorized level-aligned donor history + 7d launch + 21d NULL holdout)
timesfm_warm_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_pred_timesfm` AS
WITH launch_obs AS (
  SELECT sku_id, COUNT(*) AS n_obs, AVG(daily_units) AS obs_mean
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
  WHERE cohort = 'cold_start' AND NOT is_holdout
  GROUP BY sku_id
),
donor_overall AS (
  SELECT
    sku_id AS donor_sku_id,
    APPROX_QUANTILES(daily_units, 100)[OFFSET(50)] AS donor_median
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
  WHERE NOT is_holdout
  GROUP BY sku_id
),
donor_prior AS (
  SELECT cold_sku_id AS sku_id, AVG(donor_prior_mean) AS donor_prior_mean
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile`
  GROUP BY cold_sku_id
),
eb_scale AS (
  SELECT
    o.sku_id,
    (o.n_obs * o.obs_mean + 3.0 * d.donor_prior_mean) / (o.n_obs + 3.0) AS eb_level
  FROM launch_obs AS o
  JOIN donor_prior AS d USING (sku_id)
),
-- 56 days (8 weeks) of real historical donor sales (2025-12-08..2026-02-01), winsorized at 1.8x donor median
prelaunch_raw AS (
  SELECT
    m.cold_sku_id AS sku_id,
    s.sale_date,
    s.dow,
    SAFE_DIVIDE(
      SUM(m.inv_dist_weight * LEAST(s.daily_units, 1.8 * do.donor_median)),
      SUM(m.inv_dist_weight)
    ) AS winsor_donor_units
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_matches` AS m
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
    ON s.sku_id = m.donor_sku_id
   AND s.sale_date BETWEEN DATE '2025-12-08' AND DATE '2026-02-01'
  JOIN donor_overall AS do ON do.donor_sku_id = m.donor_sku_id
  GROUP BY m.cold_sku_id, s.sale_date, s.dow
),
prelaunch_backfill AS (
  SELECT
    r.sku_id,
    r.sale_date,
    -- Normalize winsorized backfill by its own 56-day average before scaling to the Day-7 EB launch level
    r.winsor_donor_units * SAFE_DIVIDE(
      e.eb_level,
      AVG(r.winsor_donor_units) OVER (PARTITION BY r.sku_id)
    ) AS daily_units,
    p.donor_seasonal_index
  FROM prelaunch_raw AS r
  JOIN eb_scale AS e USING (sku_id)
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile` AS p
    ON p.cold_sku_id = r.sku_id AND p.dow = r.dow
),
launch_and_future AS (
  SELECT
    s.sku_id,
    s.sale_date,
    IF(s.is_holdout, NULL, s.daily_units) AS daily_units,
    p.donor_seasonal_index
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile` AS p
    ON p.cold_sku_id = s.sku_id AND p.dow = s.dow
  WHERE s.cohort = 'cold_start'
),
warm_input AS (
  SELECT * FROM prelaunch_backfill
  UNION ALL
  SELECT * FROM launch_and_future
)
SELECT
  sku_id,
  DATE(sale_date) AS sale_date,
  daily_units.value AS y_hat,
  daily_units.prediction_interval_lower_bound AS y_lo,
  daily_units.prediction_interval_upper_bound AS y_hi,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT * FROM warm_input),
  target_cols => ['daily_units'],
  timestamp_col => 'sale_date',
  id_cols => ['sku_id'],
  model => 'TimesFM 3.0',
  horizon => 21,
  confidence_level => 0.80,
  future_covariate_cols => ['donor_seasonal_index']
)
'''

# 3b. Diagnostic audit: identical AI.FORECAST query on raw 7-day launch history with zero donor warm-start
timesfm_raw7_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_pred_timesfm_raw7` AS
WITH raw_input AS (
  SELECT
    s.sku_id,
    s.sale_date,
    IF(s.is_holdout, NULL, s.daily_units) AS daily_units,
    p.donor_seasonal_index
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile` AS p
    ON p.cold_sku_id = s.sku_id AND p.dow = s.dow
  WHERE s.cohort = 'cold_start'
)
SELECT
  sku_id,
  DATE(sale_date) AS sale_date,
  daily_units.value AS y_hat,
  daily_units.prediction_interval_lower_bound AS y_lo,
  daily_units.prediction_interval_upper_bound AS y_hi,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT * FROM raw_input),
  target_cols => ['daily_units'],
  timestamp_col => 'sale_date',
  id_cols => ['sku_id'],
  model => 'TimesFM 3.0',
  horizon => 21,
  confidence_level => 0.80,
  future_covariate_cols => ['donor_seasonal_index']
)
'''

run_checks = []
for label, tbl, sql in [
    ('TimesFM 3.0 + Donor Covariate', 'workflow_csf_pred_timesfm', timesfm_warm_sql),
    ('TimesFM 3.0 (Raw 7d Audit)', 'workflow_csf_pred_timesfm_raw7', timesfm_raw7_sql),
]:
    t0 = time.time()
    job = client.query(sql, job_config=NO_CACHE)
    job.result()
    lat = round(time.time() - t0, 2)
    job_ledger[label] = {'job_id': job.job_id, 'latency_s': lat}
    chk = client.query(f'''
    SELECT
      COUNT(*) AS rows_scored,
      COUNT(DISTINCT sku_id) AS n_skus,
      COUNTIF(ai_forecast_status = '') AS ok_empty_string,
      ROUND(MIN(y_hat), 2) AS min_y_hat,
      ROUND(MAX(y_hat), 2) AS max_y_hat
    FROM `{PROJECT_ID}.{DATASET_ID}.{tbl}`
    ''').to_dataframe().iloc[0]
    run_checks.append({'run': label, 'latency_s': lat, **chk.to_dict()})

print('=== AI.FORECAST Execution Checks (4 Cold-Start SKUs x 21 Days = 84 Rows) ===')
display(pd.DataFrame(run_checks))

# Audit live INFORMATION_SCHEMA.JOBS.gen_ai_stats across all 3 AI jobs (statement_type != 'SCRIPT')
job_case = '\n'.join(
    f"    WHEN '{meta['job_id']}' THEN '{name}'" for name, meta in job_ledger.items()
)
job_in = ', '.join(f"'{meta['job_id']}'" for meta in job_ledger.values())

telemetry_sql = f'''
SELECT
  CASE job_id
{job_case}
  END AS workflow_job,
  STRING_AGG(DISTINCT REGEXP_EXTRACT(es.endpoint, r'[^/]+$'), ', ' ORDER BY REGEXP_EXTRACT(es.endpoint, r'[^/]+$')) AS endpoints_logged,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d)) AS prompt_tokens,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d)) AS candidates_tokens,
  ANY_VALUE(total_bytes_processed) AS bytes_processed,
  ANY_VALUE(total_slot_ms) AS slot_ms
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({job_in})
  AND statement_type != 'SCRIPT'
GROUP BY job_id
ORDER BY workflow_job
'''
telemetry_df = pd.DataFrame()
for _ in range(10):
    time.sleep(2)
    telemetry_df = client.query(telemetry_sql).to_dataframe()
    if len(telemetry_df) >= len(job_ledger):
        break

telemetry_df['est_token_usd'] = (
    telemetry_df['prompt_tokens'] / 1_000_000.0 * TIMESFM3_INPUT_USD_PER_1M
    + telemetry_df['candidates_tokens'] / 1_000_000.0 * TIMESFM3_OUTPUT_USD_PER_1M
).round(6)
print('=== Live INFORMATION_SCHEMA.JOBS.gen_ai_stats Telemetry (All Workflow AI Jobs) ===')
display(telemetry_df)
```

```python
# Materialize unified held-out evaluation table across all 4 approaches + raw 7-day diagnostic
eval_table_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_csf_eval` AS
WITH launch_obs AS (
  SELECT sku_id, COUNT(*) AS n_obs, AVG(daily_units) AS obs_mean
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
  WHERE cohort = 'cold_start' AND NOT is_holdout
  GROUP BY sku_id
),
-- Scale MASE by each cold-start SKU's observed Day 1..7 lag-1 naive MAE
mase_scale AS (
  SELECT sku_id, AVG(ABS(daily_units - prev_day)) AS obs_d1_mae
  FROM (
    SELECT
      sku_id,
      daily_units,
      LAG(daily_units, 1) OVER (PARTITION BY sku_id ORDER BY sale_date) AS prev_day
    FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales`
    WHERE cohort = 'cold_start' AND NOT is_holdout
  )
  WHERE prev_day IS NOT NULL
  GROUP BY sku_id
),
stacked AS (
  SELECT
    'Flat Launch Mean' AS method,
    s.sku_id,
    s.sale_date,
    s.daily_units AS y_true,
    o.obs_mean AS y_hat,
    CAST(NULL AS FLOAT64) AS y_lo,
    CAST(NULL AS FLOAT64) AS y_hi
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN launch_obs AS o USING (sku_id)
  WHERE s.cohort = 'cold_start' AND s.is_holdout

  UNION ALL

  SELECT
    'Day-0 Semantic Donor Transfer',
    s.sku_id,
    s.sale_date,
    s.daily_units,
    p.donor_weighted_units,
    NULL,
    NULL
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile` AS p
    ON p.cold_sku_id = s.sku_id AND p.dow = s.dow
  WHERE s.cohort = 'cold_start' AND s.is_holdout

  UNION ALL

  SELECT
    'Day-7 Empirical-Bayes Donor Scale',
    s.sku_id,
    s.sale_date,
    s.daily_units,
    ((o.n_obs * o.obs_mean + 3.0 * p.donor_prior_mean) / (o.n_obs + 3.0)) * p.donor_seasonal_index,
    NULL,
    NULL
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN launch_obs AS o USING (sku_id)
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_donor_profile` AS p
    ON p.cold_sku_id = s.sku_id AND p.dow = s.dow
  WHERE s.cohort = 'cold_start' AND s.is_holdout

  UNION ALL

  SELECT
    'TimesFM 3.0 + Donor Covariate',
    s.sku_id,
    s.sale_date,
    s.daily_units,
    t.y_hat,
    t.y_lo,
    t.y_hi
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_pred_timesfm` AS t
    ON t.sku_id = s.sku_id AND t.sale_date = s.sale_date
  WHERE s.cohort = 'cold_start' AND s.is_holdout

  UNION ALL

  SELECT
    'TimesFM 3.0 (Raw 7d Audit)',
    s.sku_id,
    s.sale_date,
    s.daily_units,
    t.y_hat,
    t.y_lo,
    t.y_hi
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_pred_timesfm_raw7` AS t
    ON t.sku_id = s.sku_id AND t.sale_date = s.sale_date
  WHERE s.cohort = 'cold_start' AND s.is_holdout
)
SELECT
  st.*,
  m.obs_d1_mae
FROM stacked AS st
JOIN mase_scale AS m USING (sku_id)
'''
client.query(eval_table_sql, job_config=NO_CACHE).result()

# 1. Pooled WAPE, MASE, Signed Bias, and 80% Interval Coverage
leaderboard_df = client.query(f'''
SELECT
  method,
  COUNT(*) AS eval_points,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(AVG(SAFE_DIVIDE(ABS(y_true - y_hat), obs_d1_mae)), 3) AS mase,
  ROUND(100.0 * SAFE_DIVIDE(SUM(y_hat - y_true), SUM(ABS(y_true))), 2) AS bias_pct,
  ROUND(100.0 * AVG(IF(y_lo IS NOT NULL, IF(y_true BETWEEN y_lo AND y_hi, 1.0, 0.0), NULL)), 1) AS cov80_pct,
  ROUND(AVG(IF(y_lo IS NOT NULL, y_hi - y_lo, NULL)), 2) AS mean_width80
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_eval`
GROUP BY method
ORDER BY wape_pct ASC
''').to_dataframe()

# 2. Deterministic ML.METRICS regression verification (MAE, RMSE, Median AE, R^2) at zero AI token cost
ml_metrics_parts = []
for m_name in [
    'Day-7 Empirical-Bayes Donor Scale',
    'TimesFM 3.0 + Donor Covariate',
    'Day-0 Semantic Donor Transfer',
    'Flat Launch Mean',
    'TimesFM 3.0 (Raw 7d Audit)',
]:
    ml_metrics_parts.append(f'''
SELECT
  '{m_name}' AS method,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(SQRT(mean_squared_error), 2) AS rmse,
  ROUND(median_absolute_error, 2) AS median_ae,
  ROUND(r2_score, 4) AS r2_score
FROM ML.METRICS(
  (SELECT y_true, y_hat
   FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_eval`
   WHERE method = '{m_name}'),
  predicted_col => 'y_hat',
  actual_col => 'y_true',
  task_type => 'regression'
)''')
ml_metrics_df = client.query('\nUNION ALL\n'.join(ml_metrics_parts) + '\nORDER BY mae ASC').to_dataframe()

# 3. Per-SKU WAPE and Bias across the 4 Cold-Start SKUs (deployable methods)
per_sku_df = client.query(f'''
SELECT
  e.sku_id,
  c.subcategory,
  e.method,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(e.y_true - e.y_hat)), SUM(ABS(e.y_true))), 2) AS wape_pct,
  ROUND(100.0 * SAFE_DIVIDE(SUM(e.y_hat - e.y_true), SUM(ABS(e.y_true))), 2) AS bias_pct
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_eval` AS e
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_catalog` AS c USING (sku_id)
WHERE e.method != 'TimesFM 3.0 (Raw 7d Audit)'
GROUP BY e.sku_id, c.subcategory, e.method
ORDER BY e.sku_id, wape_pct ASC
''').to_dataframe()

print('=== Held-Out Cold-Start Leaderboard (Days 8-28, 4 SKUs x 21 Days = 84 Points) ===')
display(leaderboard_df)
print('=== Deterministic ML.METRICS Verification (MAE, RMSE, Median AE, R²) ===')
display(ml_metrics_df)
print('=== Per-SKU Held-Out WAPE & Signed Bias Breakdown ===')
display(per_sku_df.pivot(index=['sku_id', 'subcategory'], columns='method', values='wape_pct')[[
    'Flat Launch Mean', 'Day-0 Semantic Donor Transfer', 'Day-7 Empirical-Bayes Donor Scale', 'TimesFM 3.0 + Donor Covariate'
]])
```

```python
# Chart 2: Actual vs. Predicted Cold-Start Launch Trajectories (Days 1..28, Cutoff at Day 7)
traj_actual = client.query(f'''
SELECT
  s.sku_id,
  c.product_name,
  c.subcategory,
  s.sale_date,
  DATE_DIFF(s.sale_date, DATE '2026-02-02', DAY) + 1 AS launch_day,
  s.is_holdout,
  s.daily_units
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_sales` AS s
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_csf_catalog` AS c USING (sku_id)
WHERE s.sku_id IN ('SKU-21', 'SKU-22')
ORDER BY s.sku_id, s.sale_date
''').to_dataframe()

traj_preds = client.query(f'''
SELECT
  sku_id,
  method,
  DATE_DIFF(sale_date, DATE '2026-02-02', DAY) + 1 AS launch_day,
  y_hat,
  y_lo,
  y_hi
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_csf_eval`
WHERE sku_id IN ('SKU-21', 'SKU-22')
  AND method != 'TimesFM 3.0 (Raw 7d Audit)'
ORDER BY sku_id, method, sale_date
''').to_dataframe()

fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.8), dpi=130)

panels = [
    ('SKU-21', 'SKU-21: Commuter Coffee Tumbler 20oz (Mon–Fri Peak)'),
    ('SKU-22', 'SKU-22: Carbon Hiking Trekking Poles (Fri–Sun Peak)'),
]

METHOD_LINES = [
    ('Flat Launch Mean', '#80868b', ':', 1.7, 'None'),
    ('Day-0 Semantic Donor Transfer', '#e37400', '--', 1.8, 'None'),
    ('Day-7 Empirical-Bayes Donor Scale', '#1a73e8', '-', 2.1, 's'),
    ('TimesFM 3.0 + Donor Covariate', '#188038', '-', 2.2, '^'),
]

for ax, (sku_id, title) in zip(axes, panels):
    act = traj_actual[traj_actual['sku_id'] == sku_id]
    sub_p = traj_preds[traj_preds['sku_id'] == sku_id]

    # Shade observed launch week (Days 1..7)
    ax.axvspan(1, 7.5, color='#f1f3f4', alpha=0.65, zorder=0)
    ax.axvline(7.5, color='#3c4043', linestyle='--', linewidth=1.3, zorder=2)

    # Shaded 80% interval for TimesFM 3.0 + Donor Covariate
    tf_sub = sub_p[sub_p['method'] == 'TimesFM 3.0 + Donor Covariate']
    ax.fill_between(
        tf_sub['launch_day'], tf_sub['y_lo'], tf_sub['y_hi'],
        color='#188038', alpha=0.14, label='TimesFM 3.0 80% interval', zorder=1
    )

    # Observed + Actual trajectory
    ax.plot(
        act['launch_day'], act['daily_units'],
        color='#202124', linewidth=2.1, marker='o', markersize=4.0,
        label='Actual daily units', zorder=5
    )

    # 4 cold-start forecast trajectories on Days 8..28
    for m_name, col, ls, lw, mk in METHOD_LINES:
        ms = sub_p[sub_p['method'] == m_name]
        wape_val = float(
            per_sku_df[(per_sku_df['sku_id'] == sku_id) & (per_sku_df['method'] == m_name)]['wape_pct'].iloc[0]
        )
        plot_kwargs = {'color': col, 'linestyle': ls, 'linewidth': lw, 'zorder': 4}
        if mk != 'None':
            plot_kwargs.update({'marker': mk, 'markersize': 3.6, 'markevery': 2})
        ax.plot(ms['launch_day'], ms['y_hat'], label=f'{m_name} ({wape_val:.1f}% WAPE)', **plot_kwargs)

    peak_val = max(
        float(act['daily_units'].max()),
        float(sub_p['y_hat'].max()),
        float(tf_sub['y_hi'].max()),
    )
    y_max = peak_val * 1.24
    ax.set_ylim(0, y_max)
    ax.set_xlim(0.7, 28.5)
    ax.set_xticks([1, 4, 7, 11, 14, 18, 21, 25, 28])
    ax.set_xlabel('Launch day (Day 1 = Mon 2026-02-02 · Cutoff = Day 7)')
    ax.set_ylabel('Daily units sold')
    ax.set_title(title, fontsize=10.5, fontweight='bold', pad=10)

    # Non-overlapping annotations cleanly above the peak curves
    ax.text(4.2, y_max * 0.96, 'Observed\n(Days 1–7)', fontsize=8, color='#3c4043', ha='center', va='top')
    ax.text(8.2, y_max * 0.96, 'Held-out evaluation (Days 8–28)', fontsize=8, color='#3c4043', ha='left', va='top')
    ax.legend(
        loc='upper center', bbox_to_anchor=(0.5, -0.17), ncol=2,
        frameon=True, facecolor='white', framealpha=0.96, edgecolor='#dadce0', fontsize=7.6
    )

plt.tight_layout()
plt.subplots_adjust(bottom=0.28)
plt.show()
```

The Step 3 evaluation tables, deterministic `ML.METRICS` verification, `gen_ai_stats` telemetry, and Chart 2 reveal four concrete cold-start findings:

- **Day-`0` semantic transfer beats a flat launch average immediately:** Without seeing a single unit of launch sales, `Day-0 Semantic Donor Transfer` cuts pooled `WAPE` by `13.06` percentage points over `Flat Launch Mean` (`18.60%` vs. `31.66%`, `MASE` `1.148` vs. `1.820`, `ML.METRICS` `MAE` `11.96` vs. `20.36`, `R²` `0.8215` vs. `0.4230`) at `0` billed AI tokens. As Chart 2 shows, its remaining error comes strictly from volume-level mismatch (`-9.73%` aggregate bias — under-predicting high-volume `SKU-21` at `19.54%` WAPE and over-predicting lower-volume `SKU-22` at `30.39%` WAPE).
- **Seven days of launch data closes the level gap:** Blending observed Week-`1` volume with the mature donor prior (`Day-7 Empirical-Bayes Donor Scale`, `k = 3`) drives pooled `WAPE` down to **`5.08%`** (`-26.58` points vs. `Flat Launch Mean`), `MASE` to **`0.291`**, signed bias to `-3.11%`, and `ML.METRICS` `MAE` / `RMSE` to **`3.27` / `4.22`** (`R² = 0.9816`) with `0` AI forecast tokens.
- **Warm-started `TimesFM 3.0 + Donor Covariate` pairs strong accuracy with native `80%` uncertainty bands:** Prepending `56` days of winsorized, level-aligned donor history before the `7` real launch days brings `TimesFM 3.0 + Donor Covariate` to **`6.15%` WAPE** (`0.344` MASE, `-2.33%` bias — the lowest signed bias among seasonal transfer methods, `MAE = 3.96`, `RMSE = 5.31`, `R² = 0.9708`) and beats every other method on `SKU-21` (`3.59%` WAPE vs. `4.89%` for `Day-7 Empirical-Bayes Donor Scale`). It also provides `80%` prediction intervals (`95.2%` empirical coverage, `24.60` mean width) for `588` input and `84` output `TimesFM-3.0` tokens (`$0.000046` total).
- **Live anti-pattern proof (`TimesFM 3.0 (Raw 7d Audit)`):** Feeding only `7` raw launch days into `AI.FORECAST` without donor warm-start explodes pooled `WAPE` to **`161.50%`** (`MASE = 9.713`, `Bias = -98.33%`, `MAE = 103.85`, `RMSE = 144.20`, `R² = -20.5491`, minimum forecast `-312.45` units, `29.8%` coverage) even with `donor_seasonal_index` supplied (`140` input and `84` output tokens, `$0.000024`). Because a single Mon–Sun week looks like a linear ramp to an autoregressive transformer, Step 1's `active_days < 14` gate and donor warm-start bridge are essential before calling `TimesFM 3.0` on new launches.

---
## Step 4 — Regime-routing decision matrix and operational handoff

In production, cold-start transfer and Syntetos-Boylan Classification (`SBC` — Average Demand Interval `ADI` and Squared Coefficient of Variation `CV²`) work together as a single scheduled BigQuery routing layer. Every forecasting cycle runs `workflow_csf_regimes` first, assigns each SKU to the right SQL engine and accuracy metric (pooled Weighted Absolute Percentage Error `WAPE` and Mean Absolute Scaled Error `MASE` rather than Mean Absolute Percentage Error `MAPE`), and automatically graduates cold-start launches into mature rolling-origin backtesting once they cross `14` to `28` active days.

### Six-regime operational routing matrix

| Demand regime | SQL pre-flight condition | Evaluation metric | Recommended BigQuery engine | Operational pattern & sibling workflow |
| :--- | :--- | :--- | :--- | :--- |
| **Smooth** | `active_days >= 14`, `STDDEV_POP > 0`, `ADI < 1.32`, `CV² < 0.49` | Pooled `WAPE`, `MASE`, signed `Bias`, `80%` interval coverage | `AI.FORECAST` (`TimesFM 3.0`) or `ARIMA_PLUS` / `ARIMA_PLUS_XREG` | Multi-fold rolling-origin backtesting in `workflows/timesfm_backtesting` (`TimesFM Backtesting`) and `bigquery-ml/workflows/arima_backtesting` (`ARIMA Backtesting`) |
| **Erratic** | `active_days >= 14`, `STDDEV_POP > 0`, `ADI < 1.32`, `CV² >= 0.49` | Pooled `WAPE`, `MASE`, Winkler interval score | `TimesFM 3.0` with known-future promo covariates or `ARIMA_PLUS_XREG` | Model bulk/promo flags explicitly; winsorize outlier spikes before donating seasonal indices |
| **Intermittent** | `active_days >= 14`, `STDDEV_POP > 0`, `ADI >= 1.32`, `CV² < 0.49` | Pooled `WAPE` and `MASE` (never `MAPE`) | Weekly-aggregated `AI.FORECAST` / `ARIMA_PLUS` or SQL Croston / Syntetos-Boylan Approximation (`SBA`) baseline | Aggregate daily zeros to weekly cadence for replenishment; track cumulative bias over multi-week windows |
| **Lumpy** | `active_days >= 14`, `STDDEV_POP > 0`, `ADI >= 1.32`, `CV² >= 0.49` | Pooled `WAPE`, `MASE`, quantile service-level coverage | Weekly aggregation + quantile safety-stock buffers (`PERCENTILE_CONT`) | Avoid daily point-forecast chasing; size safety stock on empirical order-size quantiles |
| **Flatline** | `active_days >= 14` and `STDDEV_POP(daily_units) = 0` | Exception audit (zero-demand vs. fixed-allocation alert) | Quarantine (rule-based carry-forward `0` or constant contract quantity) | Exclude from `CREATE MODEL`, `AI.FORECAST`, and `VECTOR_SEARCH` donor pools |
| **Cold-Start** | `active_days < 14` | Pooled `WAPE`, `MASE`, signed `Bias` on launch weeks `2–4` | `AI.EMBED` (`embeddinggemma-300m`) + `VECTOR_SEARCH` -> Day-0 transfer -> Day-7 Empirical-Bayes -> Warm-start `TimesFM 3.0` | Graduate to mature `Smooth`/`Erratic` rolling-origin backtesting once `active_days >= 28` |

### Closing comparison across cold-start forecasting approaches

Every metric below comes directly from this notebook's live uncached BigQuery executions over held-out launch days `8` through `28` (`4` Cold-Start SKUs, `84` evaluation points):

| Dimension | Flat Launch Mean | Day-0 Semantic Donor Transfer | Day-7 Empirical-Bayes Donor Scale | TimesFM 3.0 + Donor Covariate | TimesFM 3.0 (Raw 7d Audit) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Sales history used** | Days `1–7` | `0` days (catalog text only) | Days `1–7` + top-`3` donors | Days `1–7` + `56d` donor warm-start | Days `1–7` only (no warm-start) |
| **Pooled `WAPE` / `MASE`** | `31.66%` / `1.820` | `18.60%` / `1.148` | **`5.08%` / `0.291`** | `6.15%` / `0.344` (`3.59%` on `SKU-21`) | `161.50%` / `9.713` |
| **Signed `Bias`** | `-0.26%` | `-9.73%` | `-3.11%` | **`-2.33%`** | `-98.33%` |
| **`ML.METRICS` `MAE` / `RMSE` / `R²`** | `20.36` / `23.60` / `0.4230` | `11.96` / `13.12` / `0.8215` | **`3.27` / `4.22` / `0.9816`** | `3.96` / `5.31` / `0.9708` | `103.85` / `144.20` / `-20.5491` |
| **`80%` Interval coverage / width** | Not returned | Not returned | Not returned | `95.2%` / `24.60` units | `29.8%` / `75.52` units |
| **Billed AI tokens (`gen_ai_stats`)** | `0` (pure SQL) | `0` (`embeddinggemma-300m` slots) | `0` (pure SQL + `embeddinggemma-300m`) | `588` in / `84` out (`$0.000046`) | `140` in / `84` out (`$0.000024`) |
| **Best for** | Minimum sanity benchmark to verify seasonal lift | Pre-launch Day-`0` buying and initial store allocation before sales exist | Sharpest zero-token daily point forecasts during launch weeks `1–3` | Launch forecasts requiring probabilistic `80%` safety-stock bands alongside donor seasonality | Anti-pattern audit showing why `< 14`-day launches must never bypass donor warm-start |
