"""Select original-text windows near query shingles, under explicit hard caps."""

from bisect import bisect_left, bisect_right
import time

from documents import Document, DocumentError, Token, extract_document

MAX_SOURCE_CHARS = 500_000
WINDOW_CHARS = 24_000
MAX_WINDOWS = 3


def capped_text(raw):
    if len(raw) <= MAX_SOURCE_CHARS:
        return raw
    prefix = raw[:MAX_SOURCE_CHARS]
    # Never manufacture a shorter final word by cutting a longer word at the cap.
    if not raw[MAX_SOURCE_CHARS].isspace() and not prefix[-1].isspace():
        last_space = max(prefix.rfind(' '), prefix.rfind('\n'), prefix.rfind('\t'))
        prefix = prefix[:last_space] if last_space >= 0 else ''
    # Drop incomplete markup at the cap rather than treating attributes/URLs as prose.
    if prefix.rfind('<') > prefix.rfind('>'):
        prefix = prefix[:prefix.rfind('<')]
    if prefix.rfind('](') > prefix.rfind(')'):
        prefix = prefix[:prefix.rfind('](')]
    return prefix


def source_document(raw, queries, deadline=None):
    received = len(raw)
    raw = capped_text(raw)
    full = extract_document('source-text.txt', raw.encode(), deadline=deadline)
    words = [token.normalized for token in full.tokens]
    query_seeds = []
    for query in queries:
        query_words = [token.normalized for token in extract_document('query.txt', query.encode()).tokens]
        query_seeds.append({tuple(query_words[i:i + 8]) for i in range(len(query_words) - 7)})
    anchors, found = [], set()
    if len(raw) > WINDOW_CHARS:
        for i in range(len(words) - 7):
            if deadline is not None and i % 1024 == 0 and time.monotonic() >= deadline:
                raise DocumentError('Scan time budget reached while selecting source windows.')
            seed = tuple(words[i:i + 8])
            for number, seeds in enumerate(query_seeds):
                if number not in found and seed in seeds:
                    anchors.append((number, full.tokens[i].start)); found.add(number)
            if len(found) == len(query_seeds):
                break
    points = [point for _, point in sorted(anchors)]
    if not points:
        points = [0, len(raw) // 2, len(raw)] if len(raw) > WINDOW_CHARS else [0]
    ranges = []
    for point in points:
        begin = max(0, min(point - WINDOW_CHARS // 2, len(raw) - WINDOW_CHARS))
        end = min(len(raw), begin + WINDOW_CHARS)
        # Keep the new region of an overlapping window instead of discarding it.
        pieces = [(begin, end)]
        for left, right in ranges:
            remaining = []
            for a, b in pieces:
                if b <= left or a >= right:
                    remaining.append((a, b))
                else:
                    if a < left: remaining.append((a, left))
                    if b > right: remaining.append((right, b))
            pieces = remaining
        for piece in pieces:
            if len(ranges) < MAX_WINDOWS: ranges.append(piece)
        if len(ranges) >= MAX_WINDOWS: break
    starts = [token.start for token in full.tokens]
    ends = [token.end for token in full.tokens]
    pages, tokens, boundaries, retained = [], [], set(), []
    previous_stop = None
    for begin, end in sorted(ranges):
        first, stop = bisect_left(starts, begin), bisect_right(ends, end)
        if stop <= first: continue
        # Tokenize once in full source context. Window cuts cannot change token identity.
        begin, end = full.tokens[first].start, full.tokens[stop - 1].end
        if previous_stop is not None and first > previous_stop:
            boundaries.add(len(tokens))
        page = len(pages)
        pages.append(raw[begin:end])
        tokens.extend(Token(token.normalized, page, token.start - begin, token.end - begin) for token in full.tokens[first:stop])
        retained.append({'start': begin, 'end': end})
        previous_stop = stop
    if not tokens: raise DocumentError('No readable source windows.')
    return Document('web-source.txt', pages, tokens, boundaries), {
        'input_truncated': received > MAX_SOURCE_CHARS,
        'received_characters': received,
        'considered_characters': len(raw),
        'verification_windowed': sum(len(page) for page in pages) < len(raw),
        'verification_windows': retained,
    }
