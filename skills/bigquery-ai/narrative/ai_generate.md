> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_generate/ai_generate.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_generate/ai_generate.ipynb) · **SQL:** [`bigquery-ai/functions/ai_generate/ai_generate.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_generate/ai_generate.sql)

# AI.GENERATE — BigQuery AI Functions

`AI.GENERATE` is the simplest way to call a Gemini model from SQL. It's a **scalar function** — use it in SELECT, WHERE, or anywhere you'd use a regular function. No model creation required.

**What it does:** Sends a prompt to a Gemini model and returns generated text or structured output.

**When to use it:**
- You want to call Gemini from SQL with minimal setup
- You need free-form text generation or structured output with typed columns
- You're working with Gemini models only (for Claude/Llama/Mistral, use `functions/ai_generate_text` (`AI.GENERATE_TEXT`))

**Alternatives:**
- `functions/ai_generate_text` (`AI.GENERATE_TEXT`) — table-valued function, supports non-Gemini models, requires `CREATE MODEL`
- `functions/ai_if` (`AI.IF`), `functions/ai_score` (`AI.SCORE`), `functions/ai_classify` (`AI.CLASSIFY`) — simplified interfaces for common tasks with auto-optimized prompts
- `functions/ai_generate_bool` (`AI.GENERATE_BOOL`), `functions/ai_generate_double` (`AI.GENERATE_DOUBLE`), `functions/ai_generate_int` (`AI.GENERATE_INT`) — typed scalar variants returning `BOOL`, `FLOAT64`, `INT64`

**Multimodal:** Supports document, image, and video input via `reference/unstructured-data-infrastructure.md#objectref-and-objectrefruntime-schema-reference` (ObjectRef). Pass a STRUCT prompt with `ObjectRef` fields to analyze unstructured data from Cloud Storage.

**Thinking:** Supports extended reasoning via `model_params` — use `thinking_level` (`"LOW"`, `"MEDIUM"`, `"HIGH"` on Gemini 3.x and Gemini 4 models `gemini-3.8-flash`, `gemini-4-argon`, `gemini-4-carbon`, and `gemini-4-hydrogen`; legacy Gemini 2.5 models used `thinking_budget`) to control reasoning depth.

**Featured in:** `workflows/content_analysis` (Content Analysis Pipeline) | `workflows/data_enrichment` (Data Enrichment) | `workflows/rag_pipeline` (RAG Pipeline) | `workflows/document_intelligence` (Document Intelligence) | `workflows/content_moderation` (Content Moderation) | `workflows/multimodal_analysis` (Multimodal Analysis) | `workflows/document_rag` (Document RAG Pipeline) | `workflows/metric_diagnostics` (Metric Diagnostics) | `workflows/tabular_prediction` (Zero-Shot Tabular Prediction) | `workflows/claims_adjustment` (Insurance Claims Adjustment)

**Cross-domain workflow:** `bigquery-ml/workflows/unstructured_feature_store` (Unstructured Feature Store & Point-in-Time Embeddings) — extracts typed escalation signals (`severity_score`, `mentions_cancellation_risk`, `topic`) on deduplicated support notes via `gemini-3.8-flash` (`output_schema`) and joins them point-in-time with tabular telemetry into a `BOOSTED_TREE_CLASSIFIER`.

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-generate) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate, and create a temporary dataset for this notebook.

> `AI.GENERATE` doesn't require a connection or model — it uses end-user credentials and defaults to `gemini-3.5-flash-lite` (pin `endpoint => 'gemini-3.8-flash'`, `'gemini-4-argon'`, `'gemini-4-carbon'`, or `'gemini-4-hydrogen'` for reproducible production behavior). The [multimodal examples](#examples--multimodal-with-objectref) later in this notebook add a connection for GCS access. See the `setup` (Setup Reference) for details.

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
CONNECTION_ID = 'bq_ai_functions'  # Cloud resource connection (used by multimodal examples)
BUCKET = PROJECT_ID  # GCS bucket (same name as project)
```

### Environment

> **Already set up the project environment?** The cell below is a no-op — packages are already in your kernel. See the `setup` (Setup Reference) for details.
>
> **Running standalone** (Colab, Colab Enterprise, Vertex AI Workbench)? The cell below installs required packages into your current kernel.

```python
from google.cloud import bigquery
import pandas as pd

