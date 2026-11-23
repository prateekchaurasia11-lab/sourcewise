import unittest

from diagnose_benchmark import analyze_result, canonical


PHRASE = 'distinctive propulsion measurements reveal unusual combustion patterns across several experimental operating conditions'
FIXTURE = {'id': 'sample', 'category': 'test', 'source_url': 'https://example.org/paper', 'text': PHRASE}


class DiagnosticTests(unittest.TestCase):
    def test_missing_expected_url_is_not_a_fetch_failure(self):
        row = analyze_result(FIXTURE, {'results': [{'url': 'https://example.org/other', 'raw_content': PHRASE}]})
        self.assertEqual(row['bucket'], 'not_discovered')
        self.assertIsNone(row['expected_rank'])
        self.assertTrue(row['any_result_match'])

    def test_cap_loss_is_proven_by_matching_uncapped_returned_text(self):
        raw = ('irrelevant context ' * 2200) + PHRASE
        row = analyze_result(FIXTURE, {'results': [{'url': FIXTURE['source_url'], 'raw_content': raw}]})
        self.assertEqual(row['expected_rank'], 1)
        self.assertEqual(row['bucket'], 'discovered_truncated')
        self.assertTrue(row['uncapped_match'])
        self.assertFalse(row['matcher_hit'])

    def test_empty_text_does_not_claim_the_source_was_http_blocked(self):
        row = analyze_result(FIXTURE, {'results': [{'url': FIXTURE['source_url'], 'raw_content': None}]})
        self.assertEqual(row['bucket'], 'discovered_empty')
        self.assertEqual(row['source_fetch_http_status'], 'not_exposed_by_provider')

    def test_markdown_now_matches_after_symmetric_cleanup(self):
        raw = PHRASE.replace('propulsion', '[propulsion](https://example.org/engine)')
        raw = raw.replace('combustion', '[combustion](https://example.org/burning)')
        row = analyze_result(FIXTURE, {'results': [{'url': FIXTURE['source_url'], 'raw_content': raw}]})
        self.assertEqual(row['bucket'], 'matched')
        self.assertTrue(row['matcher_hit'])
        self.assertTrue(row['markup_normalized_match'])

    def test_arxiv_pdf_alias_is_reported_separately(self):
        fixture = dict(FIXTURE, source_url='https://arxiv.org/abs/1706.03762')
        row = analyze_result(fixture, {'results': [{'url': 'https://arxiv.org/pdf/1706.03762', 'raw_content': PHRASE}]})
        self.assertFalse(row['strict_url_discovered'])
        self.assertTrue(row['discovered'])
        self.assertEqual(row['bucket'], 'matched')

    def test_citation_markers_are_a_separate_counterfactual(self):
        raw = PHRASE.replace('propulsion', 'propulsion[12](#cite_note-12)').replace('combustion', 'combustion[a]')
        row = analyze_result(FIXTURE, {'results': [{'url': FIXTURE['source_url'], 'raw_content': raw}]})
        # Bare attached [a] is ambiguous indexing; only explicit references are removed.
        self.assertFalse(row['matcher_hit'])
        self.assertTrue(row['markup_normalized_match'])

    def test_uncapped_cleanup_match_does_not_imply_a_capped_cleanup_rescue(self):
        raw = 'irrelevant context ' * 2200 + PHRASE
        row = analyze_result(FIXTURE, {'results': [{'url': FIXTURE['source_url'], 'raw_content': raw}]})
        self.assertFalse(row['markup_normalized_capped_match'])
