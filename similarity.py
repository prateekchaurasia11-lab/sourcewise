"""Source-backed normalized token matching; no authorship inference."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import re
import time

from documents import Document


@dataclass
class Options:
    minimum_words: int = 8
    exclude_quotes: bool = False
    exclude_bibliography: bool = False

    def __post_init__(self):
        if type(self.minimum_words) is not int or not 3 <= self.minimum_words <= 100:
            raise ValueError('Minimum match must be an integer from 3 to 100 words.')
        if type(self.exclude_quotes) is not bool or type(self.exclude_bibliography) is not bool:
            raise ValueError('Exclusions must be true or false.')


def eligible(doc: Document, options: Options) -> list[bool]:
    excluded = []
    bibliography = False
    for text in doc.pages:
        ranges = []
        if options.exclude_bibliography:
            heading = re.search(r'(?im)^\s*(?:references|bibliography|works cited|संदर्भ|सन्दर्भ|ग्रंथसूची)\s*$', text)
            if bibliography:
                ranges.append((0, len(text)))
            elif heading:
                ranges.append((heading.start(), len(text)))
                bibliography = True
        if options.exclude_quotes:
            ranges.extend((m.start(), m.end()) for m in re.finditer(r'"[^"]*"|“[^”]*”|(?m:^\s*>[^\n]*)', text))
        excluded.append(ranges)
    return [not any(t.start < end and t.end > start for start, end in excluded[t.page]) for t in doc.tokens]


def page_spans(doc: Document, start: int, end: int) -> list[dict]:
    spans = []
    for token in doc.tokens[start:end]:
        if spans and spans[-1]['page'] == token.page:
            spans[-1]['end'] = token.end
        else:
            spans.append({'page': token.page, 'start': token.start, 'end': token.end})
    return spans


def compare_documents(target: Document, sources: list[Document], options: Options, deadline=None) -> dict:
    if not sources or len(sources) > 20:
        raise ValueError('Supply between 1 and 20 source documents.')
    if sum(len(s.tokens) for s in sources) + len(target.tokens) > 250_000:
        raise ValueError('This check exceeds 250,000 total words. Use a smaller source collection.')
    a = [t.normalized for t in target.tokens]
    valid_a = eligible(target, options)
    k = min(5, options.minimum_words)
    matches, summaries, all_covered = [], [], set()
    work = 0
    for source_id, source in enumerate(sources):
        b = [t.normalized for t in source.tokens]
        valid_b = eligible(source, options)
        index = defaultdict(list)
        # Window size one retains every seed: exact coverage before index compression.
        for j in range(len(b) - k + 1):
            if all(valid_b[j:j+k]) and not any(j < boundary < j+k for boundary in source.breaks):
                index[tuple(b[j:j+k])].append(j)
        diagonal_end, source_covered = {}, set()
        for i in range(len(a) - k + 1):
            if deadline is not None and i % 128 == 0 and time.monotonic() >= deadline:
                raise ValueError('Scan time budget reached during verification. No complete score was calculated.')
            if not all(valid_a[i:i+k]):
                continue
            for j in index.get(tuple(a[i:i+k]), ()):
                work += 1
                if work > 2_000_000:
                    raise ValueError('Too many repetitive matches. Use fewer or smaller source files.')
                diagonal = j - i
                if diagonal_end.get(diagonal, 0) >= i+k:
                    continue
                n = k
                while i+n < len(a) and j+n < len(b) and j+n not in source.breaks and valid_a[i+n] and valid_b[j+n] and a[i+n] == b[j+n]:
                    n += 1
                    work += 1
                    if work > 2_000_000:
                        raise ValueError('Too many repetitive matches. Use fewer or smaller source files.')
                diagonal_end[diagonal] = i+n
                if n < options.minimum_words:
                    continue
                source_covered.update(range(i, i+n))
                # Retain maximal same-diagonal runs, including overlapping source evidence.
                if len(matches) >= 5000:
                    raise ValueError('More than 5,000 passage matches. Use fewer source files or a longer minimum match.')
                matches.append({'id': len(matches), 'source_id': source_id, 'words': n,
                                'target_start': i, 'target_end': i+n,
                                'target_spans': page_spans(target, i, i+n),
                                'source_spans': page_spans(source, j, j+n)})
        all_covered.update(source_covered)
        summaries.append({'id': source_id, 'name': source.name, 'pages': source.pages,
                          'matched_tokens': len(source_covered), 'word_count': len(b)})
    count = sum(valid_a)
    return {'version': '1.0', 'method': 'Verified normalized contiguous word matching',
            'created_at': datetime.now(timezone.utc).isoformat(),
            'coverage': round(100 * len(all_covered) / count, 2) if count else None,
            'eligible_tokens': count, 'matched_tokens': len(all_covered),
            'total_tokens': len(a), 'excluded_tokens': len(a)-count,
            'target': {'name': target.name, 'pages': target.pages},
            'sources': summaries, 'matches': matches, 'options': asdict(options),
            'scope': 'Compared only against the source files uploaded for this check.',
            'limitations': ['Matching text is evidence for review, not a plagiarism verdict.',
                            'This version does not detect semantic paraphrases or AI authorship.',
                            'Exclusions use English bibliography headings and paired double quotes or blockquote lines.']}


def score_report(target, report, options):
    """Keep all evidence; apply exclusions only to target-word score accounting."""
    valid=eligible(target,options)
    quotes=eligible(target,Options(exclude_quotes=True))
    bibliography=eligible(target,Options(exclude_bibliography=True))
    covered=set()
    for source in report['sources']:
        raw=set()
        for match in report['matches']:
            if match['source_id']==source['id']:
                raw.update(range(match['target_start'],match['target_end']))
                match['scored_words']=sum(valid[match['target_start']:match['target_end']])
                match['match_type']='exact'
        source['verified_matched_tokens']=len(raw)
        source['matched_tokens']=sum(valid[i] for i in raw)
        covered.update(raw)
    eligible_count=sum(valid)
    scored=sum(valid[i] for i in covered)
    report['scoring']={'raw_coverage':round(100*len(covered)/len(target.tokens),2),
                       'raw_matched_words':len(covered),
                       'quoted_matched_words':sum(not quotes[i] for i in covered),
                       'bibliography_matched_words':sum(not bibliography[i] for i in covered),
                       'excluded_matched_words':len(covered)-scored}
    report.update(coverage=round(100*scored/eligible_count,2) if eligible_count else None,
                  matched_tokens=scored,eligible_tokens=eligible_count,
                  excluded_tokens=len(target.tokens)-eligible_count,options=asdict(options))
    return report