client = bigquery.Client(project=PROJECT_ID)
pd.set_option('display.max_colwidth', None)

# Create the shared dataset (idempotent)
dataset_ref = bigquery.DatasetReference(PROJECT_ID, DATASET_ID)
dataset = bigquery.Dataset(dataset_ref)
dataset.location = LOCATION
client.create_dataset(dataset, exists_ok=True)
print(f'Dataset {PROJECT_ID}.{DATASET_ID} ready')

# Register %%bigquery cell magic (auto-loaded in Colab, needed elsewhere)
%load_ext bigquery_magics
```

### Schema helper — Pydantic to BigQuery

For simple schemas, you can write the `output_schema` string directly. For complex schemas with descriptions, array types, and many fields, defining a Pydantic model is cleaner and less error-prone.

This helper converts a Pydantic `BaseModel` to the formats that `AI.GENERATE` (SQL string) and BigFrames (dict) expect.

```python
from pydantic import BaseModel, Field
from typing import get_origin, get_args

# Python type → BigQuery type
_BQ_TYPES = {str: 'STRING', int: 'INT64', float: 'FLOAT64', bool: 'BOOL'}

def _bq_type(annotation) -> str:
    """Map a Python type annotation to a BigQuery type string."""
    if get_origin(annotation) is list:
        inner = _BQ_TYPES[get_args(annotation)[0]]
        return f'ARRAY<{inner}>'
    return _BQ_TYPES[annotation]

def bq_schema(model: type[BaseModel]) -> str:
    """Convert a Pydantic model to a BigQuery output_schema string.

    Supports str, int, float, bool, and list[T].
    Field descriptions become OPTIONS(description = '...').
    """
    fields = []
    for name, info in model.model_fields.items():
        field_str = f'{name} {_bq_type(info.annotation)}'
        if info.description:
            field_str += f" OPTIONS(description = '{info.description}')"
        fields.append(field_str)
    return ', '.join(fields)

def bf_schema(model: type[BaseModel]) -> dict[str, str]:
    """Convert a Pydantic model to a BigFrames output_schema dict."""
    return {name: _bq_type(info.annotation) for name, info in model.model_fields.items()}
```

---
## Examples — SQL

Progressive examples from simplest to most advanced. Each cell adds one new concept.

### 1. Simplest possible call

`AI.GENERATE` takes a prompt string and returns a STRUCT. Access the generated text with `.result`.

```python
query = """
SELECT
  (AI.GENERATE('What is BigQuery?')).result AS answer
"""
df = client.query(query).to_dataframe()
print(df.iloc[0]['answer'])
```

### 2. Using column values in prompts

Use `CONCAT` to build prompts from column values. `AI.GENERATE` runs once per row.

```python
query = """
SELECT
  city,
  (AI.GENERATE(
    CONCAT('What country is ', city, ' in? Answer in one word.')
  )).result AS country
FROM UNNEST(['Tokyo', 'Paris', 'Nairobi', 'Lima', 'Sydney']) AS city
"""
client.query(query).to_dataframe()
```

### 3. Accessing the full response

`AI.GENERATE` returns a STRUCT with three fields:
- `.result` — the generated text (STRING)
- `.full_response` — the complete API response (JSON)
- `.status` — error message if failed, empty if successful (STRING)

```python
import json

query = """
SELECT AI.GENERATE('Explain cloud computing in one sentence.') AS response
"""
df = client.query(query).to_dataframe()

print('result:', df.iloc[0]['response']['result'])
print('status:', repr(df.iloc[0]['response']['status']))

# Explore the full_response JSON structure
full = json.loads(df.iloc[0]['response']['full_response'])
print('\nfull_response keys:', list(full.keys()))
if 'candidates' in full:
    print('candidate keys:', list(full['candidates'][0].keys()))
