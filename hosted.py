"""Opt-in hosting controls; the local application remains loopback-only by default."""

from collections import deque
import hmac
import os
import threading
import time
from urllib.parse import urlsplit


class RateLimiter:
    def __init__(self, maximum=6, seconds=3600, clock=time.monotonic):
        self.maximum, self.seconds, self.clock = maximum, seconds, clock
        self.requests = deque()
        self.lock = threading.Lock()

    def allow(self):
        with self.lock:
            now = self.clock()
            while self.requests and self.requests[0] <= now - self.seconds:
                self.requests.popleft()
            if len(self.requests) >= self.maximum:
                return False
            self.requests.append(now)
            return True


def configure(server):
    server.public = os.environ.get('SOURCEWISE_PUBLIC') == '1'
    server.demo = server.public and os.environ.get('SOURCEWISE_DEMO') == '1'
    server.access_token = os.environ.get('SOURCEWISE_ACCESS_TOKEN', '') if server.public else ''
    server.allowed_origins = {value.strip().rstrip('/') for value in os.environ.get('SOURCEWISE_ALLOWED_ORIGINS', '').split(',') if value.strip()} if server.public else set()
    server.allowed_hosts = {value.strip().lower() for value in os.environ.get('SOURCEWISE_ALLOWED_HOSTS', '').split(',') if value.strip()} if server.public else set()
    if server.public:
        if not server.demo and len(server.access_token) < 24:
            raise ValueError('Hosted mode requires SOURCEWISE_ACCESS_TOKEN with at least 24 characters.')
        if not server.allowed_origins or any(urlsplit(value).scheme != 'https' or not urlsplit(value).netloc for value in server.allowed_origins):
            raise ValueError('Hosted mode requires explicit HTTPS SOURCEWISE_ALLOWED_ORIGINS.')
        if os.environ.get('RENDER_EXTERNAL_HOSTNAME'):
            server.allowed_hosts.add(os.environ['RENDER_EXTERNAL_HOSTNAME'].lower())
        if not server.allowed_hosts or '*' in server.allowed_hosts:
            raise ValueError('Hosted mode requires explicit SOURCEWISE_ALLOWED_HOSTS or RENDER_EXTERNAL_HOSTNAME.')
    server.scan_limiter = RateLimiter()


def authenticated(handler):
    if not handler.server.public or handler.server.demo:
        return True
    supplied = handler.headers.get('Authorization', '')
    return hmac.compare_digest(supplied.encode(), ('Bearer ' + handler.server.access_token).encode())
