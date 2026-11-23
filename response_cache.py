"""Small process-local cache of provider candidates, never submitted documents."""
from collections import OrderedDict
import hashlib
import json
import threading
import time
from source_windows import MAX_SOURCE_CHARS, capped_text

FIELDS={'url','title','raw_content','content','text_kind','provider','license','doi','input_truncated','received_characters'}


def bounded_response(response):
    results = []
    for item in response.get('results', [])[:5]:
        if not isinstance(item, dict):
            continue
        clean = {k: v for k, v in item.items() if k in FIELDS and isinstance(v, (str, type(None), bool, int))}
        raw = clean.get('raw_content')
        if isinstance(raw, str):
            clean['received_characters'] = max(len(raw), clean.get('received_characters', 0) if type(clean.get('received_characters')) is int else 0)
            clean['input_truncated'] = len(raw) > MAX_SOURCE_CHARS or clean.get('input_truncated') is True
            clean['raw_content'] = capped_text(raw)
        for field, cap in (('content', 2000), ('title', 250), ('url', 2048), ('license', 1000)):
            if isinstance(clean.get(field), str):
                clean[field] = clean[field][:cap]
        results.append(clean)
    return {'results': results}


class ResponseCache:
    def __init__(self,ttl=300,max_bytes=16*1024*1024,max_entries=128,clock=time.monotonic):
        self.ttl,self.max_bytes,self.max_entries,self.clock=ttl,max_bytes,max_entries,clock
        self.entries=OrderedDict()
        self.lock=threading.Lock()
        self.size=0

    def _key(self,provider,query,settings,scope):
        return hashlib.sha256(json.dumps([provider,query,settings,scope],sort_keys=True).encode()).hexdigest()

    def _prune(self):
        for key,(expires,body) in list(self.entries.items()):
            if expires<=self.clock():
                self.size-=len(body);del self.entries[key]

    def get(self,provider,query,settings,scope=''):
        key=self._key(provider,query,settings,scope)
        with self.lock:
            self._prune()
            entry=self.entries.get(key)
            if entry is None:
                return None
            self.entries.move_to_end(key)
            return json.loads(entry[1])

    def put(self,provider,query,settings,scope,response):
        # Providers sometimes echo query text and request headers. Never retain those.
        clean = bounded_response(response)
        body=json.dumps(clean,ensure_ascii=False).encode()
        if len(body)>self.max_bytes:
            return
        key=self._key(provider,query,settings,scope)
        with self.lock:
            self._prune()
            old=self.entries.pop(key,None)
            if old:self.size-=len(old[1])
            self.entries[key]=(self.clock()+self.ttl,body);self.size+=len(body)
            while self.size>self.max_bytes or len(self.entries)>self.max_entries:
                _,(_,removed)=self.entries.popitem(last=False);self.size-=len(removed)


CACHE=ResponseCache()
