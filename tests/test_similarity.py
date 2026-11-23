import random
import unittest
from documents import extract_document
from similarity import compare_documents, Options


def doc(text, name='text.txt'):
    return extract_document(name, text.encode())


class SimilarityTests(unittest.TestCase):
    def check(self, target, sources, **options):
        return compare_documents(doc(target), [doc(s, f'source-{i}.txt') for i, s in enumerate(sources)], Options(**options))

    def test_identical_and_disjoint(self):
        text = 'one two three four five six seven eight nine ten'
        self.assertEqual(self.check(text, [text])['coverage'], 100)
        self.assertEqual(self.check(text, ['alpha beta gamma delta epsilon zeta eta theta'])['coverage'], 0)

    def test_union_of_sources_does_not_double_count(self):
        text = 'one two three four five six seven eight nine ten'
        report = self.check(text, [text, text])
        self.assertEqual(report['matched_tokens'], 10)
        self.assertEqual(len(report['sources']), 2)

    def test_short_matches_do_not_count(self):
        self.assertEqual(self.check('one two three four five six seven eight', ['one two three four five six seven changed'])['coverage'], 0)

    def test_quotes_excluded_from_both_counts(self):
        text = 'original words here. “one two three four five six seven eight”'
        r = self.check(text, [text], exclude_quotes=True)
        self.assertEqual(r['eligible_tokens'], 3)
        self.assertEqual(r['coverage'], 0)

    def test_bibliography_exclusion_and_no_eligible_text(self):
        text = 'one two three four five six seven eight\nReferences\nalpha beta gamma delta'
        r = self.check(text, [text], exclude_bibliography=True)
        self.assertEqual((r['matched_tokens'], r['eligible_tokens']), (8, 8))
        r = self.check('References\none two three', ['one two three'], exclude_bibliography=True)
        self.assertIsNone(r['coverage'])

    def test_exclusions_do_not_bridge_passages(self):
        r = self.check('one two three four “hidden” five six seven eight', ['one two three four five six seven eight'], exclude_quotes=True)
        self.assertEqual(r['matched_tokens'], 0)

    def test_line_wrapped_straight_quotation_is_excluded(self):
        text = 'original words here. "one two three four\nfive six seven eight"'
        r = self.check(text, [text], exclude_quotes=True)
        self.assertEqual(r['eligible_tokens'], 3)
        self.assertEqual(r['matched_tokens'], 0)

    def test_unicode_highlight_coordinates(self):
        text = '😀 CAFÉ ＡＢＣ Straße delta echo foxtrot golf hotel'
        r = self.check(text, ['café abc strasse delta echo foxtrot golf hotel'])
        span = r['matches'][0]['target_spans'][0]
        self.assertEqual(text[span['start']:span['end']], 'CAFÉ ＡＢＣ Straße delta echo foxtrot golf hotel')

    def test_canonical_accents_match_without_losing_original_offsets(self):
        text = 'cafe\u0301 alpha beta gamma delta echo foxtrot hotel'
        r = self.check(text, ['café alpha beta gamma delta echo foxtrot hotel'])
        self.assertEqual(r['coverage'], 100)
        span = r['matches'][0]['target_spans'][0]
        self.assertEqual(text[span['start']:span['end']], text)

    def test_against_exhaustive_small_inputs(self):
        rng = random.Random(42)
        for _ in range(60):
            a = [rng.choice('abcde') for _ in range(20)]
            b = [rng.choice('abcde') for _ in range(25)]
            covered = set()
            for i in range(len(a)):
                for j in range(len(b)):
                    n = 0
                    while i+n < len(a) and j+n < len(b) and a[i+n] == b[j+n]:
                        n += 1
                    if n >= 3:
                        covered.update(range(i, i+n))
            r = self.check(' '.join(a), [' '.join(b)], minimum_words=3)
            self.assertEqual(r['matched_tokens'], len(covered))

    def test_invalid_options_and_missing_sources(self):
        for value in [0, 101, True, '8']:
            with self.assertRaises(ValueError):
                Options(minimum_words=value)
        with self.assertRaises(ValueError):
            self.check('one two three', [])
