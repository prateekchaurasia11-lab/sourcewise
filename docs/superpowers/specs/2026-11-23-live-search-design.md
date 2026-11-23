# Approved live-search upgrade

User approved live search without a stored corpus, with these amendments: cache provider responses only; optional score exclusions retain all evidence; negative and paraphrase benchmark controls; parallel bounded scans with streamed progress; provider retention disclosures.

Reuse documents.py, contiguous matching, Unicode offsets, overlap union and report exports. Add distinct passage selection (12–25 words, up to 20 queries, spread across eligible document regions). Quotation/reference text stays in matching but is omitted from search selection when alternatives exist. Short documents still work with eight words.

Use a 60-second scan budget, including matching; bound HTTP operations by a shared deadline, six provider workers, limited attempts and provider pacing. Report partial coverage and individual blocked/timed-out requests; never manufacture a clean score when no source text is readable. Stream NDJSON progress on the same POST connection, avoiding server-local job storage that would fail on serverless instances. Keep JSON response support for API callers.

Cache only allowlisted candidate response fields, keyed by SHA256(provider/query/settings/credential scope), TTL 5 minutes, maximum 16 MiB and 128 entries. No submitted document, raw query echo, API keys or document logs. Process-local only: no cost saving claims on serverless infrastructure.

Add live Wikipedia, OpenAlex, Crossref, arXiv, Semantic Scholar, CORE adapters, with CORE conditional on a user key. Each candidate declares metadata/abstract/full-text scope. Metadata-only results and snippets are unverified leads; exact abstract matches are labeled abstract evidence. No automatic request to arbitrary result URLs or paywall/bot bypass. Follow official API routes, per-provider pacing, license/provenance labels and bounded retries.

Scoring excludes target quotation and/or bibliography tokens only on request; retain complete verified evidence and report raw coverage, adjusted coverage, quotation and bibliography matched-word counts separately. Do not infer plagiarism from citations or paraphrases. Show coverage and limitations in UI and exports.

Benchmark: 20 short public copied passages from distinct Wikipedia/arXiv/blog sources plus original, quoted-and-cited and lightly paraphrased controls. Measure expected-source discovery, source-text retrieval and exact verified matching independently, with failure denominators and no claim of global recall. Preserve provenance and dates. Live run consumes existing free API allowance only.

Approaches: user selected live multi-provider search over a corpus database. Memory cache is a bounded optimization; durable KV deferred. No Vercel deployment or new service registration in this change; existing stdlib server remains local.