if 'usageMetadata' in full:
    print('usage:', full['usageMetadata'])
```

### 4. Specifying an endpoint

Override the default model (`gemini-3.5-flash-lite`) with any current GA Gemini 3.x or Gemini 4 model:
- `'gemini-3.8-flash'` — Preferred Flash default (`$0.75 / $3.75` per 1M input/output tokens through Dec 31, 2026; supports custom `temperature`)
- `'gemini-4-argon'` — Preferred Pro / frontier reasoning default (`$2.00 / $10.00` through Nov 30, 2026; `$4.00 / $20.00` Dec 1+)
- `'gemini-4-carbon'` (GA `2026-11-10`) — Frontier / Pro reasoning model alongside `gemini-4-argon` (`$2.00 / $10.00` through Nov 30, 2026; `$4.00 / $20.00` Dec 1+)
- `'gemini-4-hydrogen'` (GA `2026-11-12`) — Gemini 4 speed & efficiency model for everyday coding, agentic workflows, multimodal analysis, and tool use (`$1.50 / $7.50` per 1M input/output tokens; `65,536` max output tokens per segment)
- `'gemini-4-neon'` (GA `2026-11-19`) — Latest GA Gemini 4 reasoning & synthesis endpoint

```python
query = """
SELECT
  endpoint,
  JSON_VALUE(resp.full_response, '$.model_version') AS model_version,
  resp.result AS haiku
FROM UNNEST([
  STRUCT(
    'gemini-3.8-flash' AS endpoint,
    AI.GENERATE('Write a haiku about data warehouses.', endpoint => 'gemini-3.8-flash') AS resp
  ),
  STRUCT(
    'gemini-4-argon',
    AI.GENERATE('Write a haiku about data warehouses.', endpoint => 'gemini-4-argon')
  ),
  STRUCT(
    'gemini-4-carbon',
    AI.GENERATE('Write a haiku about data warehouses.', endpoint => 'gemini-4-carbon')
  ),
  STRUCT(
    'gemini-4-hydrogen',
    AI.GENERATE('Write a haiku about data warehouses.', endpoint => 'gemini-4-hydrogen')
  ),
  STRUCT(
    'gemini-4-neon',
    AI.GENERATE('Write a haiku about data warehouses.', endpoint => 'gemini-4-neon')
  )
])
"""
client.query(query).to_dataframe()
```

### 5. Structured output with `output_schema`

Provide an `output_schema` to get typed columns instead of free-form text. The `result` field is replaced by your custom schema fields.

```python
query = """
SELECT
  animal,
  result.habitat,
  result.average_lifespan_years,
  result.is_endangered
FROM
  UNNEST(['Eagle', 'Salmon', 'Cobra']) AS animal,
  UNNEST([
    AI.GENERATE(
      CONCAT('Give me facts about: ', animal),
      output_schema => 'habitat STRING, average_lifespan_years INT64, is_endangered BOOL'
    )
  ]) AS result
"""
client.query(query).to_dataframe()
```

### 6. Structured output with Pydantic schemas

For complex schemas with descriptions and array types, define a Pydantic model and convert it with `bq_schema()`. `Field(description=...)` maps to BigQuery's `OPTIONS(description = '...')`.

```python
class ProductAnalysis(BaseModel):
    category: str = Field(description='Product category like Electronics, Apparel, Kitchen')
    price_range_usd: str = Field(description='Estimated price range like $50-$100')
    key_features: list[str] = Field(description='Top 3 selling points')
    needs_batteries: bool = Field(description='Whether the product typically requires batteries')

# See what the converter produces
print(bq_schema(ProductAnalysis))
```

```python
output_schema = bq_schema(ProductAnalysis)

