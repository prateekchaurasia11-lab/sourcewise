"""Discover web sources with Tavily; compare extracted page text, never summaries."""
import http.client
import ipaddress
import json
from itertools import zip_longest
from urllib.parse import urlsplit, urlunsplit

from documents import DocumentError, extract_document
from similarity import Options, compare_documents, score_report
from tavily_connection import read_oauth_token, oauth_search


class SearchError(ValueError):
    pass


from query_selection import make_queries
from live_providers import academic_search, NAMES
from response_cache import CACHE, bounded_response
from source_windows import source_document, MAX_SOURCE_CHARS
from normalization import VERSION as NORMALIZATION_VERSION
from scan_runtime import timeout, read_body, local, ProviderError
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import os
import time

def tavily_search(query, key):
    if not key:
        try:
            return oauth_search(query)
        except (ProviderError, TimeoutError):
            raise
        except ValueError as exc:
            raise SearchError(str(exc)) from exc
    payload = json.dumps({'query': query, 'search_depth': 'basic', 'auto_parameters': False,
                          'max_results': 5, 'include_raw_content': 'text',
                          'include_answer': False, 'include_usage': True}).encode()
    connection = http.client.HTTPSConnection('api.tavily.com', timeout=timeout())
    try:
        # Fixed HTTPS destination and no redirects keep the key off result URLs.
        connection.request('POST', '/search', payload,
                           {'Authorization': 'Bearer '+key, 'Content-Type': 'application/json',
                            'Accept': 'application/json', 'User-Agent': 'Sourcewise/1.1'})
        response = connection.getresponse()
        if response.status in (401, 403):
            raise ProviderError('blocked')
        if response.status in (429, 432, 433):
            raise ProviderError('rate_limited')
        if response.status != 200:
            raise SearchError('Tavily search is unavailable. Try again later; no score was calculated.')
        body = read_body(response, connection, 12*1024*1024)
        if len(body) > 12*1024*1024:
            raise SearchError('Search response was too large. No score was calculated.')
        result = json.loads(body)
        if not isinstance(result, dict) or not isinstance(result.get('results'), list):
            raise SearchError('Search returned an unexpected response. No score was calculated.')
        return result
    except (SearchError, ProviderError, TimeoutError):
        raise
    except Exception as exc:
        raise SearchError('Could not reach Tavily. Check your internet connection and try again.') from exc
    finally:
        connection.close()


def safe_source_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        if parsed.scheme not in ('http', 'https') or not host or parsed.username or parsed.password:
            return None
        if parsed.port not in (None, 80, 443) or host.lower() in ('localhost',) or host.lower().endswith(('.local', '.localhost')):
            return None
        try:
            if not ipaddress.ip_address(host).is_global:
                return None
        except ValueError:
            if '.' not in host:
                return None
        return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ''))
    except ValueError:
        return None


