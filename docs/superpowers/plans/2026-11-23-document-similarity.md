# Document Similarity Checker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Build a local document checker that compares a submitted PDF, DOCX or TXT against user-supplied source files and exports an evidence-backed report.

**Architecture:** A Python local HTTP service extracts documents, finds exact and near-exact copied passages using token fingerprints with text verification, and returns merged token ranges mapped to original page text. A browser interface displays the document, sources, exclusions and report.
**Tech Stack:** Python standard-library HTTP server, installed pypdf for PDFs, zipfile/XML for DOCX, HTML/CSS/JavaScript. No external model or service dependency in this stage.
**Spec:** https://chatgpt.com/space/page_2cfcb1a84bc481919636a42883229aa5
**Status:** Proposed first implementation stage, 23 November 2026. Platform choices are implementation recommendations.

## Global Constraints

- Run on Windows and bind to 127.0.0.1 only.
- Support PDF, DOCX and UTF-8 TXT; scanned PDFs without extractable text receive an explicit OCR-needed message.
- Compare only the source files supplied for the check; display that coverage beside the score.
- Keep documents in memory for a request, with no external uploads or persistent document repository.
- Similarity is matching text coverage, not a plagiarism verdict.
- AI detection, semantic paraphrase detection and web-wide retrieval are separate future stages.
- Do not display simulated AI scores or claim Turnitin-equivalent results.
- Preserve source text and page offsets; count each matching eligible token once.
- Apply bibliography, quoted-text and minimum-match exclusions consistently to numerator and denominator.
- Reject unsupported, corrupt and oversized files; cap each file at 10 MiB, each request at 50 MiB and each check at 20 source files.

## File Structure

- app.py: loopback server, multipart upload validation, analysis endpoint and static files.
- documents.py: PDF/DOCX/TXT extraction and original-text token offsets.
- similarity.py: candidate fingerprints, verified matching spans, exclusions and coverage.
- static/index.html, static/style.css, static/app.js: accessible upload, report and export UI.
- tests/test_documents.py, tests/test_similarity.py, tests/test_app.py: meaningful behavior tests using unittest.
- requirements.txt: pypdf dependency declaration.
- README.md: setup, run commands, corpus coverage and limitations.

## Review Focus

- Empty or scanned files must not receive a reassuring zero score.
- Identical passages matched to multiple sources must not inflate coverage.
- PDF extraction and Unicode normalization must not shift visible highlights.
- Excluded references and quotations must not count toward coverage.
- Upload limits, file errors and unsafe filenames must not expose arbitrary local files.

### Task 1: Document extraction

**Files:** documents.py, tests/test_documents.py, requirements.txt.
**Interfaces:** extract_document(name: str, data: bytes) -> Document; Document contains name, pages and tokens; each Token carries normalized text, page index and original start/end character offsets.

- [ ] Write tests for TXT Unicode offsets, DOCX paragraph extraction, a generated PDF fixture, unsupported input and corrupt files.
- [ ] Run python -m unittest tests.test_documents -v and confirm the new behavior fails before implementation.
- [ ] Implement extraction using pypdf, standard-library ZIP/XML and UTF-8 decoding. Reject empty extracted content with a typed error. Bound DOCX ZIP expanded size to prevent decompression exhaustion.
- [ ] Run extraction tests and confirm every highlight range slices the original intended text.

### Task 2: Verified passage matching

**Files:** similarity.py, tests/test_similarity.py.
**Interfaces:** compare_documents(target: Document, sources: list[Document], options: Options) -> Report. Options contains minimum_words (default 8), exclude_quotes and exclude_bibliography. Report contains coverage, eligible_tokens, matched_tokens, source summaries and original-text spans.

- [ ] Write tests asserting identical eligible text yields 100; disjoint text yields 0; duplicated source files leave overall coverage unchanged; matches under minimum_words are excluded; quotations and bibliography exclusions affect both counts; no eligible tokens returns an unavailable score.
- [ ] Run python -m unittest tests.test_similarity -v and observe expected failures.
- [ ] Implement token shingles and positional fingerprints, verify candidate text, extend verified runs and merge matching target intervals. Keep source-specific evidence even when global coverage overlaps. Return bounded results for repetitive inputs.
- [ ] Pass the tests and compare optimized matching against a simple exhaustive reference matcher on small seeded random inputs.

### Task 3: Local analysis endpoint

**Files:** app.py, tests/test_app.py.
**Interfaces:** POST /api/analyze accepts one target, up to 20 sources and validated options; returns Report JSON or a structured error. GET / serves the UI; GET static paths uses a fixed asset allowlist.

- [ ] Write tests for successful analysis, unsupported file errors, request/file/count limits, path traversal, invalid options and a check with no usable sources.
- [ ] Run python -m unittest tests.test_app -v and observe the expected failures.
- [ ] Implement a loopback-only server with explicit content lengths, multipart parsing, same-origin checks and JSON errors. Never evaluate document contents or use submitted filenames as filesystem paths.
- [ ] Pass endpoint tests and smoke-test a real multipart request against the running server.

### Task 4: Review interface and export

**Files:** static/index.html, static/style.css, static/app.js.
**Consumes:** the exact Report schema from Task 2.

- [ ] Build keyboard-accessible target/source file inputs, minimum-match control, exclusions, progress and actionable error states.
- [ ] Render report text with text nodes, matched ranges and source selection; never inject uploaded content as HTML.
- [ ] Display source-collection scope, eligible word count and unavailable-score states. Show pages as extracted text with page numbers; faithful original PDF overlays are a later enhancement.
- [ ] Export the current report as JSON and a standalone printable HTML report with escaped text, source evidence and exclusions.
- [ ] Verify successful upload, exclusions/recalculation, source navigation, error recovery, keyboard operation and narrow-screen layout in a browser.

### Task 5: End-to-end verification and delivery

**Files:** README.md and any fixes supported by test results.

- [ ] Run python -m unittest discover -s tests -v.
- [ ] Use the supplied original seminar PDF as an extraction fixture only; compare it with an identical user-selected copy and confirm full eligible-text coverage.
- [ ] Confirm identical-source coverage stays unchanged when the same source is supplied twice; confirm there is no stored user document after a check.
- [ ] Test downloaded JSON and HTML reports against the displayed results.
- [ ] Document the installed interpreter, setup and launch commands, limits, corpus coverage and OCR/semantic/AI boundaries.
- [ ] Deliver the working launch command and verification results; disclose any UI checks that could not be performed.

## Subsequent Stages

After this checker works: evaluate lexical plus semantic source retrieval on PAN research benchmarks, add controlled source acquisition, then benchmark Fast-DetectGPT and Binoculars separately. Acquisition of new repositories, services, datasets and model weights requires the existing project approval boundaries and term checks.
