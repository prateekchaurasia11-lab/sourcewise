"""Live official API adapters. Abstracts and metadata are explicitly distinguished."""
import html
import json
import os
import re
from urllib.parse import urlencode, quote
import xml.etree.ElementTree as ET
from scan_runtime import request

NAMES=('Wikipedia','OpenAlex','Crossref','arXiv','Semantic Scholar','CORE')


def text(value):
    return html.unescape(re.sub('<[^>]+>',' ',value or '')).strip()


def candidate(provider,url,title,body=None,kind='abstract',license=None):
    return {'provider':provider,'url':url,'title':title or url,'raw_content':body or None,
            'text_kind':kind if body else 'metadata','license':license}


def normalize(provider,data):
    output=[]
    if provider=='Wikipedia':
        for page in data.get('query',{}).get('pages',{}).values():
            output.append(candidate(provider,page.get('fullurl') or 'https://en.wikipedia.org/?curid='+str(page['pageid']),
                                    page.get('title'),page.get('extract'),'full_text','CC-BY-SA-4.0; attribution/history at source URL'))
    elif provider=='OpenAlex':
        for item in data.get('results',[]):
            inverted=item.get('abstract_inverted_index') or {}
            positions={i:w for w,indices in inverted.items() for i in indices if isinstance(i,int) and 0<=i<10000}
            body=' '.join(positions[i] for i in sorted(positions))
            output.append(candidate(provider,item.get('doi') or item.get('id'),item.get('title'),body))
    elif provider=='Crossref':
        for item in data.get('message',{}).get('items',[]):
            output.append(candidate(provider,'https://doi.org/'+item['DOI'],(item.get('title') or [''])[0],text(item.get('abstract'))))
    elif provider=='Semantic Scholar':
        for item in data.get('data',[]):
            output.append(candidate(provider,item.get('url') or 'https://www.semanticscholar.org/paper/'+item['paperId'],item.get('title'),item.get('abstract')))
    elif provider=='CORE':
        for item in data.get('results',[]):
            # CORE may advertise fullText without granting a reusable license. Use abstracts only.
            links=item.get('sourceFulltextUrls') or []
            output.append(candidate(provider,links[0] if links else 'https://core.ac.uk/works/'+str(item['id']),item.get('title'),item.get('abstract')))
    elif provider=='arXiv':
        root=ET.fromstring(data)
        ns={'a':'http://www.w3.org/2005/Atom'}
        for item in root.findall('a:entry',ns):
            url=item.findtext('a:id','',ns).replace('http://','https://',1)
            if '/abs/' in url:
                output.append(candidate(provider,url,text(item.findtext('a:title','',ns)),text(item.findtext('a:summary','',ns))))
    return output


def academic_search(provider,query):
    if provider=='Wikipedia':
        # User language inferred from passage; only fixed Wikimedia hosts.
        language='hi' if re.search('[\u0900-\u097f]',query) else 'en'
        params={'action':'query','format':'json','generator':'search','gsrsearch':query,'gsrlimit':3,
                'prop':'extracts|info','inprop':'url','explaintext':1,'exlimit':'max','maxlag':5}
        body=request(provider,language+'.wikipedia.org','/w/api.php?'+urlencode(params),interval=.5)
    elif provider=='OpenAlex':
        params={'search':query,'per-page':3}
        if os.environ.get('OPENALEX_API_KEY'):params['api_key']=os.environ['OPENALEX_API_KEY']
        body=request(provider,'api.openalex.org','/works?'+urlencode(params))
    elif provider=='Crossref':
        body=request(provider,'api.crossref.org','/works?'+urlencode({'query.bibliographic':query,'rows':3}))
    elif provider=='Semantic Scholar':
        headers={'x-api-key':os.environ['SEMANTIC_SCHOLAR_API_KEY']} if os.environ.get('SEMANTIC_SCHOLAR_API_KEY') else {}
        body=request(provider,'api.semanticscholar.org','/graph/v1/paper/search?'+urlencode({'query':query,'limit':3,'fields':'title,url,abstract,openAccessPdf'}),headers)
    elif provider=='arXiv':
        terms=' AND '.join('all:'+word for word in re.findall(r'\w+',query)[:8])
        body=request(provider,'export.arxiv.org','/api/query?'+urlencode({'search_query':terms,'max_results':3}),interval=3.1)
    elif provider=='CORE':
        body=request(provider,'api.core.ac.uk','/v3/search/works?'+urlencode({'q':query,'limit':3}),
                     {'Authorization':'Bearer '+os.environ['CORE_API_KEY']},interval=10)
    else:
        raise ValueError('Unknown provider.')
    return {'results':normalize(provider,body if provider=='arXiv' else json.loads(body))}
