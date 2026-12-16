> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_embed/ai_embed.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_embed/ai_embed.ipynb) · **SQL:** [`bigquery-ai/functions/ai_embed/ai_embed.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_embed/ai_embed.sql)

# AI.EMBED — BigQuery AI Functions

`AI.EMBED` is a scalar function that creates text or multimodal embeddings using `gemini-embedding-2` (or other Vertex AI endpoints), or using built-in in-BigQuery models (`embeddinggemma-300m` **GA**, or long-context `embeddinggemma-2` **Preview**) with zero Agent Platform charges — no model creation required either way.

**When to use it:**
- You need embeddings for individual values in SELECT, WHERE, or JOIN
- You want to create text or multimodal embeddings without CREATE MODEL
- You need to embed a small number of values inline
- You want in-BigQuery text/code embedding with zero Agent Platform charges (`embeddinggemma-300m` GA for short text, `embeddinggemma-2` Preview for up to `8,192` tokens)

**Alternatives:**
- `functions/ai_generate_embedding` (`AI.GENERATE_EMBEDDING`) — TVF for batch embedding, requires CREATE MODEL
- `functions/ai_similarity` (`AI.SIMILARITY`) — Cosine similarity between two inputs (uses embeddings internally)
- `functions/vector_search` (`VECTOR_SEARCH`) — Top-K nearest neighbor search on pre-computed embeddings

**Featured in:** `workflows/semantic_search` (Semantic Search System) | `workflows/rag_pipeline` (RAG Pipeline) | `workflows/multimodal_analysis` (Multimodal Analysis) | `workflows/document_rag` (Document RAG Pipeline) | `workflows/log_analysis` (Log Analysis) | `workflows/catalog_search` (Catalog Search) | `workflows/image_deduplication` (Image Deduplication) | `workflows/enterprise_search_rerank` (Enterprise Search & Rerank) | `workflows/cold_start_forecasting` (Cold-Start & Demand-Regime Forecasting)

**Cross-domain workflows:** `bigquery-ml/workflows/teacher_student_distillation` (Teacher-to-Student Distillation) — pairs built-in `AI.EMBED` (`embeddinggemma-300m`, zero billed AI tokens) with BigQuery ML `LOGISTIC_REG` for semantic student classification | `bigquery-ml/workflows/unstructured_feature_store` (Unstructured Feature Store & Point-in-Time Embeddings) — embeds timestamped support notes with `embeddinggemma-300m` (`0` billed AI tokens) and joins them point-in-time via two-table `ML.ENTITY_FEATURES_AT_TIME` + `LEFT JOIN` into a `BOOSTED_TREE_CLASSIFIER`.

**Multimodal:** `gemini-embedding-2` (GA) is the primary unified model for text, images, PDFs, audio, and video via `reference/unstructured-data-infrastructure.md#objectref-and-objectrefruntime-schema-reference` (ObjectRef) (3,072 dimensions by default, reducible via `model_params => JSON '{"outputDimensionality": 768}'`). Legacy `multimodalembedding@001` (1,408 dimensions) also supports images and video.

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-embed) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate, and create a temporary dataset for this notebook.

> Text embedding uses end-user credentials automatically — no connection needed. **Multimodal** embedding (images) requires a connection. See the `setup` (Setup Reference) for details.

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
CONNECTION_ID = 'bq_ai_functions'  # Shared connection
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

### Connection Setup

Multimodal embedding (images) requires a connection with `aiplatform.user` and `storage.objectViewer` roles. The connection is shared across notebooks.

```python
import subprocess as _sp, json as _json

# Create connection (idempotent)
_sp.run(['bq', 'mk', '--connection', '--location', LOCATION,
         '--connection_type', 'CLOUD_RESOURCE',
         '--project_id', PROJECT_ID, CONNECTION_ID],
        capture_output=True, text=True)

# Get service account and grant required roles
r = _sp.run(['bq', 'show', '--connection', '--format=json',
             '--project_id', PROJECT_ID, '--location', LOCATION, CONNECTION_ID],
            capture_output=True, text=True, check=True)
sa = _json.loads(r.stdout)['cloudResource']['serviceAccountId']
for role in ['roles/aiplatform.user', 'roles/storage.objectViewer']:
    _sp.run(['gcloud', 'projects', 'add-iam-policy-binding', PROJECT_ID,
             f'--member=serviceAccount:{sa}', f'--role={role}', '--quiet'],
            capture_output=True, text=True)
print(f'Connection {CONNECTION_ID} ready (SA: {sa})')
```

