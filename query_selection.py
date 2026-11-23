"""Choose distinctive passages without searching quotations or reference lists."""
import math
import re
from similarity import Options, eligible

COMMON=set('the a an and or is are was were be been of to in on for with this that these those it as by from we our study paper results introduction conclusion'.split())


def make_queries(document):
    tokens=document.tokens
    if len(tokens)<8:
        raise ValueError('Enter at least eight words so a passage can be searched.')
    allowed=eligible(document,Options(exclude_quotes=True,exclude_bibliography=True))
    candidates=[]
    start=0
    while start<len(tokens):
        if not allowed[start]:
            start+=1;continue
        end=start+1
        while end<len(tokens) and allowed[end] and tokens[end].page==tokens[start].page:
            gap=document.pages[tokens[end].page][tokens[end-1].end:tokens[end].start]
            if re.search(r'[.!?।\n]',gap):
                break
            end+=1
        # Long sentences become contiguous, complete-word excerpts.
        for offset in range(start,end,20):
            window=tokens[offset:min(offset+20,end)]
            if len(window)<12 and not (len(tokens)<12 and len(window)>=8):
                continue
            words=[t.normalized for t in window]
            # Tuning-set comparison favored contiguous 12-word windows; no POS model.
            if len(words) > 12:
                short_windows = [words[i:i + 12] for i in range(len(words) - 11)]
                words = max(short_windows, key=lambda w: sum(len(term) >= 5 and term not in COMMON for term in set(w)))
            query=' '.join(words)
            if len(query)>300:
                continue
            distinct=sum(len(w)>=5 and w not in COMMON for w in set(words))
            score=distinct/len(words)+len(set(words))/len(words)
            candidates.append((offset,query,score))
        start=end
    # Sparse extraction (e.g. line-wrapped PDFs) needs eligible contiguous runs.
    if not candidates:
        for start in range(0,len(tokens),18):
            window=tokens[start:start+18]
            if len(window)>=8 and all(allowed[start:start+len(window)]):
                query=' '.join(t.normalized for t in window)
                if len(query)<=300:
                    candidates.append((start,query,0))
    count=min(20,max(1,math.ceil(len(tokens)/100)),len(candidates))
    chosen=[]
    # Rank within document regions so high-scoring beginnings cannot crowd out endings.
    for region in range(count):
        group=[c for c in candidates if min(count-1,c[0]*count//len(tokens))==region]
        if group:
            chosen.append(max(group,key=lambda c:(c[2],c[0])))
    return list(dict.fromkeys(c[1] for c in sorted(chosen)))
