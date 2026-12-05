-- AI.IF — Progressive SQL Examples
-- ===================================
-- Managed scalar function that evaluates natural language conditions.
-- Returns BOOL directly. BigQuery auto-optimizes prompts and Gemini calls.
-- Supports multimodal input via ObjectRef (documents, images, video).
--
-- Returns: BOOL (TRUE/FALSE) — NULL on error
--
-- Full reference: ../../RESOURCES.md
-- Official docs: https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-if


-- =============================================================================
-- Example 1: Boolean evaluation
-- =============================================================================
SELECT
  city,
  AI.IF(CONCAT(city, ' is in Asia')) AS is_in_asia
FROM UNNEST(['Tokyo', 'Paris', 'Nairobi', 'Bangkok', 'Sydney']) AS city;


-- =============================================================================
-- Example 2: Filtering in WHERE
-- =============================================================================
SELECT review
FROM UNNEST([
  'Amazing product, fast delivery!',
  'Terrible quality. Broke after one day.',
  'Average, nothing special.',
  'Great value for the price!'
]) AS review
WHERE AI.IF(CONCAT(review, ' is a positive review'));


-- =============================================================================
-- Example 3: Combining AI and non-AI filters
-- =============================================================================
-- BigQuery evaluates non-AI conditions first to reduce Gemini calls.
WITH articles AS (
  SELECT *
  FROM UNNEST([
    STRUCT('tech' AS category, 'New AI chip sets speed record' AS title),
    STRUCT('tech', 'Best smartphones of the year'),
    STRUCT('sports', 'Olympic records broken in swimming'),
    STRUCT('tech', 'Cloud computing market grows 30%')
  ])
)
SELECT category, title
FROM articles
WHERE category = 'tech'
  AND AI.IF(CONCAT(title, ' is about artificial intelligence'));


-- =============================================================================
-- Example 4: Content moderation
-- =============================================================================
SELECT
  comment,
  AI.IF(CONCAT(comment, ' contains inappropriate language or personal attacks')) AS needs_review
FROM UNNEST([
  'Great article, very informative!',
  'This is completely wrong and the author is incompetent.',
  'I disagree but appreciate the research.'
]) AS comment;


-- =============================================================================
-- Example 5: Specifying an endpoint
-- =============================================================================
SELECT
  statement,
  AI.IF(CONCAT(statement, ' is factually accurate'), endpoint => 'gemini-3.8-flash') AS is_accurate
FROM UNNEST([
  'The Earth orbits the Sun.',
  'Water boils at 50 degrees Celsius.',
  'Python is a programming language.'
]) AS statement;


-- =============================================================================
-- Example 6: Evaluate a condition on a document (ObjectRef)
-- =============================================================================
-- Pass a document via ObjectRef in a STRUCT prompt.
-- Requires: Cloud resource connection with roles/storage.objectViewer
SELECT
  AI.IF(
    STRUCT(
      'This document is a financial invoice' AS prompt,
      [OBJ.MAKE_REF('gs://BUCKET/path/to/invoice.pdf', 'PROJECT_ID.LOCATION.CONNECTION_ID')] AS object_refs
    )
  ) AS is_invoice;


-- =============================================================================
-- Example 7: Optimized mode — optimization_mode => 'MINIMIZE_COST' (GA)
-- =============================================================================
-- Promoted to GA (2026-11-17). On ~3,000+ rows with embeddings (here built-in
-- GA embeddinggemma-300m at $0 Vertex embedding cost), BigQuery samples rows to
-- train a local distilled classifier, enforces an automatic F1 quality gate,
-- and scores remaining rows locally. Inspect cost_optimization_stats in
-- region-us.INFORMATION_SCHEMA.JOBS.gen_ai_stats.
WITH docs AS (
  SELECT title, AI.EMBED(title, model => 'embeddinggemma-300m').result AS emb
  FROM (
    (SELECT title FROM `bigquery-public-data.stackoverflow.posts_questions` WHERE tags LIKE '%python%' AND tags NOT LIKE '%android%' AND title IS NOT NULL AND creation_date >= TIMESTAMP '2022-01-01' LIMIT 1750)
    UNION ALL
    (SELECT title FROM `bigquery-public-data.stackoverflow.posts_questions` WHERE tags LIKE '%android%' AND tags NOT LIKE '%python%' AND title IS NOT NULL AND creation_date >= TIMESTAMP '2022-01-01' LIMIT 1750)
  )
)
SELECT
  COUNT(*) AS total_rows,
  COUNTIF(is_android) AS android_rows
FROM (
  SELECT AI.IF(
    CONCAT(title, ' is a question about Android mobile app development'),
    embeddings => emb,
    optimization_mode => 'MINIMIZE_COST'
  ) AS is_android
  FROM docs
);
