"""Search via FTS5 trigram candidates plus verification against the actual page."""
import json
import re
import time
import zlib
from functools import lru_cache

import regex
from rapidfuzz import fuzz

from catalog import normalize


@lru_cache(maxsize=256)
def variants(token):
    if not any('\u3400'<=c<='\u9fff' for c in token):
        return (token,)
    from opencc import OpenCC
    return tuple(dict.fromkeys([token,OpenCC('s2t').convert(token),OpenCC('t2s').convert(token)]))


class Query:
    def __init__(self, opts):
        self.raw = str(opts.get('q','')).strip()
        self.mode = opts.get('mode','full')
        if len(self.raw)>180:
            raise ValueError('查询最多 180 字')
        self.rx=None
        self.groups=[]
        self.deadline=time.monotonic()+15
        if self.raw and self.mode=='regex':
            try:
                self.rx=regex.compile(self.raw,regex.I)
            except regex.error as exc:
                raise ValueError('正则表达式有误') from exc
        elif self.mode=='boolean':
            parts=re.findall(r'-?"[^"]+"|\||[^|\s]+',self.raw)
            group=[]
            for tok in parts+['|']:
                if tok=='|':
                    if group:
                        if all(neg for term,neg in group):
                            raise ValueError('每组至少需要一个肯定关键词')
                        self.groups.append(group)
                    group=[]
                else:
                    neg=tok.startswith('-')
                    token=normalize(tok[int(neg):].strip('"'))
                    if token:
                        group.append((token,neg))
        elif self.mode=='han' and self.raw:
            self.groups=[[(term,False)] for term in variants(normalize(self.raw))]
        elif self.raw:
            self.groups=[[(normalize(self.raw),False)]]
        self.terms=list(dict.fromkeys(t for g in self.groups for t,n in g if not n))

    def sql(self):
        if not self.groups or self.mode=='fuzzy':
            return '',[]
        where,params=[],[]
        for group in self.groups:
            expr=[]
            for t,neg in group:
                if not neg and len(t)>=3:
                    tris=list(dict.fromkeys(t[i:i+3] for i in range(len(t)-2)))
                    expr.append('p.id in (select rowid from ft where ft match ?)')
                    params.append(' AND '.join('"'+v.replace('"','""')+'"' for v in tris[:12]))
                expr.append('instr(p.norm,?)'+('=0' if neg else '>0'))
                params.append(t)
            where.append('('+' AND '.join(expr)+')')
        return ' AND ('+' OR '.join(where)+')',params

    def spans(self,text,norm=None,limit=300):
        if not self.raw or not text:
            return []
        if self.rx:
            found=[]
            for m in self.rx.finditer(text,timeout=.035):
                if m.start()!=m.end():
                    found.append(m.span())
                if len(found)>=limit:
                    break
            return found
        if norm is None:
            norm=normalize(text)
        spans=[]
        if self.mode=='fuzzy':
            if not self.terms:
                return []
            m=fuzz.partial_ratio_alignment(self.terms[0],norm,score_cutoff=74)
            if m:
                spans=[(m.dest_start,m.dest_end)]
        else:
            for group in self.groups:
                if not all((t in norm)!=neg for t,neg in group):
                    continue
                for t,neg in group:
                    if neg:
                        continue
                    start=0
                    while len(spans)<limit:
                        i=norm.find(t,start)
                        if i<0:
                            break
                        spans.append((i,i+len(t)))
                        start=i+len(t)
        if not spans:
            return []
        offsets=[]
        stop=max(j for _,j in spans)
        for i,ch in enumerate(text):
            if not ch.isspace():
                offsets.extend([i]*len(normalize(ch)))
            if len(offsets)>=stop:
                break
        result=[]
        for i,j in sorted(spans):
            if j>len(offsets) or i==j:
                continue
            a,b=offsets[i],offsets[j-1]+1
            if result and result[-1][1]>=a:
                result[-1]=(result[-1][0],max(b,result[-1][1]))
            else:
                result.append((a,b))
        return result

    def quality(self,text,norm):
        if time.monotonic()>self.deadline:
            raise TimeoutError()
        if self.rx:
            return len(self.spans(text,limit=20))
        if self.mode=='fuzzy':
            return fuzz.partial_ratio(self.terms[0],norm,score_cutoff=74) if self.terms else 0
        if any(all((t in norm)!=neg for t,neg in group) for group in self.groups):
            return sum(min(20,norm.count(t)) for t in self.terms)
        return 0


def selected(opts):
    clauses=['1=1']
    args=[]
    scope=opts.get('scope')
    if scope=='focus':
        clauses.append('priority=1')
    elif scope=='star':
        clauses.append('star=1')
    elif scope=='issues':
        clauses.append("state not in ('ready')")
    elif scope=='locked':
        clauses.append("state='locked'")
    elif scope=='root':
        clauses.append('root=?')
        args.append(opts.get('root',''))
    if opts.get('only'):
        clauses.append('id=?')
        args.append(int(opts['only']))
    if opts.get('tag'):
        clauses.append('id in (select doc from tags where tag=?)')
        args.append(opts['tag'])
    if opts.get('filename'):
        clauses.append('instr(lower(name),lower(?))>0')
        args.append(opts['filename'])
    if opts.get('state'):
        clauses.append('state=?')
        args.append(opts['state'])
    exts=[s for s in re.split(r'[,， .]+',opts.get('ext','').lower()) if s][:40]
    if exts:
        clauses.append('ext in ('+','.join('?'*len(exts))+')')
        args.extend(exts)
    if opts.get('folder'):
        clauses.append('instr(lower(path),lower(?))>0')
        args.append(opts['folder'])
    if opts.get('days'):
        clauses.append('stamp>=?')
        args.append(int((time.time()-int(opts['days'])*86400)*1e9))
    if opts.get('minKB'):
        clauses.append('size>=?')
        args.append(int(opts['minKB'])*1024)
    return ' AND '.join(clauses),args


