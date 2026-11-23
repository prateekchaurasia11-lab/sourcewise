export function highlightSegments(text, ranges) {
  // Python offsets count code points; JavaScript string slices count UTF-16 units.
  const chars = Array.from(text),
    merged = [];
  for (const range of [...ranges].sort((a, b) => a.start - b.start)) {
    const start = Math.max(0, range.start),
      end = Math.min(chars.length, range.end);
    if (end <= start) continue;
    const last = merged.at(-1);
    if (last && start <= last.end) last.end = Math.max(last.end, end);
    else merged.push({ start, end });
  }
  const output = [];
  let cursor = 0;
  for (const { start, end } of merged) {
    if (start > cursor)
      output.push({
        text: chars.slice(cursor, start).join(""),
        matched: false,
      });
    output.push({ text: chars.slice(start, end).join(""), matched: true });
    cursor = end;
  }
  if (cursor < chars.length)
    output.push({ text: chars.slice(cursor).join(""), matched: false });
  return output;
}

const escape = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const sourceLink = (source) => {
  try {
    const url = new URL(source.url);
    if (
      ["https:", "http:"].includes(url.protocol) &&
      !url.username &&
      !url.password
    )
      return /* HTML */ `<a href="${escape(url.href)}" rel="noopener noreferrer"
        >${escape(source.name)}</a
      >`;
  } catch {}
  return escape(source.name);
};

export function htmlReport(report) {
  const pages = report.target.pages
    .map((text, page) => {
      const ranges = report.matches.flatMap((m) =>
        m.target_spans.filter((s) => s.page === page),
      );
      const body = highlightSegments(text, ranges)
        .map((s) =>
          s.matched ? `<mark>${escape(s.text)}</mark>` : escape(s.text),
        )
        .join("");
      return /* HTML */ `<section>
        <h2>Page ${page + 1}</h2>
        <pre>${body}</pre>
      </section>`;
    })
    .join("");
  const sources = report.sources
    .map(
      (s) =>
        /* HTML */ `<li>
          ${sourceLink(s)}: ${s.matched_tokens} scored words;
          ${s.verified_matched_tokens ?? s.matched_tokens} verified words;
          ${escape(s.text_kind || "retrieved text")}${s.truncated ? " (text capped)" : ""}${s.verification_windowed ? " (selected verification windows)" : ""}
        </li>`,
    )
    .join("");
  const evidence = report.matches
    .map((m) => {
      const source = report.sources[m.source_id];
      const excerpt = (pages, spans) =>
        spans
          .map((s) => Array.from(pages[s.page]).slice(s.start, s.end).join(""))
          .join("\n");
      return /* HTML */ `<article>
        <h3>
          ${sourceLink(source)} · ${m.words} verified words /
          ${m.scored_words ?? m.words} scored
        </h3>
        <p>Document: ${escape(excerpt(report.target.pages, m.target_spans))}</p>
        <p>Source: ${escape(excerpt(source.pages, m.source_spans))}</p>
      </article>`;
    })
    .join("");
  const accounting = report.scoring
    ? /* HTML */ `<h2>Score accounting</h2>
        <pre>${escape(JSON.stringify(report.scoring, null, 2))}</pre>
        <p>
          Quotation and bibliography categories may overlap. All verified
          evidence remains below, including excluded words.
        </p>`
    : "";
  const coverage = report.search
    ? /* HTML */ `<h2>Sources checked</h2>
        <p>
          ${report.search.partial ? "Partial coverage. " : ""}A low score does
          not prove originality.
        </p>
        <pre>${escape(JSON.stringify(report.search, null, 2))}</pre>`
    : "";
  return /* HTML */ `<!doctype html>
    <html lang="en">
      <meta charset="utf-8" /><meta
        name="viewport"
        content="width=device-width,initial-scale=1"
      /><title>Sourcewise comparison report</title
      ><style>
        body {
          max-width: 850px;
          margin: 48px auto;
          padding: 0 24px;
          color: #242e29;
          font:
            16px/1.6 Georgia,
            serif;
        }
        h1,
        h2,
        h3 {
          font-family: system-ui, sans-serif;
        }
        pre {
          white-space: pre-wrap;
          overflow-wrap: anywhere;
          font: inherit;
        }
        mark {
          background: #f6dfa0;
          color: #242e29;
        }
        section,
        article {
          margin: 36px 0;
        }
        article {
          border-top: 1px solid #bbb;
          padding-top: 12px;
        }
        @media print {
          section {
            break-before: page;
          }
        }
      </style>
      <h1>Document comparison</h1>
      <p>${escape(report.target.name)}</p>
      <p>
        <strong
          >${report.coverage === null ? "Not enough eligible text" : escape(report.coverage) + "% matching text"}</strong
        >
        · ${report.matched_tokens} of ${report.eligible_tokens} eligible words
      </p>
      <p>${escape(report.scope)}</p>
      <p>${escape(report.method)} · ${escape(report.created_at)}</p>
      ${accounting}${coverage}
      <h2>Source collection</h2>
      <ul>
        ${sources}
      </ul>
      <h2>Analysis settings</h2>
      <pre>${escape(JSON.stringify(report.options, null, 2))}</pre>
      <p>${report.limitations.map(escape).join(" ")}</p>
      ${pages}
      <h2>Paired passage evidence</h2>
      ${evidence || "<p>No matching passages met the selected minimum.</p>"}
    </html>`;
}