query = f'''
SELECT
  product,
  result.category,
  result.price_range_usd,
  result.key_features,
  result.needs_batteries
FROM
  UNNEST(['laptop', 'running shoes', 'espresso machine']) AS product,
  UNNEST([
    AI.GENERATE(
      CONCAT('Analyze this product for an e-commerce listing: ', product),
      output_schema => """{output_schema}"""
    )
  ]) AS result
'''
client.query(query).to_dataframe()
```

### 7. Controlling generation with `model_params`

`model_params` accepts any field from the [Gemini `generateContent` request body](https://cloud.google.com/vertex-ai/generative-ai/docs/model-reference/gemini#request_body) (except `contents`). Common uses: `temperature`, `top_p`, `max_output_tokens`.

> **Gemini 4 sampling note:** All three Gemini 4 models (`gemini-4-argon`, `gemini-4-carbon`, `gemini-4-hydrogen`) ignore custom sampling parameters (`temperature`, `top_p`, `top_k`). Pin `endpoint => 'gemini-3.8-flash'` when custom `temperature` control is required.

```python
query = """
SELECT
  (AI.GENERATE(
    'Invent a creative name for a new coffee shop. Just the name, nothing else.',
    endpoint => 'gemini-3.8-flash',
    model_params => JSON '{"generation_config": {"temperature": 1.5, "max_output_tokens": 50}}'
  )).result AS creative_name
"""
df = client.query(query).to_dataframe()
print(df.iloc[0]['creative_name'])
```

### 8. Thinking configuration (`thinking_level`)

Gemini 3.x (`gemini-3.8-flash`) and Gemini 4 (`gemini-4-argon`, `gemini-4-carbon`, `gemini-4-hydrogen`, `gemini-4-neon`) models support extended internal reasoning before responding:
- **Unified context & sampling:** All four Gemini 4 models share a unified `1,048,576`-token input+output context window, ignore custom sampling parameters (`temperature`, `top_p`, `top_k`), and configure reasoning via `thinking_config.thinking_level` instead of `thinking_budget`.
- **Supported `thinking_level` values in BigQuery SQL `model_params`:** `"LOW"`, `"MEDIUM"` (default), and `"HIGH"` are accepted on all four Gemini 4 models (`gemini-4-argon`, `gemini-4-carbon`, `gemini-4-hydrogen`, `gemini-4-neon`).
- **Empirical validation behavior (`"XHIGH"` / `"MINIMAL"` / `thinking_budget`):** Even though the Vertex AI Gemini 4 Hydrogen model card lists `"XHIGH"`, BigQuery's SQL `model_params` `GenerateContent` proto validator currently rejects both `"MINIMAL"` and `"XHIGH"` (as well as `thinking_budget`) at query analysis time (`400 The model_params is invalid and does not conform to the GenerateContent request body`).

> **FinOps telemetry (`gen_ai_stats`):** Because Gemini 4 reasoning tokens (`thoughts_token_count`) bill at output token rates—even on short prompts—audit exact job-level input, candidate, and thoughts tokens in `region-us.INFORMATION_SCHEMA.JOBS.gen_ai_stats` (`WHERE statement_type != 'SCRIPT'`), as demonstrated below. Note also that while `XHIGH` is rejected at SQL analysis time, passing `MINIMAL` or `thinking_budget` to `gemini-4-neon` fails per-row at Vertex runtime (`status` = `INVALID_ARGUMENT`).

```python
query = """
SELECT
  endpoint,
  thinking_level,
  INT64(JSON_QUERY(resp.full_response, '$.usage_metadata.thoughts_token_count')) AS thoughts_tokens,
  resp.result AS answer
FROM UNNEST([
  STRUCT(
    'gemini-4-argon' AS endpoint,
    'LOW' AS thinking_level,
    AI.GENERATE(
      'What is the sum of all prime numbers less than 50?',
      endpoint => 'gemini-4-argon',
      model_params => JSON '{"generation_config": {"thinking_config": {"thinking_level": "LOW"}}}'
    ) AS resp
  ),
  STRUCT(
    'gemini-4-carbon',
    'LOW',
    AI.GENERATE(
      'What is the sum of all prime numbers less than 50?',
      endpoint => 'gemini-4-carbon',
      model_params => JSON '{"generation_config": {"thinking_config": {"thinking_level": "LOW"}}}'
    )
  ),
  STRUCT(
    'gemini-4-hydrogen',
    'LOW',
    AI.GENERATE(
      'What is the sum of all prime numbers less than 50?',
      endpoint => 'gemini-4-hydrogen',
      model_params => JSON '{"generation_config": {"thinking_config": {"thinking_level": "LOW"}}}'
    )
  ),
  STRUCT(
    'gemini-4-hydrogen',
    'HIGH',
    AI.GENERATE(
      'What is the sum of all prime numbers less than 50?',
      endpoint => 'gemini-4-hydrogen',
      model_params => JSON '{"generation_config": {"thinking_config": {"thinking_level": "HIGH"}}}'
    )
  ),
  STRUCT(
    'gemini-4-neon',
    'LOW',
    AI.GENERATE(
      'What is the sum of all prime numbers less than 50?',
      endpoint => 'gemini-4-neon',
      model_params => JSON '{"generation_config": {"thinking_config": {"thinking_level": "LOW"}}}'
    )
  )
])
"""
import time
job = client.query(query, job_config=bigquery.QueryJobConfig(use_query_cache=False))
display(job.to_dataframe())

