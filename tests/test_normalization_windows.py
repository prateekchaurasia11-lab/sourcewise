import unittest

from documents import extract_document
from similarity import Options, compare_documents


def doc(body):
    return extract_document('test.txt', body.encode())


class SymmetricNormalizationTests(unittest.TestCase):
    def test_escaped_wikipedia_citations_are_cleaned_without_stripping_array_indices(self):
        plain = 'India officially the Republic of India is a country in South Asia'
        marked = 'India officially the Republic of India,\\[j]\\[20] is a country in South Asia'
        self.assertEqual(compare_documents(doc(plain), [doc(marked)], Options())['coverage'], 100)
    def test_attached_array_indices_are_not_removed_as_citations(self):
        target = doc('array[0] contains one two three four five six seven eight')
        self.assertIn('0', [t.normalized for t in target.tokens])
        self.assertIn('12', [t.normalized for t in doc('array[12] contains values').tokens])

    def test_unmatched_markup_is_bounded(self):
        from normalization import matching_view
        self.assertEqual(matching_view('[' * 30000)[0], '[' * 30000)
        self.assertEqual(matching_view('<script>' * 2000)[0].strip(), '')
    def test_cleanup_is_symmetric_and_highlights_original_text(self):
        plain = 'India officially demonstrates distinctive combustion measurements across several experimental operating conditions'
        marked = 'India[12](#cite_note-12) officially demonstrates [distinctive](https://example.org/reference) com-\nbustion measurements across <em>several</em> experimental operating conditions'
        for target, source in ((marked, plain), (plain, marked)):
            report = compare_documents(doc(target), [doc(source)], Options())
            self.assertEqual(report['coverage'], 100)
            spans = report['matches'][0]['target_spans']
            self.assertEqual(target[spans[0]['start']:spans[-1]['end']], target)

    def test_literal_numbers_are_not_deleted_as_citations(self):
        left = 'alpha beta gamma array [12] delta epsilon zeta eta'
        right = 'alpha beta gamma array [99] delta epsilon zeta eta'
        self.assertIn('12', [t.normalized for t in doc(left).tokens])
        self.assertEqual(compare_documents(doc(left), [doc(right)], Options())['coverage'], 0)

    def test_entities_and_hindi_keep_original_coordinates(self):
        left = 'विशिष्ट वैज्ञानिक परीक्षण &amp; प्रयोगात्मक परिणाम ऊर्जा प्रवाह और दहन की प्रक्रिया समझाते हैं'
        right = 'विशिष्ट वैज्ञानिक परीक्षण & प्रयोगात्मक परिणाम ऊर्जा प्रवाह और दहन की प्रक्रिया समझाते हैं'
        report = compare_documents(doc(left), [doc(right)], Options())
        self.assertEqual(report['coverage'], 100)
        span = report['matches'][0]['target_spans'][0]
        self.assertEqual(left[span['start']:span['end']], left)


class SourceWindowTests(unittest.TestCase):
    def test_adjacent_fallback_windows_preserve_real_cross_boundary_matches(self):
        from source_windows import source_document
        phrase = 'one two three four five six seven eight'
        prefix = 'one two three four '
        raw = ' ' * (24000 - len(prefix)) + phrase + ' ' + 'unrelated ' * 3000
        source, info = source_document(raw, ['unrelated search query words that do not occur in this source'])
        self.assertEqual(compare_documents(doc(phrase), [source], Options())['coverage'], 100)
    def test_window_cuts_cannot_turn_part_of_a_word_into_a_match(self):
        from source_windows import source_document
        phrase = 'one two three four five six seven eight'
        raw = ' ' * (24000 - len(phrase)) + phrase + 'teen ' + 'extra ' * 10000
        source, info = source_document(raw, ['unrelated search query words that do not occur in this source'])
        self.assertEqual(compare_documents(doc(phrase), [source], Options())['coverage'], 0)

    def test_fallback_windows_cover_the_end_of_a_fifty_thousand_character_page(self):
        from source_windows import source_document
        phrase = 'one two three four five six seven eight'
        raw = ('irrelevant ' * 5000)[:49000] + ' ' + phrase
        source, info = source_document(raw, ['unrelated search query words that do not occur in this source'])
        self.assertTrue(any(w['end'] == len(raw) for w in info['verification_windows']))
        self.assertEqual(compare_documents(doc(phrase), [source], Options())['coverage'], 100)
    def test_web_scan_reports_hard_cap_and_windows_separately(self):
        from unittest.mock import patch
        from web_sources import check_web
        from response_cache import CACHE
        CACHE.entries.clear(); CACHE.size = 0
        phrase = 'distinctive propulsion measurements reveal unusual combustion patterns across experimental operating conditions'
        raw = 'unrelated context ' * 3000 + phrase + ' filler' * 80000
        with patch('web_sources.tavily_search', return_value={'results': [{'url': 'https://example.org/source', 'raw_content': raw}]}):
            report = check_web(doc(phrase), 'test-key', academic=False)
        self.assertEqual(report['coverage'], 100)
        self.assertEqual(report['search']['coverage']['truncated_sources'], 1)
        self.assertEqual(report['search']['coverage']['windowed_sources'], 1)
        self.assertTrue(report['sources'][0]['input_truncated'])
        self.assertEqual(report['sources'][0]['received_characters'], len(raw))
    def test_disjoint_windows_cannot_manufacture_a_match(self):
        from documents import Document, Token
        left = doc('one two three four')
        right = doc('five six seven eight')
        source = Document('windows', left.pages + right.pages,
                          left.tokens + [Token(t.normalized, 1, t.start, t.end) for t in right.tokens], {4})
        report = compare_documents(doc('one two three four five six seven eight'), [source], Options())
        self.assertEqual(report['coverage'], 0)
    def test_query_anchored_window_finds_late_passage_with_original_offsets(self):
        from source_windows import source_document
        phrase = 'distinctive propulsion measurements reveal unusual combustion patterns across experimental operating conditions'
        raw = 'unrelated introductory material ' * 1800 + phrase + ' final remarks'
        source, metadata = source_document(raw, [phrase])
        report = compare_documents(doc(phrase), [source], Options())
        self.assertEqual(report['coverage'], 100)
        self.assertTrue(metadata['verification_windowed'])
        self.assertFalse(metadata['input_truncated'])
        span = report['matches'][0]['source_spans'][0]
        window = metadata['verification_windows'][span['page']]
        self.assertEqual(raw[window['start'] + span['start']:window['start'] + span['end']], phrase)
        self.assertLessEqual(sum(map(len, source.pages)), 72_000)

    def test_input_cap_is_explicit_and_does_not_invent_late_matches(self):
        from source_windows import source_document, MAX_SOURCE_CHARS
        phrase = 'distinctive propulsion measurements reveal unusual combustion patterns across experimental operating conditions'
        raw = ('irrelevant ' * 60000) + ' ' + phrase
        source, metadata = source_document(raw, [phrase])
        self.assertTrue(metadata['input_truncated'])
        self.assertEqual(compare_documents(doc(phrase), [source], Options())['coverage'], 0)
