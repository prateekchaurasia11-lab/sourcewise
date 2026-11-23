"""Use the user's existing Tavily browser sign-in through its hosted MCP API."""
import http.client
import json
from pathlib import Path
import time
from scan_runtime import timeout, read_body, read_chunk, ProviderError, local

LIMIT = 12 * 1024 * 1024


def read_oauth_token(path=None):
    try:
        settings=json.loads((path or Path.home()/'.tavily'/'config.json').read_text(encoding='utf-8'))
        oauth=settings.get('oauth', {})
        expiry=float(oauth.get('expires_at', 0))
        if expiry > 100_000_000_000:
            expiry /= 1000
        token=oauth.get('access_token')
        if expiry > time.time()+15 and isinstance(token,str) and token and not any(ord(c)<32 for c in token):
            return token
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None


def _rpc(payload, token, session=None):
    connection=http.client.HTTPSConnection('mcp.tavily.com',timeout=timeout())
    headers={'Authorization':'Bearer '+token,'Accept':'application/json, text/event-stream',
             'Content-Type':'application/json','MCP-Protocol-Version':'2025-03-26'}
    if session:
        headers['Mcp-Session-Id']=session
    try:
        connection.request('POST','/mcp',json.dumps(payload),headers)
        response=connection.getresponse()
        if response.status in (401,403):
            raise ProviderError('blocked')
        if response.status==429:
            raise ProviderError('rate_limited')
        if response.status in (202,204):
            return {},response.getheader('Mcp-Session-Id')
        if response.status!=200:
            raise ValueError('Tavily could not complete this request. No score was calculated.')
        if 'text/event-stream' in (response.getheader('Content-Type') or ''):
            data=[];total=0;deadline=time.monotonic()+45;buffer=b''
            while time.monotonic()<deadline:
                chunk=read_chunk(response,connection,65536);total+=len(chunk)
                if total>LIMIT:
                    raise ValueError('Tavily response exceeded the page-text limit.')
                if not chunk:
                    break
                buffer+=chunk
                while b'\n' in buffer:
                    line,buffer=buffer.split(b'\n',1)
                    if line.startswith(b'data:'):
                        data.append(line[5:].strip())
                    if data and not line.strip():
                        event=json.loads(b'\n'.join(data))
                        data=[]
                        if isinstance(event,dict) and event.get('id')==payload.get('id') and 'id' in event:
                            return event,response.getheader('Mcp-Session-Id')
            raise ValueError('Tavily did not return a complete result. Try again later.')
        body=read_body(response,connection,LIMIT)
        if len(body)>LIMIT:
            raise ValueError('Tavily response exceeded the page-text limit.')
        return json.loads(body),response.getheader('Mcp-Session-Id')
    finally:
        connection.close()


def oauth_search(query):
    token=read_oauth_token()
    if not token:
        raise ValueError('Connect Tavily with tvly login, or supply a Tavily API key.')
    session=None
    try:
        initialized,session=_rpc({'jsonrpc':'2.0','id':1,'method':'initialize',
                                 'params':{'protocolVersion':'2025-03-26','capabilities':{},
                                           'clientInfo':{'name':'Sourcewise','version':'1.1'}}},token)
        if not isinstance(initialized,dict) or not initialized.get('result'):
            raise ValueError('Tavily connection initialization failed.')
        _rpc({'jsonrpc':'2.0','method':'notifications/initialized','params':{}},token,session)
        envelope,_=_rpc({'jsonrpc':'2.0','id':2,'method':'tools/call',
                         'params':{'name':'tavily_search','arguments':{'query':query,'search_depth':'basic',
                                   'max_results':5,'include_raw_content':True}}},token,session)
        result=envelope.get('result',{})
        if result.get('isError') or envelope.get('error'):
            raise ValueError('Tavily search failed. Check your connection and account limits; no score was calculated.')
        data=result.get('structuredContent')
        if not isinstance(data,dict):
            for block in result.get('content',[]):
                if block.get('type')=='text':
                    data=json.loads(block['text']);break
        if not isinstance(data,dict) or not isinstance(data.get('results'),list):
            raise ValueError('Tavily returned an unexpected source response.')
        return data
    except (ValueError, TimeoutError):
        raise
    except Exception as exc:
        raise ValueError('Could not reach Tavily. Check the connection and try later.') from exc
    finally:
        if session and getattr(local,'deadline',time.monotonic()+5)>time.monotonic()+1:
            connection=http.client.HTTPSConnection('mcp.tavily.com',timeout=timeout(1))
            try:
                connection.request('DELETE','/mcp',headers={'Authorization':'Bearer '+token,'Mcp-Session-Id':session})
                connection.getresponse().close()
            except Exception:
                pass
            finally:
                connection.close()
