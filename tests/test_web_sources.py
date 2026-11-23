import unittest
from unittest.mock import patch
from documents import extract_document
from web_sources import check_web, make_queries, SearchError, tavily_search

TEXT = 'A scramjet compresses incoming air through shock waves before fuel is injected into a supersonic stream.'


class WebSourceTests(unittest.TestCase):
    def setUp(self):
        from response_cache import CACHE
        CACHE.entries.clear();CACHE.size=0
        patcher=patch("web_sources.academic_search",return_value={"results":[]})
        patcher.start();self.addCleanup(patcher.stop)

    def test_query_budget_and_document_coverage(self):
        doc = extract_document('a.txt', (' '.join('word'+str(i) for i in range(2000))).encode())
        queries = make_queries(doc)
        self.assertLessEqual(len(queries),20)
        self.assertGreater(len(queries),6)
        self.assertTrue(any('word19' in query for query in queries))
        self.assertTrue(all(len(q) <= 300 for q in queries))

    @patch('web_sources.tavily_search')
    def test_fetches_sources_and_compares_actual_page_text(self, search):
        search.return_value = {'results': [{'url':'https://example.org/science','title':'Science','raw_content':TEXT,'content':'irrelevant snippet'}]}
        r = check_web(extract_document('a.txt', TEXT.encode()), 'test-secret')
        self.assertEqual(r['coverage'], 100)
        self.assertEqual(r['sources'][0]['url'], 'https://example.org/science')
        self.assertEqual(r['excluded_tokens'], 0)
        self.assertNotIn('test-secret', str(r))

    @patch('web_sources.tavily_search')
    def test_does_not_score_snippets_or_failed_extraction_as_zero(self, search):
        search.return_value = {'results':[{'url':'https://example.org','title':'Missing','raw_content':None,'content':TEXT}]}
        with self.assertRaisesRegex(SearchError, 'readable'):
            check_web(extract_document('a.txt',TEXT.encode()), 'test-secret')

    def test_missing_key_fails_before_network(self):
        with patch('web_sources.read_oauth_token',return_value=None), patch('web_sources.tavily_search') as search, self.assertRaises(SearchError):
            check_web(extract_document('a.txt',TEXT.encode()), '',academic=False)
        search.assert_not_called()

    @patch('web_sources.tavily_search')
    def test_deduplicates_urls_and_rejects_unsafe_links(self, search):
        source={'url':'https://example.org/page#section','title':'Page','raw_content':TEXT}
        search.return_value={'results':[source,dict(source,url='https://example.org/page#other'),dict(source,url='javascript:alert(1)'),dict(source,url='http://127.0.0.1/private')]}
        r=check_web(extract_document('a.txt',TEXT.encode()),'test-secret')
        self.assertEqual(len(r['sources']),1)

    @patch('web_sources.tavily_search', side_effect=SearchError('Search quota exhausted.'))
    def test_quota_failure_never_returns_a_clean_score(self, search):
        with self.assertRaisesRegex(SearchError,'readable'):
            check_web(extract_document('a.txt',TEXT.encode()),'test-secret')

    @patch('web_sources.tavily_search')
    def test_quotes_are_checked_without_exclusions(self, search):
        search.return_value={'results':[{'url':'https://example.org','title':'Page','raw_content':TEXT}]}
        r=check_web(extract_document('a.txt',('Original research examines experimental propulsion systems using carefully designed methods and independently collected measurements. "'+TEXT+'"').encode()),'test-secret')
        self.assertGreater(r['scoring']['quoted_matched_words'],0)
        self.assertGreater(r['coverage'],0)
        self.assertFalse(r['options']['exclude_quotes'])

    @patch('web_sources.tavily_search')
    def test_later_extraction_of_same_url_is_used(self, search):
        doc=extract_document('a.txt', (' '.join('word'+str(i) for i in range(201))).encode())
        search.side_effect=[{'results':[{'url':'https://example.org/page','raw_content':None}]},
                            {'results':[{'url':'https://example.org/page','raw_content':' '.join('word'+str(i) for i in range(201))}]},
                            {'results':[]}]
        self.assertEqual(check_web(doc,'key')['coverage'],100)

    @patch('web_sources.tavily_search')
    def test_source_budget_includes_late_queries(self, search):
        doc=extract_document('a.txt', (' '.join('word'+str(i) for i in range(501))).encode())
        search.side_effect=[{'results':[{'url':f'https://example.org/q{q}/p{i}','raw_content':TEXT} for i in range(5)]} for q in range(6)]
        report=check_web(doc,'key')
        groups={s['url'].split('/')[3] for s in report['sources']}
        self.assertEqual(groups,{f'q{i}' for i in range(6)})