---
## Examples — SQL

Progressive examples from simplest to most advanced. Each cell adds one new concept.

### 1. Basic text embedding

`AI.EMBED` takes content and an endpoint, returns a STRUCT with `result` (the embedding vector) and `status`.

**Note:** Either `endpoint` or `model` is required. When using Vertex AI models, `endpoint` must include the model version. When using the built-in model, use `model` instead (see Example 6).

```python
query = """
SELECT
  text,
  ARRAY_LENGTH((AI.EMBED(
    content => text,
    endpoint => 'gemini-embedding-2'
  )).result) AS embedding_dimensions
FROM UNNEST(['BigQuery is a data warehouse.', 'Cloud computing scales on demand.']) AS text
"""
client.query(query).to_dataframe()
```

### 2. Viewing the embedding vector

The embedding is an `ARRAY<FLOAT64>` — a dense vector of floating-point numbers.

```python
query = """
SELECT
  (AI.EMBED(
    content => 'What is machine learning?',
    endpoint => 'gemini-embedding-2'
  )).result AS embedding
"""
df = client.query(query).to_dataframe()
embedding = df.iloc[0]['embedding']
print(f'Dimensions: {len(embedding)}')
print(f'First 5 values: {embedding[:5]}')
```

### 3. Using `task_type` and `title` (legacy text models)

> **Important (`gemini-embedding-2` vs legacy models):** `gemini-embedding-2` produces unified, task-agnostic embeddings across text and multimodal inputs and **rejects `task_type` and `title`** (passing either raises `400 The task_type and title arguments of ai.embed are not supported for gemini-embedding-2 model`). Only legacy text embedding models (`gemini-embedding-001` and `text-embedding-005`) accept `task_type` and `title`.

On `gemini-embedding-001` and `text-embedding-005`, `task_type` tells the embedding model the intended use of the text:

**Asymmetric task types** — documents and queries use *different* task types:

| Use Case | Document Task Type | Query Task Type |
|----------|-------------------|-----------------|
| Search | `RETRIEVAL_DOCUMENT` | `RETRIEVAL_QUERY` |
| Question Answering | `RETRIEVAL_DOCUMENT` | `QUESTION_ANSWERING` |
| Fact Checking | `RETRIEVAL_DOCUMENT` | `FACT_VERIFICATION` |
| Code Retrieval | `RETRIEVAL_DOCUMENT` | `CODE_RETRIEVAL_QUERY` |

**Symmetric task types** — both sides use the *same* task type:
- `SEMANTIC_SIMILARITY` — comparing how similar two texts are
- `CLASSIFICATION` — grouping texts by category
- `CLUSTERING` — organizing texts into clusters

When `task_type => 'RETRIEVAL_DOCUMENT'` is used on `gemini-embedding-001` or `text-embedding-005`, you can also pass an optional `title`:

```python
query = """
SELECT
  text,
  ARRAY_LENGTH((AI.EMBED(
    content => text,
    endpoint => 'gemini-embedding-001',
    task_type => 'RETRIEVAL_DOCUMENT',
    title => 'Google Cloud Service Overview'
  )).result) AS gemini_001_dims,
  ARRAY_LENGTH((AI.EMBED(
    content => text,
    endpoint => 'text-embedding-005',
    task_type => 'RETRIEVAL_DOCUMENT',
    title => 'Google Cloud Service Overview'
  )).result) AS text_005_dims
FROM UNNEST([
  'BigQuery is a serverless data warehouse.',
  'Cloud Functions runs event-driven code.',
  'Cloud Storage stores objects in buckets.'
]) AS text
"""
client.query(query).to_dataframe()
```

### 4. Dimension reduction with `model_params` and cosine similarity

`gemini-embedding-2` defaults to `3,072` dimensions, whereas BigQuery `CREATE VECTOR INDEX` supports at most `2,000` dimensions. Pass `model_params => JSON '{"outputDimensionality": 768}'` on `AI.EMBED` to reduce `gemini-embedding-2` vectors to `768` Matryoshka dimensions so they can be indexed and compared efficiently:

