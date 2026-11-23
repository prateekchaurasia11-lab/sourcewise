"""Symmetric matching view with coordinates in the unchanged original text."""

from array import array
import html
import re
import time

VERSION = 'symmetric-text-v2'


def _replace(text, starts, ends, pattern, replacement):
    parts, new_starts, new_ends = [], array('I'), array('I')
    cursor = 0
    for match in re.finditer(pattern, text, re.IGNORECASE):
        left, right = match.span()
        parts.append(text[cursor:left])
        new_starts.extend(starts[cursor:left])
        new_ends.extend(ends[cursor:left])
        value, group = replacement(match)
        parts.append(value)
        if group is not None:
            begin, finish = match.span(group)
            new_starts.extend(starts[begin:finish])
            new_ends.extend(ends[begin:finish])
        else:
            new_starts.extend(array('I', [starts[left]]) * len(value))
            new_ends.extend(array('I', [ends[right - 1]]) * len(value))
        cursor = right
    parts.append(text[cursor:])
    new_starts.extend(starts[cursor:])
    new_ends.extend(ends[cursor:])
    return ''.join(parts), new_starts, new_ends


def _drop_script_blocks(text, starts, ends):
    parts, new_starts, new_ends = [], array('I'), array('I')
    opening = re.compile(r'<(script|style)\b[^<>]*>', re.IGNORECASE)
    closers = {name: re.compile(r'</' + name + r'\s*>', re.IGNORECASE) for name in ('script', 'style')}
    cursor = 0
    while match := opening.search(text, cursor):
        closing = closers[match.group(1).lower()].search(text, match.end())
        finish = closing.end() if closing else len(text)
        parts.append(text[cursor:match.start()] + ' ')
        new_starts.extend(starts[cursor:match.start()]); new_starts.append(starts[match.start()])
        new_ends.extend(ends[cursor:match.start()]); new_ends.append(ends[finish - 1])
        cursor = finish
    parts.append(text[cursor:]); new_starts.extend(starts[cursor:]); new_ends.extend(ends[cursor:])
    return ''.join(parts), new_starts, new_ends


def matching_view(text, deadline=None):
    starts = array('I', range(len(text)))
    ends = array('I', range(1, len(text) + 1))
    text, starts, ends = _drop_script_blocks(text, starts, ends)
    transforms = [
        (r'\\([\\`*{}\[\]()#+.!_>~-])', lambda m: (m.group(1), 1)),
        # Explicit Markdown footnotes, or attached numeric/letter references.
        (r'\[(?:\d+|[a-z])\]\(#[^\n()\[\]]*(?:cite|note)[^\n()\[\]]*\)', lambda m: (' ', None)),
        # Plain attached indexing (array[12]) is ambiguous, so retain it.
        (r'(?<=[.,;:)\]])\[(?:\d+(?:\s*[,–-]\s*\d+)*|[a-z])\]', lambda m: (' ', None)),
        (r'!?\[([^\[\]\n]+)\]\((?:[^()\n]|\([^()\n]*\))*\)', lambda m: (m.group(1), 1)),
        (r'</?(?:p|div|br|li|ul|ol|h[1-6]|section|article|table|tr|td|blockquote)\b[^<>]*>', lambda m: (' ', None)),
        (r'</?(?:a|em|strong|b|i|span|sup|sub|code)\b[^<>]*>', lambda m: ('', None)),
        (r'&(?:#[0-9]+|#x[0-9a-f]+|[a-z][a-z0-9]+);', lambda m: (html.unescape(m.group()), None)),
        (r'(?<=\w)[-\u00ad][ \t]*\r?\n[ \t]*(?=\w)', lambda m: ('', None)),
        (r'(?<=\w)\u00ad(?=\w)', lambda m: ('', None)),
    ]
    for pattern, replacement in transforms:
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError('Normalization time budget reached.')
        text, starts, ends = _replace(text, starts, ends, pattern, replacement)
    return text, starts, ends
