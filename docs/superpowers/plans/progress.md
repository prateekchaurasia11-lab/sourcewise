# Execution ledger — 2026-11-23-document-similarity.md

Ruling: New repository initialized on build/similarity-app in the approved empty workspace; there is no existing branch or product to isolate.
Pre-flight: extraction produces Document/Token for comparison; comparison produces JSON-compatible Report for HTTP and UI. No interface conflict.
Ruling: Use local code-led Operate interface and approved product brief; no additional design interview, because the user has already approved execution.
Ruling: Initial local ingestion has bounded file, expanded DOCX, extracted text and work limits; not a public hosted service.

Task 1: complete — extraction tests first failed for missing module, then passed for PDF/DOCX/TXT, invalid input, OCR-needed PDFs and Unicode positions.
Task 2: complete — comparison tests first failed for missing module, then passed; optimized matching agrees with an independent exhaustive matcher on 60 seeded cases.
Task 3: complete — real HTTP suite passed after loopback sandbox restrictions required elevated test execution. Validated uploads, count/size limits, traversal and host/origin checks.
Task 4: complete — UI example calculated 47.06% (16/34 words); source selection, settings invalidation, rerun, JSON and HTML downloads checked in browser. JavaScript tests verify escaping, Unicode positions and overlap merging. Desktop and narrow responsive layouts inspected; narrow document width does not overflow.
Final review: independent reviewer found multiline straight-quote exclusions, DOCX inline whitespace and canonical Unicode accent defects. Each was reproduced by a failing test before fixes; all three regressions now pass.
Ruling: Quotes spanning separate PDF pages and exact PDF-layout overlays remain documented limitations. Initial UI uses text-based page evidence.
Task 5: complete — 24 Python tests pass; JavaScript export checks pass; supplied 16-page PDF self-comparison gives 100% across 2 duplicate sources; browser-downloaded reports agree with visible results. No uploaded documents written to project files.
Verification: pypdf 6.21.4; bundled Python and Node 24.22.3 used. Expected pypdf warnings occur only for deliberately corrupt test fixtures.

2026-11-23: Approved live-search upgrade complete in Downloads/turnitin. See 2026-11-23-live-search.md for review/verification ledger, evaluation/README.md for measurements and docs/provider-notes.md for access/privacy/licensing boundaries.
