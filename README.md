<div align="center">

# Sourcewise

**Find matching passages. Inspect the sources. Understand the coverage.**

![Project status](https://img.shields.io/badge/status-Similarity--checking%20demo-7c3aed?style=flat-square)
![Technology](https://img.shields.io/badge/built_with-Python%20%2B%20JavaScript-334155?style=flat-square)

[Explore the code](https://github.com/prateekchaurasia11-lab/sourcewise) · [Future plans](#future-plans) · [About me](#about-me)

</div>

---

## About the project

Sourcewise accepts pasted text or PDF, DOCX, and TXT documents, discovers potential web and academic sources, and verifies contiguous matching passages locally. Reports distinguish checked text from snippets, metadata, inaccessible sources, and incomplete coverage.

The matching engine checks normalized exact passages. It does not currently detect semantic paraphrases, determine authorship, or prove originality.

[Public demo](https://sourcewise-prateekworks11.netlify.app) · [Deployment guide](docs/DEPLOYMENT.md) · [Evaluation notes](evaluation/README.md) · [Provider notes](docs/provider-notes.md)

The deployment guide describes a shared preview limit of six scan attempts per hour, one active scan at a time, and optional visitor-supplied Tavily keys for general web discovery.

## How evidence becomes a report

```mermaid
flowchart LR
    A[Paste text or upload a document] --> B[Extract text and select excerpts]
    B --> C[Web and academic discovery]
    C --> D[Obtain readable source text]
    D --> E[Verify matching passages locally]
    E --> F[Coverage report and source evidence]
```

## Future plans

Proposed priorities that respect the current evaluation boundaries:

- [ ] Run the frozen held-out evaluation after verifying its lock and retrieval protocol.
- [ ] Improve source retrieval and document which evidence scopes each provider supports.
- [ ] Expand independent evaluation across document types and retrieval failures.
- [ ] Improve explanations of partial coverage and unavailable sources.
- [ ] Consider a second discovery provider only when an authorized key is available.
- [ ] Investigate paraphrase detection as a separate evaluated feature, without mixing it into exact-match coverage.

## Long-term aim

Give writers and reviewers understandable evidence about where text matches available sources. Success means useful source discovery, reproducible evaluation, and clear limits on what was actually checked.

## About me

I'm **Prateek Chaurasiya**, a B.Tech Information Technology student at **HBTU Kanpur** and a full-stack developer working with React, Next.js, REST APIs, Supabase, AWS, and practical AI workflows. I enjoy turning project ideas into useful web experiences and learning through implementation.

[GitHub](https://github.com/prateekchaurasia11-lab) · [Portfolio source](https://github.com/prateekchaurasia11-lab/portfolio) · [LinkedIn](https://www.linkedin.com/in/prateek-chaurasiya-5b113b20b)

---

## Usage, evidence, and technical details

Deployment: Netlify frontend with a separately hosted Python backend. The current public-demo setup is described in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). `npm run build` creates only static assets; scanning requires the configured backend.

Upload PDF/DOCX/TXT or paste text; discover web/academic candidates, verify exact matching passages locally, and inspect sources and coverage. No corpus database and no stored submissions. A low score does not prove originality.

## Run locally

Requires Python 3.11+ and pypdf. `python -m pip install -r requirements.txt`, then `python app.py`. Start.ps1 also uses the installed Codex Python when available. Default address: http://127.0.0.1:8765 . Use `python app.py --port 8766` to choose another port.

This is a loopback-only stdlib server, one scan at a time. It is not a Vercel deployment. A production/serverless adapter must support request streaming, an execution duration above the processing budget, authentication, upload limits and provider secrets. Platform or proxy timeouts can end a stream; the UI rejects a stream with no final result.

## Search connections

Tavily uses your existing valid official CLI OAuth sign-in through native HTTPS hosted MCP calls, or a key entered in the interface, or TAVILY_API_KEY in the process environment. The app does not invoke the CLI at runtime or refresh its session. Run `tvly login` if it expires. No .env file is automatically loaded.

Optional server environment variables: OPENALEX_API_KEY, SEMANTIC_SCHOLAR_API_KEY, CORE_API_KEY and SOURCEWISE_USER_AGENT (identify your deployment with a real contact URL/email before production API use). CORE is skipped without a key. Other academic APIs attempt their basic public routes; availability and rate limits vary. No account registration, paid upgrade or paywall scraping is automated.

Tavily basic search uses one credit per search. The free plan currently provides 1,000 monthly credits without a card: https://help.tavily.com/articles/8298987937-billing-credits-usage-limits . Up to 20 Tavily query tasks per scan; academic requests are separate. Retry policy: Tavily searches are not automatically retried; academic requests allow at most one retry for transient server/rate-limit responses, respecting pacing and Retry-After within the remaining budget. No paid fallback.

## Queries, verification and score

Select 12-word distinctive passages across document regions, capped at 20 queries and 300 characters each. Very short inputs can use eight words. Detected quotations and bibliography are avoided for discovery; quote-only documents have no suitable query and return no score. English and Hindi bibliography headings are recognized. Line-wrapped PDFs may need contiguous eligible excerpts when sentence segmentation yields none.

Tavily searches these passages; each academic API receives up to three representative excerpts. Six workers execute tasks with provider pacing (arXiv at least 3.1 seconds apart, CORE 10 seconds, Wikipedia 0.5 seconds, others 1 second). Scan processing budget is 60 seconds, with five seconds reserved for verification. Individual HTTP operations use at most ten seconds and remaining deadline; chunks are bounded. Pending tasks are canceled at cutoff. DNS/OS-level stalls cannot be forcibly interrupted by Python threads; no new request is deliberately started after cutoff. The HTTP handler shares its 60-second processing deadline across upload handling, extraction and search/verification; extraction checks between pages and during tokenization. Single blocking third-party parser or DNS operations cannot be forcibly interrupted by Python threads.

Candidate admission rotates across providers and queries, deduplicates URLs, and compares up to 20 readable sources. Retained source text is hard-capped at 500,000 characters, with complete-token query-focused verification in up to three 24,000-character windows. Provider responses are bounded at 12 MiB. The combined comparison limit remains 250,000 tokens; full-source preprocessing retains the existing 100,000-token document limit. Hard truncation and selective window coverage are shown separately. Source URLs are links, not arbitrary fetch destinations: the application obtains text through fixed provider API hosts and follows no redirects to paywalls or private hosts. Tavily returns extracted pages; Wikipedia returns API text; other academic adapters currently return abstracts when present and metadata otherwise. This is not full-paper verification for every academic result. A future full-text adapter must separately satisfy source terms, robots rules and per-document licensing.

Both sides now use the same original-coordinate-preserving markup/entity, explicit citation and line-break hyphen cleanup before Unicode token normalization. Ambiguous attached indexing such as array[12] remains literal. The matcher seeds five-word sequences, extends normalized contiguous passages and requires at least eight words. Window boundaries cannot shorten words or join genuinely omitted source tokens. Scores use the union of matched target words, so overlaps do not count twice. Unicode offsets support original-text highlights. This upgrade retains exhaustive seeds for verification rather than replacing them with sparse fingerprints; no embeddings or semantic paraphrase score is claimed.

Quote and bibliography controls change the score numerator/denominator, not the retained evidence. Reports give before-exclusion coverage, quoted/bibliography matched-word counts and adjusted coverage. Categories may overlap. Recognition is approximate and does not judge whether a citation is valid. Abstract matches are labeled as abstract evidence. Snippets and metadata never enter the verified score. An inaccessible source is not a checked source. No readable sources, incomplete computation or verification failure returns no score, with coverage where available.

## Sources checked and progress

The browser uses NDJSON streamed progress on the same POST /api/analyze connection: progress, result or error events. API clients without the NDJSON Accept header retain a JSON response. No instance-local job repository is needed. Reports include unique candidates, checked page/abstract text, snippet-only and metadata-only leads, capped/skipped sources, blocked/timed-out/rate-limited requests and elapsed time. Partial coverage is prominent in UI and exports.

## Cache and privacy

A thread-safe, process-local provider-response cache has a five-minute TTL, 128-entry and 16 MiB encoded-response cap. SHA256 keys cover provider, query, settings and credential scope. Only allowlisted candidate fields are retained; raw query echoes, documents and keys are not cached. Errors are not cached. Expiry is enforced on access; process termination clears the cache. Responses may themselves contain excerpts that appear on public source pages. There is no promise of cache hits across serverless instances or restarts, and no guaranteed cost savings.

Short excerpts leave this app for Tavily and enabled APIs; for short submissions an excerpt can include the entire text. Uploaded documents are not saved and application request logging is disabled. Provider retention is outside our control. Tavily's public privacy policy describes purpose/account/legal retention rather than a fixed API-query TTL and may allow query use/sharing; account-specific contracts can differ. See /privacy in the app and docs/provider-notes.md for policy links. Downloaded reports contain document text and source evidence.

## Verification and benchmark

Run `python -m unittest discover -s tests -q`, `node tests/test_report.mjs`, and `node tests/test_stream.mjs`. Tests cover exact matching, Unicode coordinates, exclusions, overlap union, provider scope, budget failures, cache expiry/cap/isolation, structured stream errors and exports.

Public benchmark fixtures live in evaluation/fixtures.json. `python benchmark.py run` measures Tavily-only discovery/retrieval/verification; `--academic` additionally tests enabled academic providers. Live runs use your API allowance. `python benchmark.py prepare` recreates a convenience sample from public URL lookups and can fail or change excerpts as pages change. Fixtures retain short attributed quotations, dates and provenance rather than a full corpus. The India fixture was independently checked against the Wikipedia lead when automated prose extraction failed.

Metrics: expected-source discovery / copied cases; source-text retrieval conditional on discovery; verified source matching conditional on retrieval; and end-to-end verified cases / copied cases. Offline originals, quoted/cited text and synthetic light edits isolate matcher behavior; separate live controls retain incomplete checks as unavailable rather than negative predictions. No production precision or population false-positive estimate follows from a few synthetic controls. Preparation through Tavily biases the sample toward retrievable pages. No independent exact-phrase engine baseline is included, so provider superiority is not established. Read evaluation/results-tavily.json and evaluation/README.md for measured outcomes and limitations.

## Frozen private held-out benchmark

See evaluation/heldout-status.md. The private pointer-only manifest has117 records:100 ready and17 unresolved Indian thesis pointers excluded from evaluation. Source URLs/DOIs, metadata license evidence, retrieval dates, passage offsets and hashes are stored; third-party text is fetched at test time. Authored original control text is stored separately. Original/quote tuning regressions are in evaluation/tuning-controls-normalized.json and are not held-out accuracy.

The cohort SHA256 and final code/settings lock are in evaluation/private/, excluded from Git and HTTP assets. The final settings lock supersedes collection-time code hashes without changing the cohort. No held-out search outcomes have been evaluated or inspected. No held-out accuracy claim or confidence interval is available yet. Paper/report cases currently target abstracts; thesis pointers remain a coverage gap. A second provider is deferred at the user's request until an authorized key is available; paraphrase detection remains deferred.
