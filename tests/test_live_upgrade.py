import json
import time
import unittest
from unittest.mock import patch
from documents import extract_document
from similarity import compare_documents, Options


def doc(text):
    return extract_document('test.txt', text.encode())


class QueryTests(unittest.TestCase):
    def test_queries_avoid_quotes_and_references_and_reach_end(self):
        from query_selection import make_queries
        body=' '.join(' '.join(f'topic{j}word{i}' for i in range(18))+'.' for j in range(35))
        target=doc('"quoted sentence words should not be sent to any provider during discovery today"\n'+body+'\nReferences\nBibliography content should never become a discovery search query for this submitted document.')
        queries=make_queries(target)
        self.assertLessEqual(len(queries),20)
        self.assertTrue(all(12<=len(q.split())<=25 for q in queries))
        self.assertFalse(any('quoted' in q or 'Bibliography' in q for q in queries))
        self.assertTrue(any('topic34word' in q for q in queries))

    def test_quote_only_document_can_still_be_checked_without_sending_quote(self):
        from query_selection import make_queries
        self.assertEqual(make_queries(doc('"one two three four five six seven eight nine ten"')),[])


class CacheTests(unittest.TestCase):
    def test_cache_size_cap_evicts_old_response_and_settings_are_isolated(self):
        from response_cache import ResponseCache
        cache=ResponseCache(max_entries=1,max_bytes=1024)
        cache.put('provider','one',{},'',{'results':[{'url':'https://example.org/one'}]})
        cache.put('provider','two',{},'',{'results':[{'url':'https://example.org/two'}]})
        self.assertIsNone(cache.get('provider','one',{},''))
        self.assertIsNotNone(cache.get('provider','two',{},''))
        self.assertIsNone(cache.get('provider','two',{'language':'hi'},''))
        cache.put('provider','huge',{},'',{'results':[{'raw_content':'x'*2048}]})
        self.assertIsNone(cache.get('provider','huge',{},''))
    def test_cache_expires_and_does_not_retain_query_echo_or_key(self):
        from response_cache import ResponseCache
        now=[0.0]
        cache=ResponseCache(ttl=5,max_bytes=2048,max_entries=1,clock=lambda:now[0])
        cache.put('Tavily','private excerpt',{'depth':'basic'},'secret',{'query':'private excerpt','api_key':'secret','results':[{'url':'https://example.org','raw_content':'public source text','query':'private excerpt'}]})
        hit=cache.get('Tavily','private excerpt',{'depth':'basic'},'secret')
        self.assertEqual(hit['results'][0]['raw_content'],'public source text')
        self.assertNotIn('private excerpt',repr(cache.entries))
        self.assertNotIn('secret',repr(cache.entries))
        self.assertIsNone(cache.get('Tavily','private excerpt',{},'other-key'))
        now[0]=6
        self.assertIsNone(cache.get('Tavily','private excerpt',{'depth':'basic'},'secret'))


class ScoreTests(unittest.TestCase):
    def test_exclusions_change_score_but_keep_quote_evidence(self):
        from similarity import score_report
        quoted='one two three four five six seven eight'
        target=doc('Original unique words here. "'+quoted+'"\nReferences\nreference entry information')
        report=compare_documents(target,[doc(quoted)],Options())
        score_report(target,report,Options(exclude_quotes=True,exclude_bibliography=True))
        self.assertEqual(report['coverage'],0)
        self.assertEqual(report['matched_tokens'],0)
        self.assertEqual(report['eligible_tokens'],4)
        self.assertEqual(report['scoring']['quoted_matched_words'],8)
        self.assertEqual(report['sources'][0]['matched_tokens'],0)
        self.assertEqual(report['sources'][0]['verified_matched_tokens'],8)
        self.assertEqual(report['matches'][0]['words'],8)