> **Pitfall:** The JSON key in `AI.EMBED` must be camelCase `"outputDimensionality"`. Passing `"dimension"` or `"output_dimensionality"` inside `model_params` on `AI.EMBED` is ignored by `gemini-embedding-2` and still returns `3,072` dimensions.

```python
query = f'''
WITH embeddings AS (
  SELECT
    text,
    (AI.EMBED(
      content => text,
      endpoint => 'gemini-embedding-2',
      model_params => JSON '{{"outputDimensionality": 768}}'
    )).result AS vec
  FROM UNNEST([
    'BigQuery is a data warehouse',
    'BigQuery stores and analyzes large datasets',
    'I enjoy hiking in the mountains'
  ]) AS text
)
SELECT
  a.text AS text_a,
  b.text AS text_b,
  ARRAY_LENGTH(a.vec) AS dims,
  1 - ML.DISTANCE(a.vec, b.vec, 'COSINE') AS cosine_similarity
FROM embeddings a
CROSS JOIN embeddings b
WHERE a.text < b.text
ORDER BY cosine_similarity DESC
'''
client.query(query).to_dataframe()
```

### 5. Saving embeddings to a table

For reuse across queries, materialize embeddings into a table.

```python
query = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.ai_embed_documents` AS
SELECT
  id,
  text,
  (AI.EMBED(
    content => text,
    endpoint => 'gemini-embedding-2',
    model_params => JSON '{{"outputDimensionality": 768}}'
  )).result AS embedding
