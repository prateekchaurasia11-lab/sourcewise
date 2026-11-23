"""Shared deadlines and polite API pacing; no query text in diagnostics."""
import http.client
import json
import os
import threading
import time
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

local=threading.local()
_lock=threading.Lock()
_next={}
LIMIT=4*1024*1024


class ProviderError(ValueError):
    def __init__(self,status):
        self.status=status
        super().__init__(status.replace('_',' '))


def timeout(maximum=10):
    remaining=getattr(local,'deadline',time.monotonic()+maximum)-time.monotonic()
    if remaining<=0:
        raise TimeoutError('Scan deadline reached.')
    return min(maximum,remaining)


def read_chunk(response,connection,size):
    remaining=timeout()
    # HTTPConnection detaches its socket when a response declares Connection: close.
    sock=connection.sock or getattr(getattr(response.fp,'raw',None),'_sock',None)
    if sock:sock.settimeout(remaining)
    return response.read1(size)


def read_body(response,connection,limit=LIMIT):
    body=bytearray()
    while True:
        chunk=read_chunk(response,connection,min(65536,limit+1-len(body)))
        if not chunk:
            return bytes(body)
        body.extend(chunk)
        if len(body)>limit:
            raise ProviderError('response_too_large')


def pace(provider,interval):
    with _lock:
        now=time.monotonic()
        when=max(now,_next.get(provider,now))
        if when+0.05>=getattr(local,'deadline',now+60):
            raise TimeoutError('Provider pacing exceeds scan budget.')
        _next[provider]=when+interval
    delay=when-time.monotonic()
    if delay>0:
        time.sleep(delay)
    timeout()


def request(provider,host,path,headers=None,interval=1):
    """Fixed API hosts supplied by adapters; no redirects or arbitrary page crawling."""
    for attempt in range(2):
        pace(provider,interval)
        connection=http.client.HTTPSConnection(host,timeout=timeout())
        try:
            agent=os.environ.get('SOURCEWISE_USER_AGENT','Sourcewise/1.2 (local similarity research; bounded API requests)')
            connection.request('GET',path,headers={'User-Agent':agent,'Accept':'application/json, application/atom+xml',**(headers or {})})
            response=connection.getresponse()
            if response.status in (401,403):raise ProviderError('blocked')
            if response.status==429:
                # Respect Retry-After, including declining a retry that exceeds budget.
                retry=response.getheader('Retry-After','')
                try: wait=max(interval,float(retry))
                except ValueError:
                    try:wait=max(interval,(parsedate_to_datetime(retry)-datetime.now(timezone.utc)).total_seconds())
                    except (ValueError,TypeError,OverflowError):raise ProviderError('rate_limited')
                if attempt==0 and wait+1<timeout(60):
                    time.sleep(wait);continue
                raise ProviderError('rate_limited')
            if response.status>=500 and attempt==0:
                continue
            if response.status!=200:raise ProviderError('unavailable')
            return read_body(response,connection)
        finally:
            connection.close()
    raise ProviderError('unavailable')