# Audit exact billed prompt, output, and thoughts tokens via INFORMATION_SCHEMA.JOBS.gen_ai_stats
time.sleep(2)
stats_df = client.query(f'''
SELECT
  es.endpoint,
  es.traffic_type,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS output_tokens,
  es.thoughts_token_count
FROM `region-us`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id = '{job.job_id}'
  AND statement_type != 'SCRIPT'
''').to_dataframe()
display(stats_df)
```

### 9. Grounding with Google Search

Enable Google Search grounding via the `tools` field in `model_params`. The model searches the web for current information before responding.

```python
query = """
SELECT
  (AI.GENERATE(
    'What were the top 3 news stories today?',
    model_params => JSON '{"tools": [{"googleSearch": {}}]}'
  )).result AS grounded_answer
"""
df = client.query(query).to_dataframe()
print(df.iloc[0]['grounded_answer'])
```

### 10. Processing table data at scale

**Best practice:** When using `LIMIT`, materialize selected rows first to avoid re-evaluating the subquery and incurring extra Vertex AI charges.

```python
class SentimentResult(BaseModel):
    sentiment: str
    confidence: float

output_schema = bq_schema(SentimentResult)

query = f"""
WITH selected_reviews AS (
  SELECT *
  FROM UNNEST([
    STRUCT('r1' AS id, 'The product is amazing, fast delivery!' AS review),
    STRUCT('r2', 'Terrible quality. Broke after one day.'),
    STRUCT('r3', 'Average product, nothing special.'),
    STRUCT('r4', 'Great value for the price. Highly recommend!'),
    STRUCT('r5', 'Worst purchase ever. Do not buy.')
  ])
)
SELECT id, review, response.sentiment, response.confidence
FROM (
  SELECT
    id,
    review,
    AI.GENERATE(
      CONCAT('Classify this review sentiment as positive, negative, or neutral: ', review),
      output_schema => '{output_schema}'
    ) AS response
  FROM selected_reviews
)
"""
client.query(query).to_dataframe()
```

---
## Examples — Multimodal with ObjectRef

`AI.GENERATE` can process documents, images, and video stored in Cloud Storage. `OBJ.MAKE_REF` turns a GCS URI into an **ObjectRef** — a pointer the function resolves for you:

```
OBJ.MAKE_REF(uri, connection)   → ObjectRef — pass this straight to the function
```

Pass `ObjectRef` values in a STRUCT prompt with `prompt` and `object_refs` fields. `OBJ.MAKE_REF` is for files you already know by URI; an object table's `ref` column covers a bucket you keep tracking; and `OBJ.LIST` (GA) — example 14 below — covers the middle case, every file under a wildcard path, with no table at all. `OBJ.FETCH_METADATA` (content type and size) and `OBJ.GET_ACCESS_URL` (a signed `ObjectRefRuntime` URL) still have their uses — displaying an object, delegated access, an explicit TTL — but the AI functions take the `ObjectRef` itself. See the `reference/unstructured-data-infrastructure.md#objectref-and-objectrefruntime-schema-reference` (ObjectRef reference) for details.

