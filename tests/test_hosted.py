import http.client
import json
import os
import threading
import unittest
from unittest.mock import patch

from app import make_server
from tests.test_app import multipart


class HostedTests(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ, {
            'SOURCEWISE_PUBLIC': '1', 'SOURCEWISE_ACCESS_TOKEN': 'a-private-test-access-code-with-32-characters',
            'SOURCEWISE_ALLOWED_ORIGINS': 'https://sourcewise.example',
            'SOURCEWISE_ALLOWED_HOSTS': 'api.sourcewise.example', 'TAVILY_API_KEY': 'server-key-must-not-be-used',
        })
        self.environment.start(); self.addCleanup(self.environment.stop)
        self.server = make_server(0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()

    def request(self, method='GET', path='/api/config', auth=False, origin='https://sourcewise.example'):
        body, content_type = multipart([('text', None, b'one two three four five six seven eight')])
        headers = {'Host': 'api.sourcewise.example', 'Origin': origin, 'Content-Type': content_type}
        if auth:
            headers['Authorization'] = 'Bearer a-private-test-access-code-with-32-characters'
        if method == 'OPTIONS':
            headers['Access-Control-Request-Method'] = 'POST'
            headers['Access-Control-Request-Headers'] = 'authorization,content-type'
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
        conn.request(method, path, body if method == 'POST' else None, headers)
        response = conn.getresponse(); data = response.read(); status = response.status
        cors = response.getheader('Access-Control-Allow-Origin'); conn.close()
        return status, data, cors

    def test_public_scan_requires_access_code_and_cors_is_exact(self):
        status, body, cors = self.request('POST', '/api/analyze')
        self.assertEqual(status, 401)
        self.assertEqual(cors, 'https://sourcewise.example')
        self.assertNotIn(b'a-private-test', body)
        self.assertEqual(self.request(origin='https://evil.example')[0], 403)
        self.assertEqual(self.request('OPTIONS', '/api/analyze')[0], 204)
        self.assertEqual(self.request('GET', '/health', origin='https://health-check.example')[0], 200)

    @patch('app.check_web', return_value={'coverage': 0})
    def test_hosted_scan_does_not_use_server_provider_key(self, check):
        self.assertEqual(self.request('POST', '/api/analyze', auth=True)[0], 200)
        self.assertEqual(check.call_args.args[1], '')
        config = json.loads(self.request()[1])
        self.assertTrue(config['auth_required'])
        self.assertFalse(config['key_configured'])

    def test_rate_limit_rejects_excess_requests(self):
        from hosted import RateLimiter
        clock = [0]
        limiter = RateLimiter(2, 60, clock=lambda: clock[0])
        self.assertTrue(limiter.allow()); self.assertTrue(limiter.allow())
        self.assertFalse(limiter.allow())
        clock[0] = 61
        self.assertTrue(limiter.allow())
