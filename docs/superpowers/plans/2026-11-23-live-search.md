# Live Search Implementation Plan

> Implement inline using executing-plans; user explicitly approved building the design.

**Goal:** Improve live discovery and defensible reporting without a corpus database.
**Architecture:** Stream progress on the request; parallel bounded provider calls; reuse verification and exports.
**Tech Stack:** Python standard library, pypdf, existing JavaScript UI.
**Spec:** ../specs/2026-11-23-live-search-design.md

## Global Constraints
No stored documents, paid upgrades, corpus downloads or arbitrary URL crawling. Provider-only bounded memory cache. Excerpts leave the app. No claims about provider deletion. No downloads above 50 GB.

## Review Focus
Timeouts cannot silently become clean scores; cache cannot retain query echoes/documents; quoted matches remain visible; metadata cannot count as full-text verification; worker concurrency must not bypass pacing or request budgets.

### Task 1: Query selection, response cache and score accounting
- [x] Write/run failing tests for distinctive distributed passages, quote/reference selection exclusions, cache TTL/cap/echo stripping and score-only exclusions.
- [x] Add query_selection.py and response_cache.py; extend similarity.py with score_report(target, report, options), keeping compare_documents unchanged for existing callers.
- [x] Run Python tests; expected all pass.

### Task 2: Provider adapters and bounded scan
- [x] Write/run failing tests for parser scope, metadata/snippet exclusion, partial failure and time budget.
- [x] Add live_providers.py and scan_runtime.py; extend check_web(document, key, options=None, progress=None, budget=60, academic=True). Retain Tavily-only mode for controlled benchmarks.
- [x] Run Python tests; expected all pass.

### Task 3: HTTP stream and UI
- [x] Write/run failing integration tests for NDJSON progress/results and options.
- [x] Modify app.py, static/app.js, index.html and report.js: stream progress, show coverage, score exclusions and privacy links. Preserve JSON API support.
- [x] Run Python and JS suites, then browser verification.

### Task 4: Benchmark, docs and review
- [x] Add provenance-bearing fixtures and live/offline evaluation runner; controls include originals, quotes and paraphrases.
- [x] Run live recall benchmark within free allowance; record separate denominators and limitations.
- [x] Update README, PRODUCT and privacy notes; fresh review and relevant regression tests.

## Ledger
Pre-flight: scoring consumes original token coordinates; streaming reuses POST and has no job database. Provider adapters return candidate dictionaries with explicit text scope. Existing git repository has no commits: preserve user's untracked project; do not create worktree or commit unrelated baseline.

Tasks 1-3 implemented; Python suite: 47 passed. Node report and streaming checks passed. Ruling: no new durable cache or Vercel deployment; same-request streaming avoids instance affinity. Existing core comparator remains unchanged for its original callers; web scoring uses target-only exclusions after full evidence verification.

Final verification: 52 Python tests passed; Node report and stream checks and app.js syntax passed. Fresh reviewer reproduced three bugs; failing regression tests and fixes addressed all three; re-review found no additional critical issues. Retry-After dates and cache cap/settings isolation tested.
Browser: known public passage 100% matching with nine sources checked. Quoted/cited variant retained11 verified quote words,23.4% raw matching,0% adjusted score. Timeout/rate-limit/metadata counts visible. Mobile no horizontal overflow. Updated local servers listen on8765 and8766.
Benchmark: final20-case Tavily-only run found10 expected sources, retrieved10 and verified8. Live original controls0/4 false positives; four synthetic light edits missed. Offline quote controls retained evidence but adjusted score0%. Caveats in evaluation/README.md. No exact-phrase baseline or multi-provider comparative recall claimed.
Ruling: approved inline build in existing uncommitted workspace; no baseline commits, dependency installation, publishing or stored corpus. Original app backend restarted after verifying PID/command. Provider cache is bounded process-local optimization with no serverless savings promise.