def search(db,opts,export=False):
    started=time.perf_counter()
    query=Query(opts)
    cond,args=selected(opts)
    docs={d['id']:dict(d) for d in db.execute('select * from docs where '+cond,args)}
    hits={}
    for did,d in docs.items():
        score=query.quality(d['name'],normalize(d['name'])) if query.raw else 0
        if not query.raw or (score and query.mode!='body'):
            hits[did]={'ids':[], 'num':1,'score':score*2,'byName':bool(score)}
    if query.raw and query.mode not in ('name','semantic') and docs:
        clause,params=query.sql()
        # Avoid reading full text or doing Python normalization on the hot path.
        cols='p.doc,p.num,p.norm'+(',p.text' if query.rx else '')
        sql=f'select {cols} from pages p where p.doc in (select id from docs where {cond})'+clause
        for row in db.execute(sql,args+params):
            did,n,norm=row[:3]
            score=query.quality(row[3] if query.rx else '',norm)
            if score:
                h=hits.setdefault(did,{'ids':[],'num':n,'score':0,'byName':False})
                if not h['ids'] or score>h['score']:
                    h['num']=n
                h['score']=max(h['score'],score)
                h['ids'].append(n)
    if query.raw and query.mode in ('semantic','hybrid') and docs:
        from semantic import ranked
        vectors=ranked(db,query.raw,docs)
        if query.mode=='semantic':
            hits=vectors
        else:
            ranks=sorted(hits,key=lambda k:(-int(bool(hits[k]['ids'])),-hits[k]['score'],-len(hits[k]['ids'])))
            for rank,i in enumerate(ranks):
                hits[i]['score']=1.1/(25+rank)
            for rank,(i,h) in enumerate(vectors.items()):
                bonus=1/(25+rank)
                if i in hits:
                    prev=hits[i]
                    if not prev['ids']:
                        prev.update(num=h['num'],ids=h['ids'],passage=h['passage'])
                    prev['similarity']=h['similarity']
                    prev['score']+=bonus
                else:
                    hits[i]=dict(h,score=bonus)
    if query.raw and opts.get('excludeMatches') and query.mode not in ('semantic','hybrid'):
        hits={i:dict(ids=[],num=1,score=0,byName=False) for i in docs if i not in hits}
    order=opts.get('sort')
    def key(i):
        d,h=docs[i],hits[i]
        if order=='name':
            return d['name'].casefold()
        if order=='recent':
            return -d['stamp']
        if order=='large':
            return -d['size']
        if query.raw:
            return (-int(bool(h['ids'])),-h['score'],-len(h['ids']),d['name'])
        return (d['state']!='ready',-d['priority'],-d['stamp'])
    ids=sorted(hits,key=key)
    offset=0 if export else max(0,int(opts.get('offset',0)))
    items=[]
    for did in (ids if export else ids[offset:offset+50]):
        d,h=docs[did],hits[did]
        row=db.execute('select text,norm,via from pages where doc=? and num=?',(did,h['num'])).fetchone()
        text,norm,via=row if row else ('','','')
        marks=query.spans(text,norm) if h['ids'] else []
        at=marks[0][0] if marks else h.get('passage',[0])[0]
        start=max(0,at-(32 if marks else 0))
        end=min(len(text),max(start+172,at+len(query.raw)+40))
        h['ids'].sort()
        tags=[r[0] for r in db.execute("select tag from tags where doc=? order by tag",(did,))]
        items.append(dict(**d,**h,tags=tags,via=via,snippet=text[start:end],cut=start>0,
                          marks=[[max(0,a-start),min(b,end)-start] for a,b in marks if a<end and b>start],
                          titleMarks=query.spans(d['name']) if h['byName'] else []))
    return dict(items=items,count=len(ids),pages=sum(len(h['ids']) for h in hits.values()),
                ms=round(1000*(time.perf_counter()-started)))


def detail(db,opts):
    page=db.execute('select * from pages where doc=? and num=?',(opts['id'],opts['num'])).fetchone()
    if not page:
        raise ValueError('这一页尚未建立索引')
    query=Query(opts)
    marks=query.spans(page['text'],page['norm']) if query.mode!='name' else []
    semantic_range=opts.get('passage')
    if not marks and query.mode in ('semantic','hybrid') and semantic_range:
        a,b=map(int,semantic_range)
        if 0<=a<b<=len(page['text']):
            marks=[(a,b)]
    rects=[]
    if page['boxes'] and marks:
        for left,right,x,y,u,v in json.loads(zlib.decompress(page['boxes'])):
            for a,b in marks:
                if a<right and b>left:
                    unit=(u-x)/max(1,right-left)
                    rects.append([x+max(0,a-left)*unit,y,x+min(right-left,b-left)*unit,v])
    bookmarked=db.execute('select 1 from bookmarks where doc=? and num=?',(opts['id'],opts['num'])).fetchone()
    return dict(text=page['text'],via=page['via'],marks=marks,rects=rects,bookmarked=bool(bookmarked))
