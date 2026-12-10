"""Document checker: loopback by default, opt-in private or public demo hosting. Run: python app.py."""
import argparse
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

from documents import extract_document
from similarity import Options
from web_sources import check_web, read_oauth_token
from hosted import configure, authenticated

MAX_REQUEST = 50 * 1024 * 1024
STATIC = Path(__file__).parent / 'static'
ASSETS = {'/': ('index.html', 'text/html; charset=utf-8'),
          '/style.css': ('style.css', 'text/css; charset=utf-8'),
          '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
          '/report.js': ('report.js', 'text/javascript; charset=utf-8'),
          '/stream.js': ('stream.js','text/javascript; charset=utf-8'),
          '/privacy': ('privacy.html','text/html; charset=utf-8'),
          '/api-client.js': ('api-client.js','text/javascript; charset=utf-8')}


class Handler(BaseHTTPRequestHandler):
    server_version = 'Sourcewise/1.0'

    def setup(self):
        super().setup()
        self.connection.settimeout(30)

    def log_message(self, *_):
        pass

    def send_data(self, status, data, kind='application/json; charset=utf-8'):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.cors_headers()
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        if self.server.public:
            if len(self.headers.get_all('Host', [])) != 1 or self.headers.get('Host', '').lower() not in self.server.allowed_hosts:
                return False
            origin = self.headers.get('Origin')
            return not origin or origin in self.server.allowed_origins or origin == 'https://' + self.headers.get('Host', '')
        hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        if len(self.headers.get_all('Host', [])) != 1 or self.headers.get('Host') not in hosts:
            return False
        origin = self.headers.get('Origin')
        return (not origin or origin == f'http://{self.headers.get("Host")}') and self.headers.get('Sec-Fetch-Site') != 'cross-site'

    def cors_headers(self):
        origin = self.headers.get('Origin')
        if self.server.public and origin in self.server.allowed_origins:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')

    def do_OPTIONS(self):
        if not self.allowed() or self.path not in ('/api/config', '/api/analyze'):
            return self.send_data(403, {'error': 'Origin not allowed.'})
        self.send_response(204)
        self.cors_headers()
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type, Accept')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        if self.path == '/health' and self.server.public:
            return self.send_data(200, {'status': 'ok'})
        if not self.allowed():
            return self.send_data(403, {'error': 'Open this app using its local address.'})
        if self.path == '/health':
            return self.send_data(200, {'status': 'ok'})
        if self.path == '/api/config':
            auth_mode=None if self.server.public else 'api_key' if os.environ.get('TAVILY_API_KEY') else 'oauth' if read_oauth_token() else None
            return self.send_data(200, {'provider': 'Tavily', 'key_configured': bool(auth_mode), 'auth_mode':auth_mode, 'max_queries': 20, 'academic':True, 'budget_seconds':60, 'auth_required':self.server.public and not self.server.demo, 'demo':self.server.demo})
        asset = ASSETS.get(urlsplit(self.path).path)
        if not asset:
            return self.send_data(404, {'error': 'Not found.'})
        self.send_data(200, (STATIC / asset[0]).read_bytes(), asset[1])

    def do_POST(self):
        if not self.allowed():
            return self.send_data(403, {'error': 'Requests must come from this local application.'})
        if self.path != '/api/analyze':
            return self.send_data(404, {'error': 'Not found.'})
        if not authenticated(self):
            return self.send_data(401, {'error': 'Enter the private access code to scan.'})
        if self.server.public and not self.server.scan_limiter.allow():
            return self.send_data(429, {'error': 'This hosted backend allows six scan attempts per hour, shared by all visitors. Try later.'})
        length = self.headers.get('Content-Length', '')
        if len(self.headers.get_all('Content-Length', [])) != 1 or not length.isdigit() or self.headers.get('Transfer-Encoding'):
            return self.send_data(400, {'error': 'A single valid Content-Length is required.'})
        if int(length) > MAX_REQUEST:
            return self.send_data(413, {'error': 'Total upload must be at most 50 MiB.'})
        if not self.server.analysis_lock.acquire(blocking=False):
            return self.send_data(409, {'error': 'Another check is running. Please try again shortly.'})
        streaming=False
        processing_deadline=time.monotonic()+60
        def event(kind,data):
            self.wfile.write((json.dumps({'type':kind,'data':data},ensure_ascii=False)+'\n').encode('utf-8'));self.wfile.flush()
        try:
            ctype = self.headers.get('Content-Type', '')
            if len(ctype) > 300 or not ctype.lower().startswith('multipart/form-data;'):
                raise ValueError('Upload files using the document form.')
            body = self.rfile.read(int(length))
            if len(body) != int(length):
                raise ValueError('Upload was interrupted. Try again.')
            message = BytesParser(policy=policy.default).parsebytes(b'Content-Type: '+ctype.encode('ascii')+b'\r\nMIME-Version: 1.0\r\n\r\n'+body)
            if message.defects or not message.is_multipart():
                raise ValueError('Invalid multipart upload.')
            parts = list(message.iter_parts())
            if len(parts) > 4:
                raise ValueError('Upload one document or paste text, plus a search API key.')
            target = None
            pasted = None
            key = None
            settings = None
            for part in parts:
                if part.is_multipart() or part.get('Content-Transfer-Encoding'):
                    raise ValueError('Nested or encoded upload parts are unsupported.')
                field = part.get_param('name', header='content-disposition')
                payload = part.get_payload(decode=True) or b''
                if field == 'options':
                    if settings is not None or len(payload)>1000 or part.get_filename():
                        raise ValueError('Invalid score settings.')
                    settings=json.loads(payload)
                    if not isinstance(settings,dict) or set(settings)-{'exclude_quotes','exclude_bibliography'}:
                        raise ValueError('Unsupported score settings.')
                    continue
                if field == 'api_key':
                    if key is not None or len(payload) > 250:
                        raise ValueError('Invalid search API key field.')
                    key = payload.decode('utf-8').strip()
                    continue
                if field == 'text':
                    if pasted is not None or len(payload) > 2_400_000:
                        raise ValueError('Pasted text is duplicated or too large.')
                    pasted = payload.decode('utf-8')
                    continue
                if field != 'target' or not part.get_filename():
                    raise ValueError('Unexpected upload field.')
                if target is not None:
                    raise ValueError('Choose exactly one document to check.')
                target = extract_document(part.get_filename(), payload,deadline=processing_deadline)
            if target is not None and pasted and pasted.strip():
                raise ValueError('Use either a file or pasted text, not both.')
            if target is None:
                if not pasted or not pasted.strip():
                    raise ValueError('Choose a document or paste the text you want to check.')
                target = extract_document('Pasted text.txt', pasted.encode('utf-8'),deadline=processing_deadline)
            options=Options(**(settings or {}))
            if 'application/x-ndjson' in self.headers.get('Accept',''):
                self.send_response(200)
                self.send_header('Content-Type','application/x-ndjson; charset=utf-8')
                self.send_header('Cache-Control','no-store')
                self.send_header('X-Accel-Buffering','no')
                self.send_header('Connection','close')
                self.cors_headers()
                self.end_headers();self.close_connection=True;streaming=True
                event('progress',{'stage':'starting','message':'Preparing source discovery.'})
            report = check_web(target,(key or '') if self.server.public else key or os.environ.get('TAVILY_API_KEY',''),options=options,
                               progress=(lambda data:event('progress',data)) if streaming else None,
                               budget=max(.01,processing_deadline-time.monotonic()))
            if streaming:event('result',report)
            else:self.send_data(200,report)
        except (ValueError, TypeError, UnicodeError) as exc:
            error={'error':str(exc)}
            if hasattr(exc,'search'):error['search']=exc.search
            if streaming:event('error',error)
            else:self.send_data(400,error)
        except TimeoutError:
            if streaming:event('error',{'error':'Scan timed out. No complete score was calculated.'})
            else:self.send_data(408,{'error':'Upload timed out. Try again.'})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            if streaming:event('error',{'error':'The check could not finish. No score was calculated.'})
            else:self.send_data(500,{'error':'The check could not finish. Try a smaller file.'})
        finally:
            self.server.analysis_lock.release()


def make_server(port=8765, host='127.0.0.1'):
    server = ThreadingHTTPServer((host, port), Handler)
    try:
        configure(server)
    except Exception:
        server.server_close()
        raise
    server.analysis_lock = threading.Lock()
    return server


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=int(os.environ.get('PORT', '8765')))
    parser.add_argument('--host', default='0.0.0.0' if os.environ.get('SOURCEWISE_PUBLIC') == '1' else '127.0.0.1')
    args = parser.parse_args()
    with make_server(args.port, args.host) as server:
        print(f'Sourcewise is running at http://127.0.0.1:{server.server_port}', flush=True)
        print('Keep this window open. Press Ctrl+C to stop.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
