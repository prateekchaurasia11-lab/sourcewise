# Frozen private benchmark — no held-out outcomes evaluated

The user requested finalization/freeze without a second provider because no Brave API key is available. Paraphrase detection is deferred. There are no held-out accuracy numbers to report.

## Frozen records

The private manifest is `evaluation/private/manifest.json`, with an independent SHA256 file. It contains 117 records:

| Family | Records | Status |
|---|---:|---|
| English Wikipedia | 22 | Ready; introductory plaintext, API rights metadata |
| Hindi Wikipedia | 22 | Ready; introductory plaintext, API rights metadata |
| Open-access papers | 18 | Ready; Europe PMC abstract evidence with allowed license metadata |
| Global reports | 22 | Ready; OpenAlex report abstracts with primary-location CC BY metadata |
| Indian theses | 17 | Shodhganga pointers only; unverified license/access, no passage selected, excluded from scoring |
| Newly authored original controls | 8 | Ready; four English and four Hindi |
| Quoted-and-cited controls | 8 | Ready; derived at runtime from four English/four Hindi source pointers |
| **Total** | **117** | **100 ready; 17 pointer-only/pending** |

No third-party source bodies or copied passages are stored in the manifest. Ready copied cases retain metadata URL/DOI, license string and evidence field, retrieval date, passage offsets, source-body hash and passage hash. Original control text is newly authored and stored explicitly; quoted controls store a recipe and source-case reference. At test time, the retriever fetches official API text and checks both hashes. Source drift invalidates the saved offsets and must be counted as unavailable, never a clean non-match.

This is a metadata-sourced convenience sample, not a representative random sample. Paper/report cases currently cover abstracts rather than full documents. The Indian thesis group remains a real coverage gap: pointer-only records are not 17 completed thesis tests. No Shodhganga thesis body was fetched or redistributed. The ready set is disjoint by source URL from the inspected 20-case tuning set.

## Final settings lock

`evaluation/private/settings-final.json` and its hash file bind the frozen cohort hash to the final implementation hashes. This lock supersedes the collection-time code hashes in `manifest.settings`; review fixes occurred after metadata collection and before any held-out search/outcome was evaluated. The cohort itself was not changed.

Locked settings: 12-word distinctive unquoted queries, up to 20 queries, eight-word verified runs, symmetric-text-v2 cleanup, 500,000-character retained-source cap, up to three 24,000-character verification windows, and no paraphrase classifier. Individual provider responses remain bounded at 12 MiB. Source/token/work/time limits still apply.

Do not overwrite the manifest or silently retune after inspecting outcomes. Before evaluation, validate both file hashes and the pinned code hashes. If a necessary implementation change occurs, document the protocol change before looking at results and lock a new settings revision; do not relabel inspected outcomes as untouched held-out data.

## Evaluation protocol for the next pass

1. Keep these records private; `.gitignore` excludes `evaluation/private/`, and the app does not serve this directory.
2. Resolve ready source pointers in memory and validate hashes. Keep the 17 unresolved thesis records outside all score denominators until access/license and passage hashes are established through a separately documented protocol.
3. Run the frozen Tavily policy once and then the authorized second-provider addition on exactly the same ready cases/settings. Log expected-source ranks, canonical paper aliases, actual source text returned, window coverage, normalization version, failures and added request/credit cost. Never use known ground-truth text as proof of retrieval unless it was fetched through an allowed source route for a discovered candidate.
4. Report expected-source discovery recall, retrieval success conditional on discovery, and end-to-end verified recall with explicit denominators. Report original-control false-positive rate separately; properly cited quote evidence is not a plagiarism verdict.
5. Separate provider/ground-truth fetch failures and source drift from negatives. Also report total planned-case coverage, so excluding unavailable cases cannot make recall look better silently.
6. Add descriptive Wilson 95% intervals for binomial rates, with numerators/denominators. Eight original controls still give weak false-positive evidence. Source-linked quoted/copy controls are not independent; use source-group analysis or clustered bootstrap for aggregate comparisons rather than pretending every record is independent.
7. Do not describe historical tuning-set results as held-out accuracy. No public accuracy claim is warranted before this evaluation and a representative larger sample.

No Brave account was created, no billing enabled, no new provider evaluated, and no corpus dataset downloaded. Production authentication, per-user/spend enforcement, hosting limits and source-specific access terms remain separate work.