### Multimodal setup — connection and sample documents

ObjectRef requires a `setup` (Cloud resource connection) to access GCS. The cells below create a connection (if needed) and upload two sample documents.

```python
import subprocess as _sp

# Create the connection (idempotent — succeeds even if it already exists)
_sp.run(
    ['bq', 'mk', '--connection', '--location', LOCATION,
     '--connection_type', 'CLOUD_RESOURCE',
     '--project_id', PROJECT_ID, CONNECTION_ID],
    capture_output=True, text=True
)

# Get the connection's service account
import json as _json
_conn = _sp.run(
    ['bq', 'show', '--connection', '--format=json',
     f'{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'],
    capture_output=True, text=True
)
sa = _json.loads(_conn.stdout)['cloudResource']['serviceAccountId']
print(f'Connection SA: {sa}')

# Grant GCS read access (needed for ObjectRef to read documents)
_sp.run(
    ['gcloud', 'projects', 'add-iam-policy-binding', PROJECT_ID,
     f'--member=serviceAccount:{sa}', '--role=roles/storage.objectViewer', '--quiet'],
    capture_output=True, text=True
)
print('Granted roles/storage.objectViewer')
```

```python
from google.cloud import storage as _storage
from pathlib import Path

_gcs = _storage.Client(project=PROJECT_ID)
_bucket = _gcs.bucket(BUCKET)
_prefix = 'bq_ai_functions/ai_generate'

# Find the data directory (works from repo checkout or notebook directory)
_data = Path('../../data/documents')
if not _data.exists():
    _data = Path('data/documents')

# Upload one invoice and one receipt
for subdir, filename in [('invoices', 'invoice_001.pdf'), ('receipts', 'receipt_001.pdf')]:
    blob = _bucket.blob(f'{_prefix}/{filename}')
    if not blob.exists():
        blob.upload_from_filename(str(_data / subdir / filename))
        print(f'Uploaded {filename} → gs://{BUCKET}/{_prefix}/{filename}')
    else:
        print(f'Already exists: gs://{BUCKET}/{_prefix}/{filename}')
```

### 11. Describe a document with ObjectRef

`OBJ.MAKE_REF` turns a GCS URI into an `ObjectRef` that `AI.GENERATE` can read. Pass it in a STRUCT with `prompt` (text) and `object_refs` (array of references) fields.

```python
query = f"""
SELECT
  (AI.GENERATE(
    STRUCT(
      'Describe what this document is and summarize its key details.' AS prompt,
      [OBJ.MAKE_REF(
        'gs://{BUCKET}/bq_ai_functions/ai_generate/invoice_001.pdf',
        '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'
      )] AS object_refs
    )
  )).result AS description
"""
df = client.query(query).to_dataframe()
print(df.iloc[0]['description'])
```

### 12. Extract structured data from a document

Combine ObjectRef with `output_schema` to extract typed fields from documents — no Document AI processor needed.

```python
query = f"""
SELECT
  result.vendor_name,
  result.invoice_number,
  result.total_amount,
  result.currency,
  result.invoice_date,
  result.line_item_count
FROM UNNEST([
  AI.GENERATE(
    STRUCT(
      'Extract the key fields from this invoice.' AS prompt,
      [OBJ.MAKE_REF(
        'gs://{BUCKET}/bq_ai_functions/ai_generate/invoice_001.pdf',
        '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'
      )] AS object_refs
    ),
    output_schema => 'vendor_name STRING, invoice_number STRING, total_amount FLOAT64, currency STRING, invoice_date STRING, line_item_count INT64'
  )
]) AS result
"""
client.query(query).to_dataframe()
```

### 13. Process multiple documents

Process different document types in a single query by building ObjectRef from a list of URIs.

