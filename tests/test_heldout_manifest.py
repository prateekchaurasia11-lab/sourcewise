import unittest
from unittest.mock import patch

from heldout_manifest import pointer_case, resolve


class HeldoutPointerTests(unittest.TestCase):
    def test_pointer_stores_hashes_and_offsets_but_no_source_text(self):
        body = 'This newly authored source passage contains enough distinct words to validate frozen offsets and reliable source drift handling during evaluation.'
        case = pointer_case('test', 'global_report_abstract', 'https://example.org', 'Report', 'cc-by',
                            {'field': 'license', 'value': 'cc-by'}, {'kind': 'openalex_abstract', 'id': 'W1'}, body)
        self.assertNotIn(body, str(case))
        self.assertNotIn('text', case)
        words = body.split()
        data = {'abstract_inverted_index': {word: [i for i, term in enumerate(words) if term == word] for word in set(words)}}
        with patch('heldout_manifest.get_json', return_value=data):
            self.assertEqual(resolve(case), body[case['passage_start']:case['passage_end']])
        with patch('heldout_manifest.get_json', return_value={'abstract_inverted_index': {'changed': [0]}}):
            with self.assertRaisesRegex(ValueError, 'changed since freeze'):
                resolve(case)
