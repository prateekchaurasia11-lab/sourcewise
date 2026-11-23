"""Small convenience benchmark, not an estimate of internet-wide plagiarism recall.

prepare uses public source-URL queries to obtain ground truth, then keeps one
short attributed excerpt per page. run searches those excerpts independently.
Preparation via the tested provider biases the sample toward retrievable pages;
this limitation is recorded in every result. No submitted documents are saved.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from documents import extract_document
from similarity import compare_documents,Options,score_report
from tavily_connection import oauth_search
from web_sources import check_web,SearchError

ROOT=Path(__file__).parent/'evaluation'
URLS=[('wikipedia','https://en.wikipedia.org/wiki/'+name) for name in
      ('Scramjet','Photosynthesis','Black_hole','Quantum_computing','Plate_tectonics','Machine_learning','Water_cycle','India')]
URLS += [('arxiv','https://arxiv.org/abs/'+identifier) for identifier in
         ('1706.03762','1512.03385','1406.2661','1810.04805','2005.14165','1312.6114')]
URLS += [('blog','https://huggingface.co/blog/'+slug) for slug in
         ('bert-101','rlhf','lora','peft','annotated-diffusion','how-to-generate')]


def canonical(url):
    parts=urlsplit(url)
    return (parts.hostname or '').removeprefix('www.')+parts.path.rstrip('/')


def prepare():
    ROOT.mkdir(exist_ok=True)
    def one(pair):
        category,url=pair
        try:
            response=oauth_search(url)
            item=next((r for r in response.get('results',[]) if canonical(r.get('url',''))==canonical(url) and r.get('raw_content')),None)
            if not item:return {'category':category,'source_url':url,'error':'Ground-truth text unavailable'}
            raw=item['raw_content']
            # Avoid menu/link lines; select a prose sentence, then retain <=24 words.
            raw=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',raw)
            candidates=[]
            for paragraph in raw.split('\n\n'):
                if any(c in paragraph for c in ('|','[',']')) or paragraph.lstrip().startswith(('#','*','-','!')):continue
                for sentence in re.split(r'(?<=[.!?])\s+',paragraph):
                    words=sentence.split()
                    if 15<=len(words)<=75 and sum(w.isalpha() for w in words)>10:
                        candidates.append(' '.join(words[:24]))
            if not candidates:return {'category':category,'source_url':url,'error':'No suitable ground-truth prose'}
            passage=re.sub(r'^>\s*Abstract:\s*','',candidates[0]).replace('**','')
            return {'id':category+'-'+url.rsplit('/',1)[-1],'category':category,'label':'copied',
                    'source_url':url,'source_title':item.get('title',url),'text':passage,
                    'provenance':'Short attributed benchmark quotation; provider-retrieved convenience sample',
                    'retrieved_at':datetime.now(timezone.utc).isoformat()}
        except Exception:
            return {'category':category,'source_url':url,'error':'Ground-truth retrieval failed'}
    with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(one,URLS))
    (ROOT/'fixtures.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'prepared':sum('text' in r for r in rows),'failed':sum('error' in r for r in rows)}))


ORIGINALS=[
 'My imaginary lantern orchard records violet raindrops using biscuit shaped instruments beside a silent cardboard observatory.',
 'We constructed a fictional sandalwood turbine whose miniature velvet blades arrange musical pebbles in alphabetical order each afternoon.',
 'This invented experiment measures the patience of paper dragons while their copper umbrellas drift across an imaginary laboratory.',
 'Our unpublished toy model describes a lavender submarine carrying glass apricots through a deliberately nonexistent mountain tunnel.'
]


def controls(rows):
    """Controlled verification isolates matching behavior from discovery failures."""
    sources=[extract_document('public-source.txt',r['text'].encode()) for r in rows if 'text' in r]
    output=[]
    for i,body in enumerate(ORIGINALS):
        report=compare_documents(extract_document('original.txt',body.encode()),sources,Options())
        output.append({'id':f'original-{i}','label':'original','coverage':report['coverage'],'false_positive':report['matched_tokens']>0})
    for i,row in enumerate(r for r in rows[:4] if 'text' in r):
        body='Original contextual discussion introduces this correctly attributed quotation for readers. "'+row['text']+'"\nReferences\n'+row['source_url']
        target=extract_document('cited.txt',body.encode())
        report=compare_documents(target,sources,Options());score_report(target,report,Options(exclude_quotes=True,exclude_bibliography=True))
        output.append({'id':f'quoted-{i}','label':'quoted_and_cited','raw_coverage':report['scoring']['raw_coverage'],
                       'adjusted_coverage':report['coverage'],'false_positive':report['matched_tokens']>0})
    for i,row in enumerate(r for r in rows[8:12] if 'text' in r):
        # Synthetic light edits are labeled, not represented as a human paraphrase dataset.
        words=row['text'].split()
        for j in range(3,len(words),5):words[j]='reformulated'
        target=extract_document('paraphrase.txt',' '.join(words).encode())
        report=compare_documents(target,sources,Options())
        output.append({'id':f'paraphrase-{i}','label':'synthetic_light_edits','coverage':report['coverage'],'detected':report['matched_tokens']>0})
    return output


def run(academic=False):
    rows=json.loads((ROOT/'fixtures.json').read_text(encoding='utf-8'))
    def one(row):
        result={k:v for k,v in row.items() if k not in ('text','provenance','source_title')}
        if 'text' not in row:return result
        try:
            report=check_web(extract_document('public-benchmark.txt',row['text'].encode()),'',academic=academic,budget=35)
            search=report['search']
            checked=[s for s in report['sources'] if canonical(s['url'])==canonical(row['source_url'])]
            leads=search['unverified_leads']+search['skipped_sources']
            result.update(discovered=bool(checked) or any(canonical(s['url'])==canonical(row['source_url']) for s in leads),
                          retrieved=bool(checked),verified=any(s['verified_matched_tokens']>=8 for s in checked),
                          any_source_coverage=report['coverage'],partial=search['partial'],seconds=search['elapsed_seconds'])
        except (SearchError,ValueError) as exc:
            result.update(discovered=False,retrieved=False,verified=False,error=str(exc))
        return result
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(one,rows))
    metrics={}
    for category in ('wikipedia','arxiv','blog','all'):
        selected=[r for r in results if category=='all' or r['category']==category]
        eligible=[r for r in selected if 'text' in next((x for x in rows if x['source_url']==r['source_url']),{})]
        n=len(eligible)
        metrics[category]={'planned':len(selected),'ground_truth_available':n,
             'source_discovery':sum(r.get('discovered',False) for r in eligible),
             'source_text_retrieved':sum(r.get('retrieved',False) for r in eligible),
             'source_match_verified':sum(r.get('verified',False) for r in eligible),
             'source_discovery_recall':round(sum(r.get('discovered',False) for r in eligible)/n,3) if n else None,
             'retrieval_given_discovery':round(sum(r.get('retrieved',False) for r in eligible)/max(1,sum(r.get('discovered',False) for r in eligible)),3),
             'verification_given_retrieval':round(sum(r.get('verified',False) for r in eligible)/max(1,sum(r.get('retrieved',False) for r in eligible)),3)}
    control_results=controls(rows)
    original=[r for r in control_results if r['label']=='original']
    quoted=[r for r in control_results if r['label']=='quoted_and_cited']
    live_inputs=[('original',body,None) for body in ORIGINALS]
    for row in rows[:4]:
        if 'text' in row:
            live_inputs.append(('quoted_and_cited','Independent contextual discussion introduces a correctly attributed public source quotation for careful review. "'+row['text']+'"\nReferences\n'+row['source_url'],Options(exclude_quotes=True,exclude_bibliography=True)))
    for row in rows[8:12]:
        if 'text' in row:
            words=row['text'].split()
            for j in range(3,len(words),5):words[j]='reformulated'
            live_inputs.append(('synthetic_light_edits',' '.join(words),None))
    def live_control(item):
        label,body,settings=item
        try:
            report=check_web(extract_document('public-control.txt',body.encode()),'',options=settings,academic=academic,budget=35)
            return {'label':label,'status':'completed','coverage':report['coverage'],
                    'any_verified_match':report['scoring']['raw_matched_words']>0,
                    'false_positive':report['matched_tokens']>0 if label!='synthetic_light_edits' else None,
                    'partial':report['search']['partial']}
        except (SearchError,ValueError):
            return {'label':label,'status':'incomplete','coverage':None,'false_positive':None}
    with ThreadPoolExecutor(max_workers=2) as pool:live_controls=list(pool.map(live_control,live_inputs))
    payload={'created_at':datetime.now(timezone.utc).isoformat(),'mode':'multi-provider' if academic else 'Tavily-only',
       'limitations':['Small convenience sample; not population recall or production precision.',
                      'Ground truth was obtained by URL lookup with Tavily: selection favors provider-retrievable pages.',
                      'Offline controls isolate verification; separate live controls include incomplete searches. Completed live controls can still have partial coverage.',
                      'Original controls are newly authored synthetic sentences; absence from the entire web is not proven.',
                      'Light-edit controls are synthetic edits, not a validated semantic paraphrase benchmark.',
                      'No independent exact-phrase engine baseline was tested; these numbers cannot establish provider superiority.'],
       'metrics':metrics,'original_control_false_positive_rate':sum(r['false_positive'] for r in original)/len(original),
       'quoted_control_adjusted_false_positive_rate':sum(r['false_positive'] for r in quoted)/len(quoted) if quoted else None,
       'controls':control_results,'live_controls':live_controls,'results':results}
    (ROOT/('results-multi.json' if academic else 'results-tavily.json')).write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'metrics':metrics,'controls':control_results},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=('prepare','run'));parser.add_argument('--academic',action='store_true')
    args=parser.parse_args()
    prepare() if args.action=='prepare' else run(args.academic)
