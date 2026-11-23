# Diagnostic findings — 23 November 2026

## Scope and reproducibility

Added a diagnostic runner and tests only. No production search, matching, truncation, UI, authentication or deployment code was changed. Historical results-tavily.json is preserved. Fresh diagnostic searches used the same 20 public fixtures, Tavily basic search, top five results, existing matcher and existing 35,000-character cap. No direct fetch of arbitrary result URLs and no new service account was used.

Files:

- diagnostic-baseline.csv: one row for each of the 20 cases, current production query selection.
- diagnostic-short_unquoted.csv: the same cases with a contiguous 12-word distinctive-term window.
- diagnostic-short_quoted.csv: exactly those short queries wrapped in quotation marks.
- diagnostic-failures.csv: the twelve baseline failures, grouped by bucket.
- Matching JSON files retain structured rows and summary counters; provider page bodies are not saved.

The short-window selector ranks distinctive words using the existing common-word list. It is a noun-rich heuristic, not a part-of-speech model. It uses no expected URL or paper title. Each style made 20 search calls; two additional queries rechecked the India mismatch against the same body hash while refining diagnostic citation cleanup. No retries or response cache were used by the diagnostic runner.

## Baseline failure buckets

| Outcome | Cases | Interpretation |
|---|---:|---|
| Matched | 8 | Existing matcher hit text within the current cap. |
| Not discovered | 10 | Expected page absent from returned top-five results. This does not prove absence from Tavily's entire index. |
| Discovered but empty | 0 | No observed empty expected-source response in this sample. |
| Discovered but truncated | 1 | Black hole: the matching run starts at character 35,385, beyond the 35,000 cap. |
| Fetched, matcher missed | 1 | India: existing matcher misses the uncapped provider representation; diagnostic citation/link cleanup restores a match inside the cap. |
| Provider request failure | 0 | All baseline search calls returned results. |

Tavily supplies extracted text inside its search response. It does not expose the original source HTTP status here. The CSV therefore records text-returned success and explicitly marks source_fetch_http_status as not_exposed_by_provider. An empty response cannot be labeled paywall/bot-blocked without further evidence.

The India cleanup rechecks returned identical raw-body SHA256 hashes. Its counterfactual combines citation-marker removal, rendered Markdown link text, entity decoding and line-break hyphen cleanup. That establishes a representation/normalization opportunity, but does not by itself isolate every contributing transform or justify stripping all bracketed text in production. It is diagnostic-only.

## Query comparison

| Query style | Same paper/page discovered | Text returned | Expected-source match verified | Any returned source matched |
|---|---:|---:|---:|---:|
| Current baseline | 10/20 | 10/20 | 8/20 | 9/20 |
| 12-word unquoted | 14/20 | 14/20 | 11/20 | 13/20 |
| 12-word quoted | 14/20 | 14/20 | 11/20 | 13/20 |

The short variants recovered the ResNet and variational autoencoder arXiv papers, Plate tectonics and Water cycle. No baseline-discovered case was lost. Quoting produced no discovery or verification gain over unquoted short queries in this run; this is not evidence of strict phrase semantics in Tavily.

URL identity is explicit: arXiv /abs/, /pdf/ and /html/ forms for the same identifier count as the same paper, with strict_url_discovered recorded separately. Both short styles returned the GPT-3 PDF rather than its /abs/ page. Strict URL discovery is therefore 13/20 for short styles, versus 14/20 at paper identity; baseline discovery is 10/20 either way. The original benchmark used strict URL identity. Do not confuse this measurement correction with a search improvement.

Short-query failures: six not discovered, two truncations (Black hole and Plate tectonics at offsets 35,385 and 35,774), one normalization miss (India). The dominant observed bucket is still discovery. A source mirror that supplies copied text can yield a valid match without returning the labeled original URL; any_result_match is recorded separately.

## Cheapest next changes supported by evidence

1. Fix source representation normalization with original-to-cleaned source-coordinate mapping, preserving literal source evidence. Add citation/link/hyphenation regressions and negative controls. The target tokenizer already handles Unicode NFKC/case normalization, so do not replace it speculatively.
2. Verify retrieved text in bounded overlapping windows, prioritizing windows with query shingles. This can rescue the two observed cap losses without fetching more of every page. Full returned text was already available to this diagnostic. Do not merely raise every page cap or count matches in unavailable text.
3. Evaluate short-query discovery on held-out data before changing the production selector. The observed four extra discoveries are useful leads; 20 tuning cases are too few to establish general improvement.
4. Route likely source families to appropriate APIs, with fallback on uncertainty. Current OpenAlex/Crossref/arXiv/Semantic Scholar/CORE adapters generally return abstracts or metadata, not exact full-paper text. Wikipedia is a plaintext source; new arXiv/PMC full-text routes need separate licensing, access and retrieval verification.
5. Evaluate a second phrase-capable API after a usable account/key is available; preserve Tavily for complementary results. No provider was added here.

## Provider check as of this review

- Google's Custom Search JSON API is closed to new customers. Its 100 free daily queries apply only to existing customers until discontinuation on 1 January 2027. It is unsuitable as a new default integration. [Official Google documentation](https://developers.google.com/custom-search/v1/overview?hl=en).
- Brave documents quoted-phrase operators. Its Search plan currently lists $5 per 1,000 requests and $5 monthly free credit; the broader landing banner says up to $20 across offerings. Account/card verification is requested. Treat the Search-plan allowance, prepaid billing, actual dashboard limits and current terms as account-specific setup work before enabling requests. No key or billing setup was attempted. [Search pricing/FAQ](https://brave.com/search/api/), [operators](https://api-dashboard.search.brave.com/documentation/resources/search-operators), [terms](https://api-dashboard.search.brave.com/terms-of-service).
- Tavily's output-caching guidance permits retaining responses, while publisher rights still apply; sharing cached results across customers requires checking the plan with Tavily. This is separate from provider retention of submitted queries. [Output guidance](https://help.tavily.com/articles/1612400809-storing-caching-retaining-output), [privacy](https://www.tavily.com/privacy).

## Benchmark and production work still required

These are development fixtures, selected largely through Tavily URL lookups. Reusing them for tuning introduces selection and tuning bias. No statistical significance or population recall claim is made. The existing four original and four light-edit controls remain inadequate for a production false-positive estimate.

Before tuning further, freeze a manifest with 100+ independently selected cases and a disjoint held-out set, using licensed/provenance-checked English/Hindi and representative Indian thesis/report material. Separate copied, lightly edited, original and quoted/cited labels. Do not fabricate academic provenance or call lightly edited generated controls an independently validated paraphrase corpus. Record discovery, text availability, verification, uncertainty and original-text false positives independently. No such expanded corpus was downloaded or claimed complete here.

The app is still local. Authentication, per-user request limits, key-level spend enforcement, host-specific timeout/memory validation and a final per-provider terms review remain production gates. A public Vercel deployment was not configured, so no function-duration or memory-limit claim is made. Keep the user-facing claim to checks against the open web and open academic sources, with an explicit coverage report.