```python
query = f"""
SELECT
  uri,
  result.document_type,
  result.total_amount,
  result.date,
  result.summary
FROM
  UNNEST([
    'gs://{BUCKET}/bq_ai_functions/ai_generate/invoice_001.pdf',
    'gs://{BUCKET}/bq_ai_functions/ai_generate/receipt_001.pdf'
  ]) AS uri,
  UNNEST([
    AI.GENERATE(
      STRUCT(
        'Identify the document type and extract key details.' AS prompt,
        [OBJ.MAKE_REF(uri, '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}')] AS object_refs
      ),
      output_schema => 'document_type STRING, total_amount FLOAT64, date STRING, summary STRING'
    )
  ]) AS result
"""
client.query(query).to_dataframe()
```

### 14. Discover documents with `OBJ.LIST`

Example 13 hand-built the URI list. `OBJ.LIST` builds it for you: one wildcard path (at most one `*` per segment, no trailing `/`) returns every matching object's metadata — `uri`, `content_type`, `size`, `md5_hash`, `updated`, `generation` — plus a `ref` column that already *is* an `ObjectRef`, so the AI call takes it directly. No object table, no DDL, nothing to clean up.

The second argument is the connection. Omit it and the returned references use **direct access** — the objects are read as whoever runs the query, which works on a public bucket and on any bucket where you hold `storage.objectViewer`; pass it, as here, for delegated access through the connection's service account. Use an object table instead when you need a persistent listing that keeps tracking new arrivals.

```python
query = f"""
SELECT
  uri,
  content_type,
  size,
  result.document_type,
  result.total_amount,
  result.summary
FROM
  OBJ.LIST('gs://{BUCKET}/bq_ai_functions/ai_generate/*.pdf', '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'),
  UNNEST([
    AI.GENERATE(
      STRUCT(
        'Identify the document type and extract key details.' AS prompt,
        [ref] AS object_refs
      ),
      output_schema => 'document_type STRING, total_amount FLOAT64, summary STRING'
    )
  ]) AS result
ORDER BY uri
"""
client.query(query).to_dataframe()
```

---
## Examples — `%%bigquery` Magics

The same examples using IPython magic commands. Magics let you write SQL directly in notebook cells without Python string wrapping.

Key patterns:
- `%%bigquery` — run SQL, display results inline
- `%%bigquery df` — run SQL, capture results into a pandas DataFrame

### Basic call with `%%bigquery`

```sql
%%bigquery --project {PROJECT_ID}

SELECT
  city,
  (AI.GENERATE(
    CONCAT('What country is ', city, ' in? Answer in one word.')
  )).result AS country
FROM UNNEST(['Tokyo', 'Paris', 'Nairobi', 'Lima', 'Sydney']) AS city
```

### Capture results to a DataFrame with `%%bigquery df`

```sql
%%bigquery df_animals --project {PROJECT_ID}

SELECT
  animal,
  result.habitat,
  result.average_lifespan_years,
  result.is_endangered
FROM
  UNNEST(['Eagle', 'Salmon', 'Cobra']) AS animal,
  UNNEST([
    AI.GENERATE(
      CONCAT('Give me facts about: ', animal),
      output_schema => 'habitat STRING, average_lifespan_years INT64, is_endangered BOOL'
    )
  ]) AS result
```

```python
# Now df_animals is a regular pandas DataFrame
print(f'Shape: {df_animals.shape}')
print(f'Columns: {list(df_animals.columns)}')
df_animals
```

### Structured output with field descriptions

```sql
%%bigquery df_products --project {PROJECT_ID}

SELECT
  product,
  result.category,
  result.price_range_usd,
  result.key_features,
  result.needs_batteries
FROM
  UNNEST(['laptop', 'running shoes', 'espresso machine']) AS product,
  UNNEST([
    AI.GENERATE(
      CONCAT('Analyze this product for an e-commerce listing: ', product),
      output_schema => """
        category STRING OPTIONS(description = 'Product category like Electronics, Apparel, Kitchen'),
        price_range_usd STRING OPTIONS(description = 'Estimated price range like $50-$100'),
        key_features ARRAY<STRING> OPTIONS(description = 'Top 3 selling points'),
        needs_batteries BOOL OPTIONS(description = 'Whether the product typically requires batteries')
      """
    )
  ]) AS result
```

