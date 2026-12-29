"""Local BGE embeddings. All document vectors are stored inside the same encrypted DB."""
from pathlib import Path
import hashlib
import os
import threading
import time
from functools import lru_cache

MODEL='Xenova/bge-small-zh-v1.5'
REV='75c43b069aac4d136ba6bc1122f995fedcfd2781'
HASHES={'tokenizer.json':'48cea5d44424912a6fd1ea647bf4fe50b55ab8b1e5879c3275f80e339e8fae26',
        'model.onnx':'69a0b846f4f116b5e6aabf9546ea6754d02264f3211a13a1bd69b31b8040749a'}
INDEX_VERSION=REV+'-256x32-cls-v1'
DDL="""
CREATE TABLE IF NOT EXISTS vectors(
 page INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
 start INTEGER NOT NULL, stop INTEGER NOT NULL, vec BLOB NOT NULL,
 PRIMARY KEY(page,start));
CREATE TRIGGER IF NOT EXISTS vi AFTER DELETE ON pages BEGIN
 UPDATE progress SET value=CAST(value AS INTEGER)+1 WHERE key='vec_epoch';
END;
INSERT OR IGNORE INTO progress VALUES('vec_epoch','0');
"""
_lock=threading.Lock()
_cached=None


def location():
    return Path(os.getenv('YEXUN_MODEL_DIR',Path(__file__).with_name('model')))


def available():
    return all((location()/name).is_file() for name in HASHES)


