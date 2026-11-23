import http.client
import json
import threading
import unittest
from unittest.mock import patch
from app import make_server, MAX_REQUEST
from response_cache import CACHE


def multipart(files, options=None):
    boundary = 'test-boundary-12345'
    chunks = []
    for field, name, data in files:
        filename = f'; filename="{name}"' if name else ''
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"{filename}\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()+data+b'\r\n')
    if options is not None:
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="options"\r\n\r\n{json.dumps(options)}\r\n'.encode())
    return b''.join(chunks)+f'--{boundary}--\r\n'.encode(), f'multipart/form-data; boundary={boundary}'


class AppTests(unittest.TestCase):
    def setUp(self):
        CACHE.entries.clear();CACHE.size=0
        provider_patcher=patch('web_sources.academic_search',return_value={'results':[]})
        provider_patcher.start();self.addCleanup(provider_patcher.stop)
        patcher=patch('web_sources.read_oauth_token',return_value=None)
        patcher.start();self.addCleanup(patcher.stop)

    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join()

    def request(self, method='POST', files=None, options=None, headers=None, path='/api/analyze'):
        body, content_type = multipart(files or [], options)
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)
        conn.request(method, path, body, {'Content-Type': content_type, **(headers or {})})
        response = conn.getresponse(); data = response.read(); status = response.status; conn.close()
        return status, json.loads(data) if response.getheader('Content-Type', '').startswith('application/json') else data

    @patch('web_sources.tavily_search')
    def test_single_upload_fetches_web_sources(self, search):
        data = b'one two three four five six seven eight nine ten'
        search.return_value={'results':[{'url':'https://example.org/paper','title':'Paper','raw_content':data.decode()}]}
        status, report = self.request(files=[('target', 'target.txt', data), ('api_key',None,b'test-secret')])
        self.assertEqual(status, 200)
        self.assertEqual((report['coverage'], report['matched_tokens']), (100, 10))
        self.assertEqual(report['sources'][0]['url'],'https://example.org/paper')
        self.assertNotIn('test-secret',json.dumps(report))

    @patch('web_sources.tavily_search')
    def test_pasted_text_without_source_uploads(self, search):
        data=b'one two three four five six seven eight nine ten'
        search.return_value={'results':[{'url':'https://example.org/paper','title':'Paper','raw_content':data.decode()}]}
        status, report=self.request(files=[('text',None,data),('api_key',None,b'test-secret')])
        self.assertEqual((status,report['coverage']),(200,100))

    def test_missing_key_returns_setup_error_not_score(self):
        status, report=self.request(files=[('text',None,b'one two three four five six seven eight')])
        self.assertEqual(status,400)
        self.assertIn('readable',report['error'])
        self.assertNotIn('coverage',report)

    def test_missing_and_corrupt_files(self):
        for files in [[], [('target', 'a.txt', b'hello')], [('target', 'a.pdf', b'broken'), ('sources', 'b.txt', b'hello')]]:
            self.assertEqual(self.request(files=files)[0], 400)

    def test_invalid_options(self):
        data = b'one two three four five six seven eight'
        self.assertEqual(self.request(files=[('target','a.txt',data),('sources','b.txt',data)], options={'minimum_words': 0})[0], 400)

    @patch('web_sources.tavily_search')
    def test_stream_contains_progress_then_result_and_score_only_exclusions(self,search):
        phrase='one two three four five six seven eight'
        search.return_value={'results':[{'url':'https://example.org/stream','raw_content':phrase}]}
        status,body=self.request(files=[('text',None,('Original unique research discussing novel propulsion design uses several independently developed engineering concepts. "'+phrase+'"').encode()),('api_key',None,b'key')],
                                 options={'exclude_quotes':True},headers={'Accept':'application/x-ndjson'})
        events=[json.loads(line) for line in body.splitlines()]
        self.assertEqual(status,200)
        self.assertTrue(any(e['type']=='progress' for e in events))
        self.assertEqual(events[-1]['type'],'result')
        self.assertEqual(events[-1]['data']['coverage'],0)
        self.assertEqual(events[-1]['data']['scoring']['quoted_matched_words'],8)
        self.assertEqual(len(events[-1]['data']['matches']),1)

    def test_rejects_foreign_origin_and_host(self):
        self.assertEqual(self.request(headers={'Origin': 'https://evil.example'})[0], 403)
        self.assertEqual(self.request(headers={'Host': 'evil.example'})[0], 403)

    def test_limits(self):
        self.assertEqual(self.request(headers={'Content-Length': str(MAX_REQUEST+1)})[0], 413)
        files = [('target','a.txt',b'hello')]+[('sources',f'{i}.txt',b'hello') for i in range(21)]
        self.assertEqual(self.request(files=files)[0], 400)
        self.assertEqual(self.request(files=[('target','a.txt',b'x'*(10*1024*1024+1)),('sources','b.txt',b'hello')])[0], 400)

    def test_path_allowlist(self):
        self.assertEqual(self.request(method='GET', path='/../documents.py')[0], 404)
        self.assertEqual(self.request(method='GET', path='/api/analyze')[0], 404)