class ProviderTests(unittest.TestCase):
    def test_openalex_reconstructs_abstract_without_claiming_full_text(self):
        from live_providers import normalize
        items=normalize('OpenAlex',{'results':[{'id':'https://openalex.org/W1','title':'Paper',
            'doi':'https://doi.org/10.1/test','abstract_inverted_index':{'eight':[7],'one':[0],'two':[1],'three':[2],'four':[3],'five':[4],'six':[5],'seven':[6]}}]})
        self.assertEqual(items[0]['raw_content'],'one two three four five six seven eight')
        self.assertEqual(items[0]['text_kind'],'abstract')

    def test_metadata_is_never_promoted_to_page_text(self):
        from live_providers import normalize
        item=normalize('Crossref',{'message':{'items':[{'DOI':'10.1/test','title':['Paper title only']}]}})[0]
        self.assertIsNone(item['raw_content'])
        self.assertEqual(item['text_kind'],'metadata')


class ScanTests(unittest.TestCase):
    def setUp(self):
        from response_cache import CACHE
        CACHE.entries.clear();CACHE.size=0

    def test_academic_evidence_is_not_crowded_out_by_twenty_tavily_queries(self):
        from web_sources import check_web
        target=doc(' '.join(' '.join(f'topic{j}word{i}' for i in range(20))+'.' for j in range(100)))
        calls=[0]
        def web(*args):
            calls[0]+=1
            return {'results':[{'url':f'https://example.org/{calls[0]}','raw_content':'unrelated words here without matching evidence at all'}]}
        with patch('web_sources.tavily_search',side_effect=web),patch('web_sources.academic_search',return_value={'results':[{'url':'https://example.org/academic','raw_content':target.pages[0],'text_kind':'abstract'}]}):
            report=check_web(target,'key')
        self.assertGreater(report['matched_tokens'],0)
        self.assertTrue(any(s['url']=='https://example.org/academic' for s in report['sources']))

    def test_verification_error_preserves_coverage(self):
        from web_sources import check_web,SearchError
        phrase='one two three four five six seven eight'
        with patch('web_sources.tavily_search',return_value={'results':[{'url':'https://example.org','raw_content':phrase}]}),patch('web_sources.compare_documents',side_effect=ValueError('Scan time budget reached during verification.')):
            with self.assertRaises(SearchError) as raised:check_web(doc(phrase),'key',academic=False)
        self.assertEqual(raised.exception.search['verification_status'],'timed_out')
        self.assertEqual(raised.exception.search['coverage']['checked_sources'],1)
    def test_partial_failure_keeps_verified_score_and_failure_coverage(self):
        from web_sources import check_web
        phrase='one two three four five six seven eight nine ten'
        with patch('web_sources.tavily_search',return_value={'results':[{'url':'https://example.org','raw_content':phrase}]}), patch('web_sources.academic_search',side_effect=TimeoutError()):
            report=check_web(doc(phrase),'key',academic=True)
        self.assertEqual(report['coverage'],100)
        self.assertGreater(report['search']['coverage']['timed_out_requests'],0)
        self.assertTrue(report['search']['partial'])

    def test_all_failed_sources_do_not_return_zero(self):
        from web_sources import check_web, SearchError
        with patch('web_sources.tavily_search',side_effect=TimeoutError()):
            with self.assertRaises(SearchError):
                check_web(doc('one two three four five six seven eight'),'key',academic=False,budget=.1)


class DeadlineTests(unittest.TestCase):
    def test_retry_after_date_beyond_budget_is_not_retried_early(self):
        from scan_runtime import request,ProviderError
        from unittest.mock import Mock
        response=Mock(status=429)
        response.getheader.return_value='Wed, 23 Nov 2095 12:00:00 GMT'
        with patch('scan_runtime.pace'),patch('scan_runtime.timeout',return_value=5),patch('scan_runtime.http.client.HTTPSConnection') as conn:
            conn.return_value.getresponse.return_value=response
            with self.assertRaises(ProviderError) as raised:request('test','example.org','/')
        self.assertEqual(raised.exception.status,'rate_limited')
    def test_closed_connection_body_still_checks_deadline(self):
        from scan_runtime import local,read_body
        from unittest.mock import Mock
        response=Mock();response.read1.side_effect=[b'hello',b'']
        connection=Mock(sock=None)
        local.deadline=time.monotonic()-1
        try:
            with self.assertRaises(TimeoutError):read_body(response,connection)
        finally:
            del local.deadline