FROM UNNEST([
  STRUCT(1 AS id, 'BigQuery is a serverless data warehouse for analytics.' AS text),
  STRUCT(2, 'Cloud Functions lets you run code in response to events.'),
  STRUCT(3, 'Cloud Storage provides object storage for any amount of data.'),
  STRUCT(4, 'Kubernetes Engine runs containerized applications at scale.'),
  STRUCT(5, 'Pub/Sub is a messaging service for event-driven systems.')
])
'''
client.query(query).result()

# Verify
client.query(f'SELECT id, text, ARRAY_LENGTH(embedding) AS dims FROM `{PROJECT_ID}.{DATASET_ID}.ai_embed_documents` ORDER BY id').to_dataframe()
```

### 6. Built-in models (no Agent Platform / Vertex AI charges)

BigQuery includes two built-in text embedding models via the `model =>` argument — data stays inside BigQuery with **no connection and no Agent Platform setup**:

| Built-in Model | Status | Dims | Context Window | Billing & Parameters |
|---|---|---|---|---|
| `embeddinggemma-300m` | **GA** (`2026-11-24`) | `768` | `2,048` tokens (best for `<= 128` tokens) | BigQuery slots only (no per-token billing); accepts `task_type` |
| `embeddinggemma-2` | **Preview** (`2026-11-23`) | `768` | **`8,192` tokens** (long text & code) | BigQuery compute + model input tokens (logged in `gen_ai_stats`); **rejects `task_type`** |

> **Gotcha (verified live):** Neither built-in model allows `endpoint`, `title`, `model_params`, or `connection_id`. In addition, **`embeddinggemma-2` rejects `task_type`** (`400 task_type is not supported for model embeddinggemma-2.`), whereas `embeddinggemma-300m` accepts `task_type`.

```python
from google.api_core.exceptions import BadRequest

# Embed short text and a ~4,500-token long document directly in BigQuery
query = """
WITH samples AS (
  SELECT 'short' AS label, 'BigQuery is a serverless enterprise data warehouse.' AS txt
  UNION ALL
  SELECT 'long (~22.5k chars)', REPEAT('BigQuery SQL machine learning and long-document embedding pipelines. ', 325)
)
SELECT
  label,
  LENGTH(txt) AS char_len,
  ARRAY_LENGTH((AI.EMBED(content => txt, model => 'embeddinggemma-300m')).result) AS gemma_300m_dims,
  ARRAY_LENGTH((AI.EMBED(content => txt, model => 'embeddinggemma-2')).result) AS gemma_2_dims
FROM samples
"""
job = client.query(query)
display(job.to_dataframe())

# Live check: embeddinggemma-2 rejects task_type (unlike embeddinggemma-300m)
try:
    client.query(
        "SELECT AI.EMBED('hello world', model => 'embeddinggemma-2', task_type => 'RETRIEVAL_DOCUMENT')"
    ).result()
except BadRequest as e:
    print('embeddinggemma-2 + task_type error:', e.message)
```

### 7. Comparing embedding models

`AI.EMBED` supports multiple embedding models with different dimensions, capabilities, and parameter support:

| Model | Param | Status | Type | Default Dims | Context | Notes |
|---|---|---|---|---|---|---|
| `gemini-embedding-2` | `endpoint` | GA | Vertex AI unified text + multimodal (images, PDFs, audio, video) | `3,072` | `8,192` | Primary GA model; task-agnostic (rejects `task_type`/`title`); reducible via `{"outputDimensionality": 768}` |
| `gemini-embedding-001` | `endpoint` | GA | Vertex AI text | `3,072` | `2,048` | Legacy multilingual text model; accepts `task_type` and `title` |
| `text-embedding-005` | `endpoint` | GA | Vertex AI text | `768` | `2,048` | Legacy text model; accepts `task_type` and `title` |
| `embeddinggemma-2` | `model` | Preview | Built-in long text & code | `768` | `8,192` | Zero Agent Platform charges (BQ compute + input tokens); rejects `task_type` |
| `embeddinggemma-300m` | `model` | **GA** | Built-in short text | `768` | `2,048` | Zero Agent Platform charges and zero token billing (BQ slots only); accepts `task_type` |

```python
query = """
SELECT 'gemini-embedding-2 (primary GA)' AS model,
  ARRAY_LENGTH((AI.EMBED(content => 'BigQuery is a data warehouse', endpoint => 'gemini-embedding-2')).result) AS dims
UNION ALL
SELECT 'gemini-embedding-001',
  ARRAY_LENGTH((AI.EMBED(content => 'BigQuery is a data warehouse', endpoint => 'gemini-embedding-001')).result)
UNION ALL
SELECT 'text-embedding-005',
  ARRAY_LENGTH((AI.EMBED(content => 'BigQuery is a data warehouse', endpoint => 'text-embedding-005')).result)
UNION ALL
SELECT 'embeddinggemma-2 (built-in Preview, 8192 ctx)',
  ARRAY_LENGTH((AI.EMBED(content => 'BigQuery is a data warehouse', model => 'embeddinggemma-2')).result)
UNION ALL
SELECT 'embeddinggemma-300m (built-in GA, 2048 ctx)',
  ARRAY_LENGTH((AI.EMBED(content => 'BigQuery is a data warehouse', model => 'embeddinggemma-300m')).result)
"""
client.query(query).to_dataframe()
```

---
## Multimodal — Document Embedding

`AI.EMBED` supports multimodal inputs (images, PDFs, audio, video, and mixed STRUCTs) via ObjectRef using `gemini-embedding-2` (GA). A `connection_id` is required for multimodal inputs. `gemini-embedding-2` returns 3,072-dimension vectors by default (reducible via `model_params => JSON '{"outputDimensionality": 768}'`).

> **Note:** Legacy `multimodalembedding@001` (1,408 dimensions) also supports images and video, while `gemini-embedding-2` serves as the unified text and multimodal model across text, images, PDFs, audio, and video. See `reference/embedding-generation-and-semantic-search.md` (Embedding Generation and Semantic Search) for details.

Below we render invoice and receipt PDFs from this project's `data/documents` (document set) to PNG images, upload them to GCS, then embed and compare them with `gemini-embedding-2`. The embeddings show that documents of the same type cluster together.

The ObjectRef pattern: `OBJ.MAKE_REF(uri, connection)` builds the reference inline — no object table needed, and nothing to sign.

```python
import shutil, subprocess

if not shutil.which('pdftoppm'):
    subprocess.check_call(['sudo', 'apt-get', 'install', '-y', '-qq', 'poppler-utils'])
    print('Installed poppler-utils (provides pdftoppm)')
else:
    print('pdftoppm already available')
```

```python
import subprocess, io
from pathlib import Path
from google.cloud import storage

# Locate the document directory
data_dir = Path('../../data/documents')
if not data_dir.exists():
    data_dir = Path('data/documents')

# Pick 3 invoices and 3 receipts
docs = [
    ('invoice_1.png', data_dir / 'invoices' / 'invoice_001.pdf'),
    ('invoice_2.png', data_dir / 'invoices' / 'invoice_002.pdf'),
    ('invoice_3.png', data_dir / 'invoices' / 'invoice_003.pdf'),
    ('receipt_1.png', data_dir / 'receipts' / 'receipt_001.pdf'),
    ('receipt_2.png', data_dir / 'receipts' / 'receipt_002.pdf'),
    ('receipt_3.png', data_dir / 'receipts' / 'receipt_003.pdf'),
]

gcs = storage.Client(project=PROJECT_ID)
bucket = gcs.bucket(BUCKET)
prefix = 'bq_ai_functions/ai_embed'

for name, pdf_path in docs:
    # Render first page of PDF to PNG using pdftoppm (poppler)
    result = subprocess.run(
        ['pdftoppm', '-png', '-f', '1', '-l', '1', '-r', '150', str(pdf_path)],
        capture_output=True
    )
    blob = bucket.blob(f'{prefix}/{name}')
    blob.upload_from_string(result.stdout, content_type='image/png')

print(f'Rendered and uploaded {len(docs)} document images to gs://{BUCKET}/{prefix}/')
```

### 8. Embed a document image

Use an inline `OBJ.MAKE_REF` to embed an invoice image with `gemini-embedding-2`. The `connection_id` parameter authorizes GCS access.

```python
query = f"""
SELECT
  'invoice_1.png' AS document,
  ARRAY_LENGTH((AI.EMBED(
    content => OBJ.MAKE_REF(
      'gs://{BUCKET}/bq_ai_functions/ai_embed/invoice_1.png',
      '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'
    ),
    endpoint => 'gemini-embedding-2',
    connection_id => '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'
  )).result) AS embedding_dimensions
"""
client.query(query).to_dataframe()
```

### 9. Compare document embeddings

Embed all 6 documents and compute pairwise cosine similarity using `ML.DISTANCE`. Documents of the same type (invoices vs receipts) should cluster together with higher similarity scores.

```python
query = f"""
WITH doc_embeddings AS (
  SELECT
    doc_name,
    (AI.EMBED(
      content => OBJ.MAKE_REF(
        CONCAT('gs://{BUCKET}/bq_ai_functions/ai_embed/', doc_name),
        '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'
      ),
      endpoint => 'gemini-embedding-2',
      connection_id => '{PROJECT_ID}.{LOCATION}.{CONNECTION_ID}'
    )).result AS vec
  FROM UNNEST([
    'invoice_1.png', 'invoice_2.png', 'invoice_3.png',
    'receipt_1.png', 'receipt_2.png', 'receipt_3.png'
  ]) AS doc_name
)
SELECT
  a.doc_name AS doc_a,
  b.doc_name AS doc_b,
  ROUND(1 - ML.DISTANCE(a.vec, b.vec, 'COSINE'), 4) AS cosine_similarity
FROM doc_embeddings a
CROSS JOIN doc_embeddings b
WHERE a.doc_name < b.doc_name
ORDER BY cosine_similarity DESC
"""
client.query(query).to_dataframe()
```

---
## Examples — `%%bigquery` Magics

The same examples using IPython magic commands. Magics let you write SQL directly in notebook cells without Python string wrapping.

Key patterns:
- `%%bigquery` — run SQL, display results inline
- `%%bigquery df` — run SQL, capture results into a pandas DataFrame

### Basic embedding with `%%bigquery`

```sql
%%bigquery --project {PROJECT_ID}

SELECT
  text,
  ARRAY_LENGTH((AI.EMBED(
    content => text,
    endpoint => 'gemini-embedding-2'
  )).result) AS embedding_dimensions
FROM UNNEST(['Machine learning', 'Deep learning', 'Natural language processing']) AS text
```

---
## Examples — BigFrames

`AI.EMBED` has no direct BigFrames equivalent. Use `session.read_gbq_query()` to execute AI.EMBED SQL from BigFrames.

```python
import bigframes.pandas as bpd

bpd.options.bigquery.project = PROJECT_ID
bpd.options.bigquery.location = LOCATION
```

### Running AI.EMBED via read_gbq_query

```python
query = """
SELECT
  text,
  ARRAY_LENGTH((AI.EMBED(content => text, endpoint => 'gemini-embedding-2')).result) AS embedding_dims
FROM UNNEST(['BigQuery', 'Cloud Functions', 'Cloud Storage']) AS text
"""
df = bpd.read_gbq_query(query)
df.to_pandas()
```
