"""Page-level index with persistent checkpoints and local OCR."""
import json
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
import bisect
import zlib
import zipfile
from pathlib import Path
from concurrent.futures import wait, FIRST_COMPLETED

if Path(__file__).with_name('packages').is_dir():
    sys.path.insert(0,str(Path(__file__).with_name('packages')))

from extract import files, sections, pdf, IMAGES
from recognize import Pool, raster
import vault
import special

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs(
 id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT UNIQUE NOT NULL, root TEXT,
 name TEXT, ext TEXT, stamp INTEGER, size INTEGER, priority INTEGER, star INTEGER DEFAULT 0,
 state TEXT, total INTEGER DEFAULT 0, protected INTEGER DEFAULT 0, note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS pages(
 id INTEGER PRIMARY KEY, doc INTEGER REFERENCES docs ON DELETE CASCADE, num INTEGER,
 text TEXT, norm TEXT, via TEXT, boxes BLOB, UNIQUE(doc,num)
);
CREATE VIRTUAL TABLE IF NOT EXISTS ft USING fts5(norm,content=pages,content_rowid=id,
 tokenize='trigram case_sensitive 1', detail=none);
CREATE TRIGGER IF NOT EXISTS ad AFTER DELETE ON pages BEGIN
 INSERT INTO ft(ft,rowid,norm) VALUES('delete',old.id,old.norm);
END;
CREATE TRIGGER IF NOT EXISTS ai AFTER INSERT ON pages BEGIN
 INSERT INTO ft(rowid,norm) VALUES(new.id,new.norm);
END;
CREATE TABLE IF NOT EXISTS progress(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS archive_rules(path TEXT PRIMARY KEY,stamp INTEGER,size INTEGER,allowed INTEGER);
CREATE TABLE IF NOT EXISTS tags(doc INTEGER REFERENCES docs ON DELETE CASCADE,tag TEXT,PRIMARY KEY(doc,tag));
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY,request TEXT UNIQUE,seen INTEGER);
CREATE TABLE IF NOT EXISTS bookmarks(doc INTEGER REFERENCES docs ON DELETE CASCADE,num INTEGER,
 title TEXT,PRIMARY KEY(doc,num));
"""


def connect(folder, init=False):
    db = vault.open_index(folder,init)
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA synchronous=NORMAL')
    if init:
        db.execute('PRAGMA journal_mode=WAL')
        db.executescript(SCHEMA)
    return db


def config(folder):
    if (Path(folder)/vault.PROFILE).exists():
        return vault.profile(folder)['config']
    return json.loads((Path(folder)/'config.json').read_text('utf-8-sig'))


def normalize(text):
    return ''.join(unicodedata.normalize('NFKC',text).casefold().split())


def clean_ocr(text,boxes):
    # Windows inserts spaces between Chinese characters. Preserve the source
    # line breaks and the character coordinates used by the preview.
    gaps=list(re.finditer(r'(?<=[\u3400-\u9fff，。！？、：；（）])[ \t]+(?=[\u3400-\u9fff，。！？、：；（）])',text))
    if not gaps:
        return text,boxes
    cuts=[i for m in gaps for i in range(m.start(),m.end())]
    if boxes:
        values=json.loads(zlib.decompress(boxes))
        for box in values:
            for k in (0,1):
                box[k]-=bisect.bisect_left(cuts,box[k])
        boxes=zlib.compress(json.dumps(values).encode())
    return ''.join(text[a:b] for a,b in zip([0]+[m.end() for m in gaps],[m.start() for m in gaps]+[len(text)])),boxes


def put(db, did, num, text, via, boxes=None):
    if via=='ocr':
        text,boxes=clean_ocr(text,boxes)
    text = text.replace('\x00','').encode('utf-8','replace').decode()
    db.execute('delete from pages where doc=? and num=?',(did,num))
    db.execute('insert into pages(doc,num,text,norm,via,boxes) values(?,?,?,?,?,?)',
               (did,num,text,normalize(text),via,boxes))


def progress(db, **items):
    db.executemany('insert or replace into progress values(?,?)',
                   [(k,str(v)) for k,v in items.items()])
    db.commit()


def inventory(db, cfg):
    focus = set(map(Path,cfg.get('priority',[])))
    known = {Path(d['path']):d for d in db.execute('select * from docs')}
    archive_cache={r['path']:r for r in db.execute('select * from archive_rules')}
    for path,root,st in files(cfg):
        if path.suffix.lower()[1:] in special.ARCHIVES:
            from_archive=archive_cache.pop(str(path),None)
            if st.st_size>special.MAX_PACKAGE:
                db.execute('delete from archive_rules where path=?',(str(path),))
                continue
            if from_archive and (from_archive['stamp'],from_archive['size'])==(st.st_mtime_ns,st.st_size):
                allowed=from_archive['allowed']
            else:
                db.commit()
                allowed=available(path) and special.bundle_allowed(path)
                db.execute('insert or replace into archive_rules values(?,?,?,?)',
                          (str(path),st.st_mtime_ns,st.st_size,int(allowed)))
            if not allowed:
                continue
        old = known.pop(path,None)
        values = (str(path),root,path.name,path.suffix.lower()[1:],st.st_mtime_ns,
                  st.st_size,int(path in focus))
        if old is None:
            db.execute("""insert into docs(path,root,name,ext,stamp,size,priority,state)
                          values(?,?,?,?,?,?,?,'new')""",values)
        elif old['stamp'] != st.st_mtime_ns or old['size'] != st.st_size:
            db.execute('delete from pages where doc=?',(old['id'],))
            db.execute('delete from bookmarks where doc=?',(old['id'],))
            db.execute("""update docs set path=?,root=?,name=?,ext=?,stamp=?,size=?,
                          priority=?,state='new',total=0,protected=0,note='' where id=?""",
                       (*values,old['id']))
        elif old['priority'] != values[-1] or old['root'] != root:
            db.execute('update docs set priority=?,root=? where id=?',(values[-1],root,old['id']))
    db.executemany('delete from archive_rules where path=?',[(p,) for p in archive_cache])
    for path,d in known.items():
        if d['root'] not in cfg['roots'] or Path(d['root']).is_dir():
            db.execute('delete from docs where id=?',(d['id'],))
    db.commit()


def complete(db,did):
    n,todo,ok,failed=db.execute("""select count(*),sum(via='todo'),sum(norm<>''),
            sum(via='failed') from pages where doc=?""",(did,)).fetchone()
    state = 'ocr' if todo else 'partial' if failed else 'ready' if ok else 'empty'
    db.execute("update docs set state=?,total=?,note='' where id=?",(state,n,did))
    db.commit()


def original(doc):
    p = Path(doc['path'])
    if p.is_symlink() or not p.resolve().is_relative_to(Path(doc['root']).resolve()):
        raise ValueError('path outside index')
    st = p.stat()
    if st.st_mtime_ns != doc['stamp'] or st.st_size != doc['size']:
        raise ValueError('file changed')
    return p


def available(path):
    # Cloud files can block a process inside Windows for several minutes.
    # Probe them in an expendable reader before calling native parsers.
    if getattr(path.stat(),'st_file_attributes',0) & 0x400000:
        try:
            probe=subprocess.run([sys.executable,'-c',
                'import sys;open(sys.argv[1],"rb").read(1)',str(path)],timeout=9,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            return probe.returncode==0
        except subprocess.TimeoutExpired:
            return False
    return True


def embedded(db,d,path,pool):
    # Image-only Office documents have no stable relationship between media
    # numbers and printed pages. Each result is labeled as a section.
    budget=256*1024**2
    n=0
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            if not item.filename.startswith(('word/media/','ppt/media/')):
                continue
            if Path(item.filename).suffix.lower()[1:] not in IMAGES:
                continue
            budget-=item.file_size
            if budget<0 or item.file_size>32*1024**2 or n>=250:
                raise ValueError('embedded image limit')
            with pdf.open(stream=z.read(item),filetype=Path(item.filename).suffix[1:]) as im:
                if max(im[0].rect.width,im[0].rect.height)<100:
                    continue
                text,boxes=pool.submit(raster(im[0])).result()
            n+=1
            put(db,d['id'],n,text,'ocr')
            db.commit()


def extract_one(db,d,password=None,pool=None):
    did = d['id']
    p = original(d)
    if d['ext'] == 'pdf' or d['ext'] in IMAGES:
        with pdf.open(p) as source:
            if source.needs_pass:
                if not password or not source.authenticate(password):
                    db.execute("update docs set state='locked',protected=1 where id=?",(did,))
                    db.commit()
                    return False
                db.execute("update docs set protected=1 where id=?",(did,))
            for num,page in enumerate(source,1):
                text = page.get_text('text',flags=0,sort=True).strip()
                bad = text.count('\ufffd') > len(text)*0.18
                if bad:
                    text = ''
                todo = not text or len(normalize(text))<10 and page.get_images()
                put(db,did,num,text,'todo' if todo else 'text')
                if num % 120 == 0:
                    db.commit()
    elif d['ext'] in special.ARCHIVES:
        for num,part in enumerate(special.archive_sections(p,pool),1):
            put(db,did,num,part or '','bundle' if part else 'failed')
            if num%25==0:
                db.commit()
    elif d['ext'] in special.OFFICE and special.is_protected(p):
        buf=special.unlock_office(p,password)
        db.execute('update docs set protected=1 where id=?',(did,))
        if buf is None:
            db.execute("update docs set state='locked' where id=?",(did,))
            db.commit()
            return False
        with buf:
            for num,part in enumerate(special.office_buffer(buf,d['ext']),1):
                put(db,did,num,part.strip(),'text')
    else:
        has_text=False
        for num,part in enumerate(sections(p),1):
            put(db,did,num,part.strip(),'text')
            has_text=has_text or bool(part.strip())
        if not has_text and pool and d['ext'] in ('docx','pptx') and zipfile.is_zipfile(p):
            db.execute('delete from pages where doc=?',(did,))
            db.commit()
            embedded(db,d,p,pool)
    complete(db,did)
    return True


def recognize(db,cfg,docs,password=None):
    exe = cfg.get('ocr') or Path(__file__).with_name('NativeOCR.exe')
    if not Path(exe).is_file():
        return
    workers = max(1,min(int(cfg.get('workers',2)),6))
    pool = Pool(exe,workers)
    secondary = cfg.get('paddle','')
    check = Pool(secondary,1) if cfg.get('second_pass') and Path(secondary).is_file() else None
    try:
        for d in docs:
            did=d['id']
            nums=[r[0] for r in db.execute("select num from pages where doc=? and via='todo' order by num",(did,))]
            if not nums:
                continue
            jobs={}
            def flush():
                for result in wait(jobs,return_when=FIRST_COMPLETED).done:
                    n=jobs.pop(result)
                    try:
                        txt,boxes=result.result()
                        if check and len(normalize(txt))<120:
                            try:
                                more,coords=check.submit(raster(src[n-1],2000)).result()
                                if len(normalize(more))>len(normalize(txt))*1.15+4:
                                    if len(normalize(txt))>=8 and normalize(txt) not in normalize(more):
                                        more+='\n'+txt
                                    txt,boxes=more,coords
                            except Exception:
                                pass  # always retain a successful primary result
                        old=db.execute("select text from pages where doc=? and num=?",(did,n)).fetchone()[0]
                        if old and normalize(old) not in normalize(txt):
                            txt += '\n'+old
                        put(db,did,n,txt,'ocr',boxes)
                    except Exception:
                        db.execute("update pages set via='failed' where doc=? and num=?",(did,n))
                db.commit()
            try:
                with pdf.open(original(d)) as src:
                    if src.needs_pass and (not password or not src.authenticate(password)):
                        db.execute("update docs set state='locked' where id=?",(did,))
                        db.commit()
                        continue
                    for n in nums:
                        while len(jobs)>=workers*2:
                            flush()
                        jobs[pool.submit(raster(src[n-1]))]=n
                    while jobs:
                        flush()
                complete(db,did)
            except Exception as e:
                db.execute("update docs set state='error',note=? where id=?",(type(e).__name__,did))
                db.commit()
    finally:
        pool.close()
        if check:
            check.close()


def scan(folder,task=None):
    task=task or {}
    db=connect(folder,True)
    cfg=config(folder)
    password=task.get('password')
    progress(db,phase='inventory',status='')
    if password:
        d=db.execute("select * from docs where id=? and state='locked'",(task['id'],)).fetchone()
        todo=[] if d is None else [d]
        if d and d['ext']=='pdf' and task.get('batch'):
            todo.extend(row for row in db.execute("select * from docs where state='locked' and ext='pdf'")
                        if row['id']!=d['id'] and Path(row['path']).parent==Path(d['path']).parent)
    else:
        inventory(db,cfg)
        if task.get('retry'):
            db.execute("update docs set state='new' where state in ('error','empty','partial','offline')")
        todo=list(db.execute("select * from docs where state='new' order by priority desc,size"))
    progress(db,phase='text',total=len(todo),done=0)
    success=0
    exe=cfg.get('ocr') or Path(__file__).with_name('NativeOCR.exe')
    pool=Pool(exe,min(2,max(1,int(cfg.get('workers',2))))) if Path(exe).is_file() else None
    for i,d in enumerate(todo):
        try:
            if not available(Path(d['path'])):
                db.execute("update docs set state='offline',note='读取超时' where id=?",(d['id'],))
                db.commit()
                continue
            db.execute('delete from pages where doc=?',(d['id'],))
            db.commit()
            if extract_one(db,d,password,pool):
                success+=1
            elif password and i==0:
                break  # don't apply an incorrect password to the folder
        except Exception as e:
            db.rollback()
            db.execute("update docs set state='error',note=? where id=?",(type(e).__name__,d['id']))
            db.commit()
        if i%10==0:
            progress(db,done=i+1)
    if pool:
        pool.close()
    progress(db,phase='ocr',done=len(todo))
    if password:
        recognize(db,cfg,todo,password)
    else:
        recognize(db,cfg,list(db.execute("select * from docs where state='ocr' order by priority desc,size")))
    status = ('成功打开 '+str(success)+' / '+str(len(todo))+' 份加密文件' if success else '密码未能打开所选文件') if password else ''
    password=None
    task.pop('password',None)
    if cfg.get('semantic') or task.get('vectors'):
        import semantic
        progress(db,phase='vectors')
        try:
            semantic.build(db,cfg.get('gpu',True))
        except Exception as e:
            db.rollback()
            progress(db,vec_state='error')
            status+=' 语义索引未完成，已保留全文检索。'+type(e).__name__
    progress(db,phase='idle',last=int(time.time()),status=status)
    db.close()


if __name__=='__main__':
    scan(Path(sys.argv[1]),json.loads(sys.stdin.buffer.readline() or b'{}'))
