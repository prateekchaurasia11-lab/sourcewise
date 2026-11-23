"""Diagnostic-only benchmark: no production matcher or query changes.

Store rows, URLs, ranks, hashes and counters, never raw provider bodies. The
original benchmark is preserved. A fresh run cannot reconstruct historical ranks.
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

from documents import DocumentError, extract_document
from query_selection import COMMON, make_queries
from scan_runtime import ProviderError, local
from similarity import Options, compare_documents
from tavily_connection import read_oauth_token
from web_sources import tavily_search

ROOT = Path(__file__).parent / 'evaluation'
CAP = 35_000


def canonical(url, aliases=True):
    parts = urlsplit(url)
    host = (parts.hostname or '').lower().removeprefix('www.')
    path = parts.path.rstrip('/')
    if aliases and host in ('arxiv.org', 'export.arxiv.org'):
        host = 'arxiv.org'
        path = re.sub(r'^/(?:pdf|html)/', '/abs/', path)
        path = re.sub(r'(?:v\d+)?(?:\.pdf)?$', '', path)
    return host + path


def normalize_markup(value):
    """Counterfactual only: rendered-link text, entities and line-break hyphens."""
    value = re.sub(r'\[(?:\d+|[a-z])\](?:\(#[^)]*(?:cite|note)[^)]*\))?', '', value)
    value = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', value)
    value = re.sub(r'<[^>]+>', ' ', value)
    value = re.sub(r'(?<=\w)-\s*\n\s*(?=\w)', '', value)
    return html.unescape(value)


def matching_offset(target, value):
    # Overlap avoids splitting a short benchmark match at chunk boundaries.
    for start in range(0, len(value), 36_000):
        chunk = value[start:start + 40_000]
        try:
            source = extract_document('public-source.txt', chunk.encode('utf-8'))
            report = compare_documents(target, [source], Options())
        except DocumentError:
            continue
        if report['matches']:
            return start + report['matches'][0]['source_spans'][0]['start']
    return None


def analyze_result(fixture, response):
    target = extract_document('public-benchmark.txt', fixture['text'].encode('utf-8'))
    items = [r for r in response.get('results', []) if isinstance(r, dict)]
    expected = canonical(fixture['source_url'])
    found = [(rank, item) for rank, item in enumerate(items, 1)
             if canonical(item.get('url', '')) == expected]
    strict = any(canonical(r.get('url', ''), False) == canonical(fixture['source_url'], False) for r in items)
    row = {'id': fixture['id'], 'category': fixture['category'], 'expected_source': fixture['source_url'],
           'result_count': len(items), 'discovered': bool(found), 'strict_url_discovered': strict,
           'expected_rank': found[0][0] if found else None, 'returned_source': found[0][1].get('url') if found else '',
           'raw_text_returned': False, 'source_fetch_http_status': 'not_exposed_by_provider',
           'raw_characters': 0, 'page_cap': CAP, 'page_was_capped': False,
           'truncated_before_matching_run': None, 'matching_run_character_offset': None,
           'matcher_hit': False, 'uncapped_match': False, 'markup_normalized_match': False,
           'markup_normalized_capped_match': False,
           'any_result_match': False, 'bucket': 'not_discovered', 'reason': 'Expected URL absent from returned top results.'}
    for item in items:
        raw = item.get('raw_content')
        if isinstance(raw, str) and raw and matching_offset(target, raw[:CAP]) is not None:
            row['any_result_match'] = True
    if not found:
        return row
    # Select a usable duplicate when available; ranks still refer to original list.
    rank, item = max(found, key=lambda pair: len(pair[1].get('raw_content') or ''))
    row['text_result_rank'] = rank
    raw = item.get('raw_content')
    if not isinstance(raw, str) or not raw.strip():
        row.update(bucket='discovered_empty', reason='Expected URL found, but Tavily supplied no extracted text; blocking cause unknown.')
        return row
    row.update(raw_text_returned=True, raw_characters=len(raw), page_was_capped=len(raw) > CAP,
               response_text_sha256=hashlib.sha256(raw.encode()).hexdigest())
    offset = matching_offset(target, raw)
    capped = matching_offset(target, raw[:CAP]) is not None
    cleaned = matching_offset(target, normalize_markup(raw)) is not None
    cleaned_cap = matching_offset(target, normalize_markup(raw[:CAP])) is not None
    row.update(matcher_hit=capped, uncapped_match=offset is not None,
               matching_run_character_offset=offset, markup_normalized_match=cleaned,
               markup_normalized_capped_match=cleaned_cap,
               truncated_before_matching_run=(offset is not None and not capped and len(raw) > CAP))
    if capped:
        row.update(bucket='matched', reason='Existing matcher verified at least eight words in the current capped text.')
    elif offset is not None and len(raw) > CAP:
        row.update(bucket='discovered_truncated', reason='Existing matcher hits uncapped returned text but misses the first 35,000 characters.')
    else:
        reason = ('Counterfactual markup/entity/hyphen cleanup restores an exact hit; production matcher was not changed.'
                  if cleaned else 'No eight-word run found even in uncapped provider text; passage may be missing, changed or differently normalized.')
        row.update(bucket='fetched_matcher_missed', reason=reason)
    return row


def short_query(fixture):
    """A contiguous 12-word noun-rich proxy; no POS model or expected URL used."""
    target = extract_document('public-benchmark.txt', fixture['text'].encode('utf-8'))
    words = [t.normalized for t in target.tokens]
    width = min(12, len(words))
    windows = [words[start:start + width] for start in range(len(words) - width + 1)]
    best = max(windows, key=lambda window: sum(len(w) >= 5 and w not in COMMON for w in set(window)))
    return ' '.join(best)


def diagnose(fixtures, style):
    def one(fixture):
        target = extract_document('public-benchmark.txt', fixture['text'].encode('utf-8'))
        queries = make_queries(target) if style == 'baseline' else [short_query(fixture)]
        if style == 'short_quoted':
            queries = ['"' + q + '"' for q in queries]
        if len(queries) != 1:
            raise ValueError('This diagnostic expects exactly one query per saved short fixture.')
        started = time.monotonic()
        local.deadline = started + 30
        try:
            response = tavily_search(queries[0], os.environ.get('TAVILY_API_KEY', ''))
            row = analyze_result(fixture, response)
        except Exception as exc:
            row = {'id': fixture['id'], 'category': fixture['category'], 'expected_source': fixture['source_url'],
                   'bucket': 'request_failed', 'reason': exc.status if isinstance(exc, ProviderError) else type(exc).__name__,
                   'discovered': None, 'matcher_hit': None, 'raw_text_returned': None}
        finally:
            del local.deadline
        row.update(style=style, query=queries[0], elapsed_seconds=round(time.monotonic() - started, 2),
                   observed_at=datetime.now(timezone.utc).isoformat())
        return row
    # Two concurrent searches, no retries or response cache; <=20 API searches/style.
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(one, fixtures))


def write_outputs(rows, style):
    ROOT.mkdir(exist_ok=True)
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with (ROOT / f'diagnostic-{style}.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader(); writer.writerows(rows)
    summary = {'style': style, 'cases': len(rows), 'buckets': dict(Counter(r['bucket'] for r in rows)),
               'discovered': sum(r.get('discovered') is True for r in rows),
               'text_returned': sum(r.get('raw_text_returned') is True for r in rows),
               'verified_expected_source': sum(r.get('matcher_hit') is True for r in rows),
               'any_result_verified': sum(r.get('any_result_match') is True for r in rows),
               'markup_cleanup_rescues': sum(r.get('markup_normalized_capped_match') is True and r.get('bucket') == 'fetched_matcher_missed' for r in rows)}
    (ROOT / f'diagnostic-{style}.json').write_text(json.dumps({'summary': summary, 'rows': rows}, indent=2), encoding='utf-8')
    print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--style', choices=('baseline', 'short_unquoted', 'short_quoted', 'all'), default='baseline')
    args = parser.parse_args()
    if not (os.environ.get('TAVILY_API_KEY') or read_oauth_token()):
        raise SystemExit('Tavily authorization unavailable. Reconnect with tvly login; no diagnostic searches were made.')
    fixtures = json.loads((ROOT / 'fixtures.json').read_text(encoding='utf-8'))
    for style in ('baseline', 'short_unquoted', 'short_quoted') if args.style == 'all' else (args.style,):
        write_outputs(diagnose(fixtures, style), style)