def check_web(document, key, options=None, progress=None, budget=60, academic=True):
    if len(key)>250 or any(ord(c)<32 for c in key):
        raise SearchError('Invalid Tavily API key.')
    oauth=read_oauth_token() if not key else None
    if not key and not oauth and not academic:
        raise SearchError('Connect Tavily using tvly login, or supply a Tavily API key.')
    options=options or Options()
    queries=make_queries(document)
    if not queries:
        raise SearchError('No suitable unquoted passages outside the bibliography were available for discovery. Add some body text; no score was calculated.')
    started=time.monotonic();deadline=started+budget
    emit=progress or (lambda event: None)
    tasks=[];provider_status={}
    if key or oauth:
        tasks.extend(('Tavily',q) for q in queries)
    else:
        provider_status['Tavily']='not_connected'
    if academic:
        samples=list(dict.fromkeys(queries[i] for i in sorted({0,len(queries)//2,len(queries)-1})))
        for provider in NAMES:
            if provider=='CORE' and not os.environ.get('CORE_API_KEY'):
                provider_status[provider]='key_required';continue
            tasks.extend((provider,q) for q in samples)
    responses=[];requests=[]
    emit({'stage':'discovery','completed':0,'total':len(tasks),'message':'Searching distinctive passages with a bounded time budget.'})
    def run(provider,query):
        local.deadline=deadline-5  # Reserve time for text alignment and score accounting.
        settings={'version':3,'depth':'basic','max_results':5,'raw':True,'source_char_cap':MAX_SOURCE_CHARS}
        scope=(key or oauth or '') if provider=='Tavily' else os.environ.get({'CORE':'CORE_API_KEY','OpenAlex':'OPENALEX_API_KEY','Semantic Scholar':'SEMANTIC_SCHOLAR_API_KEY'}.get(provider,''),'')
        cached=CACHE.get(provider,query,settings,scope)
        if cached is not None:
            return cached,True
        timeout()
        result=tavily_search(query,key) if provider=='Tavily' else academic_search(provider,query)
        timeout()
        result = bounded_response(result)
        CACHE.put(provider,query,settings,scope,result)
        # Only allowlisted response fields enter downstream evidence too.
        return CACHE.get(provider,query,settings,scope) or result,False
    pool=ThreadPoolExecutor(max_workers=6,thread_name_prefix='source-search')
    pending={pool.submit(run,p,q):(p,i) for i,(p,q) in enumerate(tasks)}
    try:
        while pending and time.monotonic()<deadline-5:
            done,_=wait(pending,timeout=min(.5,max(.001,deadline-5-time.monotonic())),return_when=FIRST_COMPLETED)
            for future in done:
                provider,number=pending.pop(future)
                try:
                    result,cached=future.result()
                    responses.append((number,provider,result))
                    requests.append({'provider':provider,'status':'ok','cached':cached})
                except TimeoutError:
                    requests.append({'provider':provider,'status':'timed_out','cached':False})
                except ProviderError as exc:
                    requests.append({'provider':provider,'status':exc.status,'cached':False})
                except Exception:
                    requests.append({'provider':provider,'status':'failed','cached':False})
                emit({'stage':'discovery','completed':len(requests),'total':len(tasks),'message':f'{provider}: {requests[-1]["status"].replace("_"," ")}.'})
        for future,(provider,number) in pending.items():
            future.cancel()
            requests.append({'provider':provider,'status':'timed_out','cached':False})
    finally:
        pool.shutdown(wait=False,cancel_futures=True)
    # Prioritize one candidate per query/provider before their lower-ranked candidates.
    by_provider={}
    for _,provider,response in sorted(responses):
        group=[]
        for item in response.get('results',[]):
            if isinstance(item,dict):
                group.append({**item,'provider':provider,'text_kind':item.get('text_kind','full_text' if item.get('raw_content') else 'snippet')})
        by_provider.setdefault(provider,[]).append(group)
    groups=[]
    for row in zip_longest(*by_provider.values()):
        groups.extend(group for group in row if group is not None)
    candidates={};sources=[];metadata=[]
    remaining=250_000-len(document.tokens)
    for rank in zip_longest(*groups):
        for item in rank:
            if not item:continue
            url=safe_source_url(item.get('url'))
            if not url:continue
            raw=item.get('raw_content')
            previous=candidates.get(url)
            if previous and previous.get('raw_content') and not raw:continue
            if previous and previous.get('raw_content') and raw and len(previous['raw_content'])>=len(raw):continue
            candidates[url]={**item,'url':url}
    emit({'stage':'verification','completed':len(requests),'total':len(tasks),'message':f'Verifying text from {len(candidates)} unique source candidates.'})
    coverage={'discovered_sources':len(candidates),'checked_sources':0,'full_text_sources':0,'abstract_sources':0,
              'snippet_only_sources':0,'metadata_only_sources':0,'limited_sources':0,'truncated_sources':0,'windowed_sources':0,
              'timed_out_requests':sum(r['status']=='timed_out' for r in requests),
              'blocked_requests':sum(r['status']=='blocked' for r in requests),
              'rate_limited_requests':sum(r['status']=='rate_limited' for r in requests),
              'failed_requests':sum(r['status'] not in ('ok','timed_out','blocked','rate_limited') for r in requests)}
    leads=[];skipped=[]
    for url,item in candidates.items():
        raw=item.get('raw_content')
        if not isinstance(raw,str) or not raw.strip():
            kind='snippet' if item.get('content') else 'metadata'
            coverage[kind+'_only_sources']+=1
            leads.append({'url':url,'title':item.get('title') or url,'provider':item['provider'],
                          'kind':kind,'snippet':(item.get('content') or '')[:500],
                          'reason':'Source text unavailable; excluded from verified score.'})
            continue
        if len(sources)>=20 or time.monotonic()>=deadline:
            skipped.append({'url':url,'reason':'Source or time limit reached.'});coverage['limited_sources']+=1;continue
        try:
            source, window_info = source_document(raw, queries, deadline=deadline)
            window_info['input_truncated'] = window_info['input_truncated'] or item.get('input_truncated') is True
            window_info['received_characters'] = item.get('received_characters', len(raw))
        except DocumentError:
            skipped.append({'url':url,'reason':'Page text could not be read.'});coverage['limited_sources']+=1;continue
        if len(source.tokens)>remaining:
            skipped.append({'url':url,'reason':'Comparison word limit reached.'});coverage['limited_sources']+=1;continue
        remaining-=len(source.tokens)
        source.name=str(item.get('title') or url)[:250]
        sources.append(source)
        kind=item['text_kind']
        coverage['abstract_sources' if kind=='abstract' else 'full_text_sources']+=1
        coverage['truncated_sources']+=int(window_info['input_truncated'])
        coverage['windowed_sources']+=int(window_info['verification_windowed'])
        metadata.append({'url':url,'truncated':window_info['input_truncated'],'provider':item['provider'],
                         **window_info,
                         'text_kind':kind,'license':item.get('license'),
                         'text_origin':item['provider']+' '+('abstract' if kind=='abstract' else 'retrieved page text')})
    coverage['checked_sources']=len(sources)
    failed=any(r['status']!='ok' for r in requests)
    search={'provider':'Live multi-source search' if academic else 'Tavily','query_count':len(queries),
            'requests':len(requests),'uncached_tasks':sum(not r['cached'] for r in requests),
            'cache_hits':sum(r['cached'] for r in requests),'request_status':requests,'providers':provider_status,
            'depth':'basic','skipped_sources':skipped,'unverified_leads':leads,'coverage':coverage,
            'partial':failed or bool(skipped or leads) or bool(coverage['truncated_sources'] or coverage['windowed_sources']),
            'source_char_cap':MAX_SOURCE_CHARS,'normalization':NORMALIZATION_VERSION,
            'budget_seconds':budget,'elapsed_seconds':round(time.monotonic()-started,2)}
    if not sources:
        error=SearchError('No readable web sources were retrieved. This is not a 0% similarity result. Check Sources checked for provider failures, or try different body text.')
        error.search=search
        raise error
    try:
        report=compare_documents(document,sources,Options(),deadline=deadline)
    except ValueError as exc:
        search['partial']=True
        search['verification_status']='timed_out' if 'time budget' in str(exc) else 'failed'
        error=SearchError(str(exc));error.search=search
        raise error from exc
    search['verification_status']='complete'
    score_report(document,report,options)
    for summary,info in zip(report['sources'],metadata):summary.update(info)
    report['version']='1.3'
    report['scope']=f'{len(sources)} retrieved sources checked using {len(requests)} provider searches. '+('Partial check. ' if search['partial'] else '')+'A low score does not prove originality.'
    search['elapsed_seconds']=round(time.monotonic()-started,2)
    report['search']=search
    report['limitations']=['Verified exact matching in retrieved text is evidence for review, not a plagiarism verdict.',
                          'Search indexes and cached content can be incomplete or outdated; this is not a complete internet scan.',
                          'Abstract evidence covers only the abstract. Metadata and snippets are unverified leads and never count in the score.',
                          'Quotes and bibliography remain in evidence; optional exclusions adjust target-word scoring only.',
                          'Paraphrases can be missed; no AI-authorship score is calculated.',
                          'Source text is capped at 500,000 characters; up to three query-focused 24,000-character windows are verified. Hard truncation and selective windows are reported separately.',
                          'Matching uses symmetric citation/markup/entity and line-break hyphen cleanup; original text remains available as evidence.']
    emit({'stage':'complete','completed':len(requests),'total':len(tasks),'message':'Verification complete.'})
    return report
