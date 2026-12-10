import { highlightSegments, htmlReport } from "./report.js";
import { readEvents } from "./stream.js";
import { apiRequest, deploymentConfig, backendConfig } from "./api-client.js";
const $ = (id) => document.getElementById(id);
let report = null,
  selectedSource = null;
const text = (tag, value, className) => {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
};
const excerpt = (pages, spans) =>
  spans
    .map((s) => Array.from(pages[s.page]).slice(s.start, s.end).join(""))
    .join("\n");
function invalidate() {
  $("target-name").textContent =
    $("target").files[0]?.name || "Choose a document";
  $("file-panel").hidden = $("mode-text").checked;
  $("text-panel").hidden = !$("mode-text").checked;
  if (report) {
    $("status").textContent =
      "Input changed. Check again to refresh the result.";
    $("export-json").disabled = true;
    $("export-html").disabled = true;
  }
}
$("check-form").addEventListener("input", invalidate);
$("page").addEventListener("change", renderPage);
function renderPage() {
  if (!report) return;
  const page = Number($("page").value),
    matches = report.matches.filter(
      (m) => selectedSource === null || m.source_id === selectedSource,
    );
  const ranges = matches.flatMap((m) =>
    m.target_spans.filter((s) => s.page === page),
  );
  $("paper").replaceChildren(
    ...highlightSegments(report.target.pages[page], ranges).map((s) =>
      text(s.matched ? "mark" : "span", s.text),
    ),
  );
  $("passages").replaceChildren();
  const visible = matches.filter((m) =>
    m.target_spans.some((s) => s.page === page),
  );
  if (!visible.length)
    $("passages").append(
      text("p", "No verified matching passages on this page.", "help"),
    );
  for (const m of visible.slice(0, 40)) {
    const source = report.sources[m.source_id],
      box = text("section", "", "passage");
    box.append(
      text(
        "strong",
        `${m.words} verified words / ${m.scored_words ?? m.words} scored / ${source.name}`,
      ),
    );
    box.append(text("p", excerpt(report.target.pages, m.target_spans)));
    box.append(
      text(
        "small",
        `${source.text_kind === "abstract" ? "Abstract evidence" : "Source text"} - ${source.verification_windows ? "retrieved window" : "page"} ${m.source_spans[0].page + 1}`,
      ),
    );
    box.append(
      text("p", excerpt(source.pages, m.source_spans), "source-excerpt"),
    );
    $("passages").append(box);
  }
  if (visible.length > 40)
    $("passages").append(
      text(
        "p",
        "Showing the first 40 passages. Export includes all evidence.",
        "help",
      ),
    );
}
function renderSources() {
  $("matching-sources").replaceChildren();
  for (const source of [
    { id: null, name: "All sources", matched_tokens: report.matched_tokens },
    ...report.sources,
  ]) {
    const button = text(
      "button",
      "",
      "source-button" + (selectedSource === source.id ? " active" : ""),
    );
    button.type = "button";
    button.setAttribute("aria-pressed", String(selectedSource === source.id));
    button.append(
      text("span", source.name),
      text("span", `${source.matched_tokens} scored words`),
    );
    button.addEventListener("click", () => {
      selectedSource = source.id;
      renderSources();
      renderPage();
    });
    $("matching-sources").append(button);
    if (source.text_kind)
      $("matching-sources").append(
        text(
          "small",
          `${source.provider} / ${source.text_kind === "abstract" ? "Abstract only" : "Retrieved page text"}`,
          "help",
        ),
      );
    if (source.url) {
      const link = text("a", "Open source ↗", "source-link");
      link.href = source.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      $("matching-sources").append(link);
    }
  }
}
function renderCoverage(search) {
  const c = search.coverage || {};
  $("coverage-panel").hidden = false;
  $("coverage-note").textContent =
    `${search.partial ? "Partial coverage. " : ""}${search.requests} provider searches / ${search.cache_hits || 0} memory-cache hits / ${search.elapsed_seconds ?? "?"}s. Results may be incomplete or outdated.`;
  const labels = {
    discovered_sources: "Unique candidates discovered",
    checked_sources: "Sources with text checked",
    full_text_sources: "Retrieved page text",
    abstract_sources: "Abstracts only",
    snippet_only_sources: "Snippet-only leads (not scored)",
    metadata_only_sources: "Metadata-only leads (not scored)",
    blocked_requests: "Blocked provider requests",
    timed_out_requests: "Timed-out provider requests",
    rate_limited_requests: "Rate-limited provider requests",
    failed_requests: "Other failed provider requests",
    limited_sources: "Sources not checked due to limits",
    truncated_sources: "Sources truncated at the hard text cap",
    windowed_sources: "Sources checked in selected text windows",
  };
  $("coverage-counts").replaceChildren();
  for (const [key, label] of Object.entries(labels))
    $("coverage-counts").append(
      text("dt", label),
      text("dd", String(c[key] || 0)),
    );
  if (search.verification_status && search.verification_status !== "complete")
    $("coverage-counts").append(
      text("dt", "Verification"),
      text("dd", search.verification_status.replaceAll("_", " ")),
    );
  for (const [name, status] of Object.entries(search.providers || {}))
    $("coverage-counts").append(
      text("dt", name),
      text("dd", status.replaceAll("_", " ")),
    );
  const leads = search.unverified_leads || [];
  $("unverified-section").hidden = !leads.length;
  $("unverified-leads").replaceChildren();
  for (const lead of leads.slice(0, 30)) {
    const box = text("p", "", "help"),
      link = text("a", lead.title);
    link.href = lead.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    box.append(
      link,
      text("span", ` / ${lead.provider} / ${lead.kind}. ${lead.reason}`),
    );
    if (lead.snippet) box.append(text("span", ` Snippet: ${lead.snippet}`));
    $("unverified-leads").append(box);
  }
}
$("check-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("error").hidden = true;
  const target = $("mode-file").checked ? $("target").files[0] : null,
    pasted = $("mode-text").checked ? $("document-text").value : "";
  const fail = (message) => {
    $("error").textContent = message;
    $("error").hidden = false;
  };
  if (!target && !pasted.trim())
    return fail("Choose a document or paste the text you want to check.");
  if (target && target.size > 10 * 1024 * 1024)
    return fail("The document must be at most 10 MiB.");
  const key = $("api-key").value.trim(),
    form = new FormData();
  if (target) form.append("target", target);
  else form.append("text", pasted);
  if (key) form.append("api_key", key);
  form.append(
    "options",
    JSON.stringify({
      exclude_quotes: $("exclude-quotes").checked,
      exclude_bibliography: $("exclude-bibliography").checked,
    }),
  );
  $("inputs").disabled = true;
  $("example").disabled = true;
  $("export-json").disabled = true;
  $("export-html").disabled = true;
  $("analyze").textContent = "Checking the web…";
  $("status").textContent =
    "Discovering sources and verifying text within the scan budget…";
  $("workspace").setAttribute("aria-busy", "true");
  report = null;
  $("results").hidden = true;
  $("empty").hidden = false;
  $("coverage-panel").hidden = true;
  const started = Date.now(),
    timer = setInterval(() => {
      $("analyze").textContent =
        `Checking / ${Math.floor((Date.now() - started) / 1000)}s`;
    }, 1000);
  try {
    const response = await apiRequest("/api/analyze", {
      method: "POST",
      body: form,
      headers: { Accept: "application/x-ndjson" },
    });
    report = await readEvents(response, (e) => {
      $("status").textContent =
        e.message +
        (e.total ? ` (${e.completed ?? 0}/${e.total} provider searches)` : "");
    });
    selectedSource = null;
    $("score").textContent =
      report.coverage === null ? "Unavailable" : `${report.coverage}%`;
    $("word-count").textContent =
      `${report.matched_tokens.toLocaleString()} of ${report.eligible_tokens.toLocaleString()} eligible words / ${report.excluded_tokens.toLocaleString()} excluded`;
    $("search-scope").textContent = report.scope;
    const s = report.scoring;
    $("score-accounting").textContent = s
      ? `Before exclusions: ${s.raw_coverage}% / Quoted matches: ${s.quoted_matched_words} words / Bibliography matches: ${s.bibliography_matched_words} words / Excluded matching words: ${s.excluded_matched_words}. Categories can overlap.`
      : "";
    renderCoverage(report.search);
    $("document-name").textContent = report.target.name;
    $("page").replaceChildren(
      ...report.target.pages.map((_, i) => {
        const option = text("option", String(i + 1));
        option.value = String(i);
        return option;
      }),
    );
    $("status").textContent =
      `Checked ${report.sources.length} sources using ${report.search.requests} provider searches. ${report.search.partial ? "Partial coverage. " : ""}A low score does not prove originality.`;
    renderSources();
    renderPage();
    $("empty").hidden = true;
    $("results").hidden = false;
    $("export-json").disabled = false;
    $("export-html").disabled = false;
  } catch (error) {
    if (error.search) renderCoverage(error.search);
    fail(
      error.message ||
        "Could not connect. Check that the local server is running.",
    );
    $("status").textContent = "Check not completed. No score is available.";
  } finally {
    clearInterval(timer);
    $("inputs").disabled = false;
    $("example").disabled = false;
    $("analyze").replaceChildren(
      document.createTextNode("Check similarity "),
      text("span", "→"),
    );
    $("workspace").removeAttribute("aria-busy");
  }
});
function download(content, type, name) {
  const url = URL.createObjectURL(new Blob([content], { type })),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
$("export-json").addEventListener("click", () => {
  if (report)
    download(
      JSON.stringify(report, null, 2),
      "application/json",
      "sourcewise-report.json",
    );
});
$("export-html").addEventListener("click", () => {
  if (report)
    download(htmlReport(report), "text/html", "sourcewise-report.html");
});
$("example").addEventListener("click", () => {
  $("mode-text").checked = true;
  $("document-text").value =
    "A scramjet compresses incoming air through shock waves before fuel is injected into a supersonic stream.";
  invalidate();
  $("status").textContent =
    "Sample text loaded. Check against live web and academic sources.";
});
backendConfig()
  .then((config) => {
    $("analyze").disabled = false;
    $("access-section").hidden = !config.auth_required;
    if (config.auth_required) {
      $("key-status").textContent =
        "Private hosted backend. Enter its access code; your own Tavily API key is optional for academic-only checks.";
    }
    if (config.demo) {
      $("workspace-label").textContent = "Public demo";
      $("key-status").textContent =
        "Public demo: no sign-in needed. Six scan attempts per hour are shared by all visitors. Add your own Tavily key for web search, or use academic-only checks without one.";
    }
    if (config.key_configured) {
      $("key-status").textContent =
        config.auth_mode === "oauth"
          ? "Connected through Tavily browser sign-in. No API key entry needed."
          : "A Tavily key is configured on the local server.";
      $("api-key").placeholder = "Connected / optional API key override";
    }
  })
  .catch((error) => {
    $("status").textContent =
      error.message || "Backend unavailable. Check deployment settings.";
    $("error").textContent = error.message || "Backend unavailable.";
    $("error").hidden = false;
    $("analyze").disabled = true;
  });
deploymentConfig()
  .then((config) => {
    if (config.hosted) {
      if ($("workspace-label").textContent === "Local workspace")
        $("workspace-label").textContent = "Hosted workspace";
      const link = text("a", "Privacy and provider retention");
      link.href = "/privacy";
      link.target = "_blank";
      link.rel = "noopener";
      const host = config.backend
        ? new URL(config.backend).hostname
        : "not connected";
      $("privacy-summary").replaceChildren(
        document.createTextNode(
          `Hosted mode: your full document and optional Tavily key go to the Python backend (${host}) over HTTPS. Private deployments also send the access code you enter. Short excerpts then go to search APIs. `,
        ),
        link,
      );
    }
  })
  .catch(() => {});