```python
df_products
```

### Grounding with Google Search

```sql
%%bigquery --project {PROJECT_ID}

SELECT
  (AI.GENERATE(
    'What were the top 3 news stories today?',
    model_params => JSON '{"tools": [{"googleSearch": {}}]}'
  )).result AS grounded_answer
```

---
## Examples — BigFrames

BigFrames provides a pandas-like interface to BigQuery. The `bigframes.bigquery.ai.generate()` function wraps `AI.GENERATE` for use in Python.

**Key difference from SQL:** Prompts use a **tuple pattern** — a tuple of string literals and Series that get concatenated:
```python
bbq.ai.generate(("Summarize: ", df["text"]))
```

```python
import bigframes.pandas as bpd
import bigframes.bigquery as bbq

bpd.options.bigquery.project = PROJECT_ID
bpd.options.bigquery.location = LOCATION
```

### Basic generation

```python
# Create a BigFrames DataFrame
df = bpd.DataFrame({'city': ['Tokyo', 'Paris', 'Nairobi', 'Lima', 'Sydney']})

# AI.GENERATE with tuple prompt: string literal + Series
df['response'] = bbq.ai.generate(
    ('What country is ', df['city'], ' in? Answer in one word.')
)

# The result is a struct — access .result with struct accessor
df['country'] = df['response'].struct.field('result')
df[['city', 'country']].to_pandas()
```

### Structured output with Pydantic + `bf_schema()`

BigFrames takes `output_schema` as a `dict[str, str]`. Use `bf_schema()` to convert the same Pydantic model.

```python
class AnimalFacts(BaseModel):
    habitat: str
    average_lifespan_years: int
    is_endangered: bool

df_animals = bpd.DataFrame({'animal': ['Eagle', 'Salmon', 'Cobra']})

df_animals['facts'] = bbq.ai.generate(
    ('Give me facts about: ', df_animals['animal']),
    output_schema=bf_schema(AnimalFacts)
)

# Extract structured fields
df_animals['habitat'] = df_animals['facts'].struct.field('habitat')
df_animals['lifespan'] = df_animals['facts'].struct.field('average_lifespan_years')
df_animals['endangered'] = df_animals['facts'].struct.field('is_endangered')

df_animals[['animal', 'habitat', 'lifespan', 'endangered']].to_pandas()
```

### Complex schema with descriptions

```python
# Reuse the ProductAnalysis model defined earlier
# bf_schema() extracts the types (descriptions are SQL-only via bq_schema())
print(bf_schema(ProductAnalysis))

df_products = bpd.DataFrame({'product': ['laptop', 'running shoes', 'espresso machine']})

df_products['analysis'] = bbq.ai.generate(
    ('Analyze this product for an e-commerce listing: ', df_products['product']),
    output_schema=bf_schema(ProductAnalysis)
)

df_products['category'] = df_products['analysis'].struct.field('category')
df_products['price'] = df_products['analysis'].struct.field('price_range_usd')
df_products['features'] = df_products['analysis'].struct.field('key_features')

df_products[['product', 'category', 'price', 'features']].to_pandas()
```

### Specifying an endpoint

`bbq.ai.generate` passes `'gemini-3.8-flash'`, `'gemini-4-argon'`, `'gemini-4-carbon'`, and `'gemini-4-hydrogen'` directly to BigQuery SQL with zero client-side warnings (unlike the legacy `bigframes.ml.llm.GeminiTextGenerator` estimator in `bigframes 2.51.0`, which validates against a hardcoded `_GEMINI_ENDPOINTS` tuple up to `'gemini-3.5-flash'`).

```python
df = bpd.DataFrame({'prompt': ['Write a haiku about data warehouses.']})

result = bbq.ai.generate(
    df['prompt'],
    endpoint='gemini-4-argon'
)

result.struct.field('result').to_pandas()
```
