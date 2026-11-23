# Verification windows, symmetric normalization and frozen evaluation

User explicitly ordered implementation: bounded text retrieval/windows, symmetric cleanup and controls, inspect six remaining misses, freeze 100+ independent cases before evaluating a second provider, defer paraphrases. Use ponytail and inline execution.

- [x] Add tested original-coordinate-preserving normalized view used by documents.py on both sides. Restrict citation cleanup; preserve literal numbers and word order. Re-run original and quoted controls.
- [x] Raise bounded provider response/text limits; select up to three 24k-character source windows using query shingles, with hard 500k-character input cap. Mark input truncation and selective verification separately, retain window offsets and original evidence.
- [x] Inspect six saved undiscovered URLs; distinguish query failure from unproven index absence.
- [x] Lock settings on the tuning set, then collect/freeze 100+ provenance/license-checked held-out cases, with Hindi/Indian reports/theses and negative/quoted controls. Never run held-out queries or inspect failures before settings lock; do not claim synthetic cases are real theses.
- [x] Evaluate a second provider only if a usable authorized free account/key is available; otherwise preserve frozen artifacts and identify missing prerequisite. No paid registration, no downloads above 50 GB.
- [x] Run meaningful tests, independent review and relevant browser checks. Report tuning as tuning; held-out metrics only after a separate controlled evaluation.

## Completion ledger

Symmetric-text-v2 and bounded query-focused verification are implemented. Source words are normalized once in full bounded context and original tokens rebased into windows; cuts cannot manufacture partial-word matches. Genuine token omissions retain boundaries; adjacent token ranges preserve real cross-window matches. Conservative reference recognition retains array indices. Escaped Wikipedia citations are covered by a regression.

Verification:73 Python tests passed, Node report/stream suites and static formatting passed. Independent reviewer confirmed all reproduced window/normalization issues fixed. Live browser confirmed a known late-source passage matched and the coverage panel separately displayed selective windows, hard-cap truncation and provider failures.

Frozen cohort:117 private pointer-only records,100ready and17Indian thesis pointers pending license/access/passage validation. Original controls are authored; paper/report sources target abstracts. No held-out outcomes were evaluated. Final settings/code hashes supersede collection-time hashes; no case content was changed during final locking. JSON files use UTF-8/LF so raw-file SHA256 and canonical-text checks agree.

Six remaining misses are documented in evaluation/six-misses.csv:public English HTML pages, no observed PDF/paywall cause. Tavily index status remains unknown; query absence is not evidence of non-indexing.

User explicitly deferred the second provider because no Brave key is available. No account/billing actions or provider evaluation were attempted. Paraphrase detection remains deferred. These are intentional deferrals, not completed evaluations. See evaluation/heldout-status.md for the evaluation protocol and limitations.