def verify_model(folder):
    for name,expected in HASHES.items():
        with (folder/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
                raise ValueError('模型文件未通过完整性校验')


class Encoder:
    def __init__(self,gpu=False):
        import onnxruntime as rt
        from tokenizers import Tokenizer
        import numpy as np
        self.np=np
        base=location()
        verify_model(base)
        self.tok=Tokenizer.from_file(str(base/'tokenizer.json'))
        self.tok.no_padding()
        self.tok.no_truncation()
        settings=rt.SessionOptions()
        settings.intra_op_num_threads=4
        settings.enable_mem_pattern=False
        settings.log_severity_level=3
        providers=['CPUExecutionProvider']
        if gpu and 'DmlExecutionProvider' in rt.get_available_providers():
            providers.insert(0,'DmlExecutionProvider')
        self.session=rt.InferenceSession(str(base/'model.onnx'),sess_options=settings,providers=providers)
        self.provider=self.session.get_providers()[0]

    def encode(self,inputs,width):
        np=self.np
        x=np.zeros((len(inputs),width),dtype=np.int64)
        for i,data in enumerate(inputs):
            x[i,:len(data)+2]=[101,*data,102]
        hidden=self.session.run(None,dict(input_ids=x,attention_mask=(x>0).astype(np.int64),
                                          token_type_ids=np.zeros_like(x)))[0]
        values=hidden[:,0].copy()
        values/=np.maximum(np.linalg.norm(values,axis=1,keepdims=True),1e-8)
        if not np.isfinite(values).all():
            raise ArithmeticError('embedding inference failed')
        return values

    def query(self,text):
        ids=self.tok.encode('为这个句子生成表示以用于检索相关文章：'+text,add_special_tokens=False).ids[:254]
        return self.encode([ids],len(ids)+2)[0]

    def passages(self,text):
        result=self.tok.encode(text,add_special_tokens=False)
        ids,offsets=result.ids,result.offsets
        if not ids:
            yield 0,len(text),[100]
        for i in range(0,len(ids),222):
            end=min(i+254,len(ids))
            yield offsets[i][0],offsets[end-1][1],ids[i:end]
            if end==len(ids):
                break


def statistics(db):
    info=dict(db.execute("select key,value from progress where key like 'vec_%'"))
    return dict(available=available(),enabled=info.get('vec_model')==INDEX_VERSION,
                total=int(info.get('vec_total','0')),indexed=int(info.get('vec_done','0')),
                count=int(info.get('vec_count','0')),provider=info.get('vec_engine',''),
                state=info.get('vec_state','off'))


def build(db,gpu=True,verbose=False):
    if not available():
        raise ValueError('请先安装语义模型')
    from catalog import progress
    db.executescript(DDL)
    state=dict(db.execute("select key,value from progress where key like 'vec_%'"))
    if state.get('vec_model')!=INDEX_VERSION:
        db.execute('delete from vectors')
        db.execute("update progress set value=value+1 where key='vec_epoch'")
        progress(db,vec_model=INDEX_VERSION)
    total=db.execute("select count(*) from pages where norm<>''").fetchone()[0]
    missing=[r[0] for r in db.execute("""select id from pages where norm<>''
        and not exists(select 1 from vectors where page=pages.id) order by id""")]
    done=total-len(missing)
    count=db.execute('select count(*) from vectors').fetchone()[0]
    if not missing:
        if int(state.get('vec_total','-1'))!=total or state.get('vec_state')!='ready':
            progress(db,vec_total=total,vec_done=total,vec_count=count,vec_state='ready')
        return
    progress(db,vec_total=total,vec_done=done,vec_count=count,vec_state='building')
    enc=Encoder(gpu)
    progress(db,vec_engine=enc.provider)
    start=time.monotonic()
    # A block commits only after every passage for every page has been encoded.
    for pos in range(0,len(missing),384):
        ids=missing[pos:pos+384]
        args=','.join('?'*len(ids))
        rows=list(db.execute('select id,text from pages where id in ('+args+')',ids))
        buckets={}
        for pid,text in rows:
            for a,b,tokens in enc.passages(text):
                width=((len(tokens)+33)//32)*32
                buckets.setdefault(width,[]).append((pid,a,b,tokens))
        output=[]
        for width,group in buckets.items():
            for i in range(0,len(group),32):
                batch=group[i:i+32]
                try:
                    embeddings=enc.encode([x[3] for x in batch],width)
                except Exception:
                    if enc.provider=='CPUExecutionProvider':
                        raise
                    enc=Encoder(False)
                    progress(db,vec_engine=enc.provider)
                    embeddings=enc.encode([x[3] for x in batch],width)
                output.extend((pid,a,b,v.astype('<f2').tobytes()) for (pid,a,b,_),v in zip(batch,embeddings))
        db.executemany('insert or replace into vectors values(?,?,?,?)',output)
        count+=len(output)
        done+=len(rows)
        db.execute("update progress set value=value+1 where key='vec_epoch'")
        progress(db,vec_done=done,vec_count=count)
        if verbose and pos%1920==0:
            print(done,total,count,enc.provider,round(time.monotonic()-start,1),flush=True)
    progress(db,vec_state='ready')


@lru_cache(maxsize=1)
def query_encoder():
    return Encoder(False)


def matrix(db):
    import numpy as np
    global _cached
    epoch=db.execute("select value from progress where key='vec_epoch'").fetchone()
    key=(db.execute('pragma database_list').fetchone()[2],epoch[0] if epoch else None)
    if _cached and _cached[0]==key:
        return _cached[1:]
    rows=db.execute('''select doc,num,start,stop,vec from vectors v join pages p on v.page=p.id''')
    chunks=[]
    metas=[]
    while group:=rows.fetchmany(4096):
        metas.extend([tuple(x[:4]) for x in group])
        chunks.append(np.frombuffer(b''.join(x[4] for x in group),dtype='<f2').reshape(-1,512))
    mat=np.concatenate(chunks).astype('float32') if chunks else np.empty((0,512),dtype='float32')
    _cached=(key,metas,mat)
    return metas,mat


def ranked(db,query,docs,limit=100):
    import numpy as np
    if not statistics(db)['enabled'] or not available():
        raise ValueError('请先在索引管理中建立语义索引')
    with _lock:
        metas,mat=matrix(db)
        vector=query_encoder().query(query)
        scores=mat @ vector
    # Restrict the search space before the top-k selection.
    allowed=set(docs)
    candidates=np.fromiter((i for i,r in enumerate(metas) if r[0] in allowed),dtype=np.int64)
    order=candidates[np.argsort(-scores[candidates])]
    hits={}
    for i in order:
        did,num,start,stop=metas[i]
        score=float(scores[i])
        if did not in hits:
            if len(hits)>=limit:
                break
            hits[did]=dict(ids=[num],num=num,score=score,similarity=score,
                           byName=False,passage=[start,stop])
        else:
            hit=hits[did]
            if num not in hit['ids'] and len(hit['ids'])<5 and score>=hit['similarity']-.045:
                hit['ids'].append(num)
    return hits
