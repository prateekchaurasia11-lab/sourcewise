import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from tavily_connection import read_oauth_token, oauth_search


class ConnectionTests(unittest.TestCase):
    def test_reads_only_a_valid_session_and_rejects_expired(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'config.json'
            self.assertIsNone(read_oauth_token(path))
            path.write_text(json.dumps({'oauth':{'access_token':'test-token','expires_at':time.time()+3600}}))
            self.assertEqual(read_oauth_token(path),'test-token')
            path.write_text(json.dumps({'oauth':{'access_token':'test-token','expires_at':time.time()-1}}))
            self.assertIsNone(read_oauth_token(path))

    @patch('tavily_connection.read_oauth_token',return_value='test-token')
    @patch('tavily_connection._rpc')
    def test_search_uses_oauth_mcp_and_returns_source_text(self,rpc,token):
        rpc.side_effect=[({'result':{'protocolVersion':'2025-03-26'}},'session'),({},None),({'result':{'isError':False,'structuredContent':{'results':[{'url':'https://example.org','raw_content':'Verified page text'}]}}},None)]
        with patch('tavily_connection.http.client.HTTPSConnection'):
            result=oauth_search('public query')
        self.assertEqual(result['results'][0]['raw_content'],'Verified page text')
        arguments=rpc.call_args_list[-1].args[0]['params']['arguments']
        self.assertTrue(arguments['include_raw_content'])
        self.assertEqual(arguments['search_depth'],'basic')
        self.assertNotIn('test-token',json.dumps(result))

    def test_sse_skips_notifications_until_matching_response(self):
        import io
        from unittest.mock import MagicMock
        from tavily_connection import _rpc
        response=MagicMock()
        response.status=200
        response.getheader.side_effect=lambda key: 'text/event-stream' if key=='Content-Type' else None
        response.read1=io.BytesIO(b'data: {"jsonrpc":"2.0","method":"notifications/progress"}\n\ndata: {"jsonrpc":"2.0","id":2,"result":{"ok":true}}\n\n').read1
        with patch('tavily_connection.http.client.HTTPSConnection') as connection:
            connection.return_value.getresponse.return_value=response
            result,_=_rpc({'jsonrpc':'2.0','id':2,'method':'tools/call'},'test-token')
        self.assertEqual(result.get('result'),{'ok':True})
