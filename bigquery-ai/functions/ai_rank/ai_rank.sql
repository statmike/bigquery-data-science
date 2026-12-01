-- AI.RANK — Progressive SQL Examples
-- ====================================
-- Table-valued function that reorders rows of a table or query by how well a
-- STRING column answers a search query using a cross-encoder semantic ranker.
-- Evaluates query and document text jointly (unlike vector or keyword search),
-- making it ideal as Stage 2 reranking on top of VECTOR_SEARCH or a filtered CTE.
--
-- Status: GA (launched 2026-11-17)
-- Prerequisites:
--   - Enable Discovery Engine API (discoveryengine.googleapis.com)
--   - IAM role: roles/discoveryengine.viewer (discoveryengine.rankingConfigs.rank)
--   - Uses end-user credentials (no CREATE MODEL and no connection_id)
--
-- Returns: rank INT64 (1-based ASC), score FLOAT64 (0.0-1.0, uncalibrated across
--          queries), plus all input columns passed through unchanged.
-- Gotchas:
--   - Input CANNOT contain columns named `rank` or `score` (any letter case)
--   - Rows with NULL or '' in column_to_rank are silently excluded
--   - Score 0.0 is ambiguous (irrelevant OR unranked); constrain with top_n/rank
--
-- Full reference: ../../RESOURCES.md
-- Official docs: https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-rank


-- =============================================================================
-- Example 1: 1-stage semantic ranking on a table
-- =============================================================================
SELECT
  rank,
  ROUND(score, 4) AS score,
  title
FROM AI.RANK(
  TABLE `bigquery-public-data.bbc_news.fulltext`,
  'title',
  'downward trends in the housing market',
  top_n => 5
);


-- =============================================================================
-- Example 2: Filter before ranking and rank full body text for detail queries
-- =============================================================================
-- Because AI.RANK scores every input row (no index), pre-filtering with a query
-- statement controls cost. Rank 'body' (not 'title') when the query asks for
-- details that headlines omit.
SELECT
  rank,
  ROUND(score, 4) AS score,
  title
FROM AI.RANK(
  (
    SELECT title, body
    FROM `bigquery-public-data.bbc_news.fulltext`
    WHERE category = 'business'
  ),
  'body',
  'executives who resigned after an accounting scandal',
  top_n => 5
);


-- =============================================================================
-- Example 3: Two-stage retrieval — VECTOR_SEARCH (top-50) -> AI.RANK (top-5)
-- =============================================================================
-- Use inexpensive ANN/vector retrieval to fetch a candidate pool, then let the
-- cross-encoder rerank only the top 50 candidates for high precision.
SELECT
  rank AS rerank_position,
  vector_rank,
  ROUND(score, 4) AS rerank_score,
  title
FROM AI.RANK(
  (
    SELECT
      ROW_NUMBER() OVER (ORDER BY distance ASC) AS vector_rank,
      base.title AS title,
      base.body AS body
    FROM VECTOR_SEARCH(
      TABLE `bigquery-public-data.bbc_news.fulltext`,
      'body_embedded',
      (
        SELECT body_embedded
        FROM `bigquery-public-data.bbc_news.fulltext`
        WHERE title = 'Bank opts to leave rates on hold'
      ),
      top_k => 50
    )
  ),
  'body',
  'downward trends in the housing market',
  top_n => 5
);


-- =============================================================================
-- Example 4: Explicit model parameter (omit in production to track latest)
-- =============================================================================
-- Default model is 'semantic-ranker-default@latest'. Google recommends omitting
-- the model argument so queries automatically inherit model improvements.
-- Note: `score` is NOT calibrated across queries and `0.0` is ambiguous
-- (irrelevant or unranked); always bound output with top_n or rank, not score > 0.5.
SELECT
  rank,
  ROUND(score, 4) AS score,
  title
FROM AI.RANK(
  (
    SELECT title, body
    FROM `bigquery-public-data.bbc_news.fulltext`
    WHERE category = 'tech'
  ),
  'title',
  'open source browser security competition',
  model => 'semantic-ranker-default@latest',
  top_n => 5
);


-- =============================================================================
-- Example 5: Gotcha — reserved 'rank'/'score' input columns & NULL/'' exclusion
-- =============================================================================
-- 1) Input columns named `rank` or `score` (any letter case, e.g., `RANK`, `SCORE`)
--    raise an analysis error: "input column name '...' collides with the reserved
--    output columns 'rank' or 'score'". Alias them (e.g., `orig_rank`) first.
-- 2) Rows where column_to_rank is NULL or '' are silently excluded without error.
SELECT
  rank,
  ROUND(score, 4) AS score,
  doc_id,
  orig_rank,
  headline
FROM AI.RANK(
  (
    SELECT doc_id, orig_rank, headline
    FROM UNNEST([
      STRUCT(1 AS doc_id, 10 AS orig_rank, 'UK house prices fell in November' AS headline),
      STRUCT(2, 20, NULL),
      STRUCT(3, 30, ''),
      STRUCT(4, 40, 'Central bank holds interest rates steady')
    ])
  ),
  'headline',
  'housing market downturn'
);
