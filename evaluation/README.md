> These are historical tuning observations, not held-out accuracy. The separately frozen private benchmark and its unmeasured status are documented in heldout-status.md. Do not use the figures below as public accuracy claims.

# Historical tuning-set checks: 23 November 2026

Measured the current Tavily-only application path using 20 short attributed public excerpts: eight Wikipedia pages, six arXiv abstracts and six Hugging Face blog posts. See fixtures.json for exact inputs, URLs and provenance; results-tavily.json for per-case results and live/offline controls.

| Expected-source metric | Wikipedia | arXiv | Blogs | Total |
|---|---:|---:|---:|---:|
| Copied cases | 8 | 6 | 6 | 20 |
| Expected source discovered | 3 | 4 | 3 | 10 |
| Expected source text retrieved | 3 | 4 | 3 | 10 |
| Matching text verified from expected source | 1 | 4 | 3 | 8 |

Observed expected-source discovery recall: 10/20 (50%). Retrieval given discovery: 10/10 (100%). Verification given retrieval: 8/10 (80%). End-to-end expected-source verification: 8/20 (40%). These distinguish candidate search from retrieval and alignment failures; retrieved text is subject to the application's truncation and comparison limits. A match against a different mirror may still be valid, but does not count as discovery of the specifically labeled original URL here.

## Controls

- Four newly authored synthetic originals: no verified matches in live checks; observed false-positive rate 0/4. Three of those checks had partial coverage.
- Four quoted/cited controls: adjusted live score 0% in all four, but none retrieved the quoted evidence; this alone does not validate quotation recognition. Offline checks against known source text verified those quotations and then excluded them from the score (0/4 adjusted false positives).
- Four synthetic light-edit controls: none detected by exact matching, both offline and in live checks. These replace every fifth word and are an illustrative limitation, not a human paraphrase dataset.
- Independent browser checks additionally verified a known public scramjet passage at 100% raw matching; a quoted/cited variant retained 11 verified quote words while scoring 0 eligible matched words with exclusions enabled.

## Limits and interpretation

This is a small convenience sample, not a population recall estimate or a production precision claim. Most ground truth was obtained through Tavily URL lookups, biasing selection toward provider-retrievable material; the India lead was independently checked against Wikipedia when automatic prose extraction failed. Markdown blockquote/abstract labels were removed from fixture inputs before the final run, so they were not accidentally excluded during query selection.

The original controls are authored examples; absence from the entire web is not proven. Live controls with incomplete checks would remain unavailable rather than count as true negatives. Partial coverage is retained in the results. Zero observed false positives in four examples is weak evidence and does not establish a low production false-positive rate. No token-level semantic annotations or independent exact-phrase search provider baseline were supplied, so production precision and semantic recall are not reported.

The results do not support claiming comprehensive coverage from Tavily alone. They support evaluating an exact-phrase API alongside the existing multi-provider discovery before making stronger coverage claims. No replacement service or paid plan was added. The academic adapters were exercised by live browser scans, but no controlled multi-provider versus Tavily-only benchmark is claimed.

## Reproduce

`python benchmark.py run` uses the saved public fixtures and existing Tavily sign-in; `--academic` adds enabled academic providers. Each live run consumes API allowance. `python benchmark.py prepare` can recreate the convenience sample, but pages and resulting excerpt selection may change and individual preparation steps may fail. Outputs contain public benchmark metadata, not submitted documents. API results and source text may be stale or change between runs.
