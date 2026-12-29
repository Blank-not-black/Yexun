"""Specialised formats and conservative, in-memory document archive support."""
import email
import email.policy
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import threading
import zipfile

import olefile
from defusedxml.ElementTree import fromstring

ARCHIVES={'zip','7z','rar','tar','tgz','tbz2','txz'}
MIND={'xmind','mm','mmap','opml','emmx','eddx','drawio','vsdx','hwpx','odg','xps','oxps'}
MAIL={'msg','mht','mhtml'}
OFFICE={'doc','docx','xlsx','xls','pptx','ppt','xlsm','docm','pptm'}
MAX_PACKAGE=128*1024**2
MAX_MEMBER=48*1024**2
MAX_TOTAL=256*1024**2
SUPPORTED=OFFICE|{'txt','md','pdf','rtf','csv','tsv','tex','odt','ods','odp','ofd','html','htm','eml'}
SIDECAR={'png','jpg','jpeg','webp','bmp','gif','svg','tif','tiff','ico','db','ds_store'}
BLOCKED=re.compile(r'(^|[/\\ ._-])(node_modules|site-packages|__pycache__|\.git|src|dist|bin|setup|installer?|game[s]?|unity|steam|build|runtime|venv|github|gradle|android|jdk|sdk)([/\\ ._-]|$)|安装包|游戏|源码|源代码|开发包|脚本|程序包|代码库',re.I)


def names_ok(path,names):
    if BLOCKED.search(path.name) or not 0<len(names)<=600:
        return False
    count=0
    for name in names:
        name=name.replace('\\','/')
        p=PurePosixPath(name)
        if (p.is_absolute() or '..' in p.parts or ':' in name or BLOCKED.search(name)
            or len(name)>400 or '\0' in name or any(c in name for c in '*?[]\n\r')):
            return False
        if name.endswith('/') or p.name in ('.DS_Store','Thumbs.db') or p.name.startswith('._'):
            continue
        ext=p.suffix[1:].lower()
        if ext not in SUPPORTED|SIDECAR:
            return False
        if ext in SUPPORTED and not p.name.startswith('~$'):
            count+=1
    return 0<count<=180


def tar_tool(path,member=None,limit=1024**2):
    # Read to stdout only. No -C, output path, shell, or disk extraction.
    tool=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/tar.exe'
    args=[str(tool),'-tf' if member is None else '-xOf',str(path)]
    if member is not None:
        args.extend(['--',member])
    p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    timer=threading.Timer(12,p.kill)
    timer.start()
    try:
        data=p.stdout.read(limit+1)
        if len(data)>limit:
            raise ValueError('member limit')
        if p.wait(timeout=5):
            raise ValueError('archive not supported')
        return data
    finally:
        timer.cancel()
        if p.poll() is None:
            p.kill()
        p.wait()
        p.stdout.close()


def listing(path):
    if path.stat().st_size>MAX_PACKAGE or BLOCKED.search(path.name):
        raise ValueError('scope')
    ext=path.suffix.lower()[1:]
    if ext=='zip':
        with zipfile.ZipFile(path) as z:
            entries=z.infolist()
            if (sum(i.file_size for i in entries)>MAX_TOTAL or
                    any(i.flag_bits&1 or i.file_size>MAX_MEMBER or
                        ((i.external_attr>>16)&0o170000)==0o120000 for i in entries)):
                raise ValueError('unsafe or encrypted')
            names=[i.filename for i in entries]
    elif ext=='7z':
        from py7zr import SevenZipFile
        with SevenZipFile(path) as z:
            entries=z.list()
            if z.needs_password() or sum(i.uncompressed for i in entries)>MAX_TOTAL or any(
                i.is_symlink or not (i.is_file or i.is_directory) or i.uncompressed>MAX_MEMBER for i in entries):
                raise ValueError('unsafe or encrypted')
            names=[i.filename+('/' if i.is_directory else '') for i in entries]
    elif ext=='rar':
        buf=tar_tool(path)
        try:
            names=buf.decode('utf-8').splitlines()
        except UnicodeDecodeError:
            names=buf.decode('gb18030').splitlines()
    else:
        names=[]
        total=0
        with tarfile.open(path,'r:*') as f:
            for item in f:
                total+=item.size
                if (not (item.isfile() or item.isdir()) or item.size>MAX_MEMBER or
                        total>MAX_TOTAL or len(names)>=600):
                    raise ValueError('unsafe member')
                names.append(item.name+('/' if item.isdir() else ''))
    if len(set(names))!=len(names) or not names_ok(path,names):
        raise ValueError('not a document bundle')
    return [n for n in names if PurePosixPath(n).suffix.lower()[1:] in SUPPORTED
            and not PurePosixPath(n).name.startswith(('~$','._'))]


def bundle_allowed(path):
    try:
        return bool(listing(path))
    except Exception:
        return False


def members(path):
    names=listing(path)
    ext=path.suffix.lower()[1:]
    if ext=='zip':
        with zipfile.ZipFile(path) as z:
            for name in names:
                with z.open(name) as f:
                    yield name,f.read(MAX_MEMBER+1)
    elif ext=='7z':
        from py7zr import SevenZipFile
        from py7zr.io import BytesIOFactory
        factory=BytesIOFactory(MAX_MEMBER)
        with SevenZipFile(path) as z:
            z.extract(targets=names,factory=factory)
        for name in names:
            member=factory.get(name)
            member.seek(0)
            yield name,member.read(MAX_MEMBER+1)
    elif ext=='rar':
        remaining=MAX_TOTAL
        for name in names:
            blob=tar_tool(path,name,min(MAX_MEMBER,remaining))
            remaining-=len(blob)
            yield name,blob
    else:
        with tarfile.open(path,'r:*') as tf:
            for item in tf:
                if item.isfile() and item.name in names:
                    with tf.extractfile(item) as f:
                        yield item.name,f.read(MAX_MEMBER+1)


def office_buffer(buf,ext):
    from extract import chunks,doc_text,ppt_text,xml_parts,xlrd
    if zipfile.is_zipfile(buf):
        buf.seek(0)
        yield from xml_parts(buf)
    elif ext=='xls':
        book=xlrd.open_workbook(file_contents=buf.getvalue(),on_demand=True)
        try:
            for sheet in book.sheets():
                yield from chunks(sheet.name+'\n'+'\n'.join('\t'.join(map(str,sheet.row_values(i))) for i in range(sheet.nrows)))
        finally:
            book.release_resources()
    else:
        buf.seek(0)
        with olefile.OleFileIO(buf) as ole:
            if ole.exists('WordDocument'):
                yield from chunks(doc_text(ole))
            elif ole.exists('PowerPoint Document'):
                yield from chunks('\n'.join(ppt_text(ole.openstream('PowerPoint Document').read())))


def is_protected(path):
    if not olefile.isOleFile(path):
        return False
    import msoffcrypto
    with path.open('rb') as f:
        try:
            return bool(msoffcrypto.OfficeFile(f).is_encrypted())
        except Exception:
            return False


def unlock_office(path,password):
    import msoffcrypto
    if not password:
        return None
    with path.open('rb') as f:
        doc=msoffcrypto.OfficeFile(f)
        dst=io.BytesIO()
        try:
            doc.load_key(password=password)
            doc.decrypt(dst)
        except Exception:
            return None
        dst.seek(0)
        return dst


def parse_member(name,data,pool=None):
    from extract import chunks,decode,html,rtf_to_text,pdf
    ext=PurePosixPath(name).suffix.lower()[1:]
    if ext=='pdf':
        with pdf.open(stream=data,filetype='pdf') as doc:
            if not doc.needs_pass and len(doc)<=2000:
                from recognize import raster
                from collections import deque
                pending=deque()
                def read_page(item):
                    return item if isinstance(item,str) else item.result()[0]
                for page in doc:
                    text=page.get_text('text',flags=0,sort=True)
                    if pool and not text.strip():
                        pending.append(pool.submit(raster(page)))
                    else:
                        pending.append(text)
                    if len(pending)>=4:
                        yield read_page(pending.popleft())
                for item in pending:
                    yield read_page(item)
    elif ext in OFFICE|{'ods','odt','odp','ofd'}:
        yield from office_buffer(io.BytesIO(data),ext)
    elif ext=='eml':
        yield from mail_parts(data)
    else:
        text=decode(data)
        if ext in ('html','htm'):
            text=html(text)
        elif ext=='rtf':
            text=rtf_to_text(text,errors='ignore')
        if '\0' not in text[:2048]:
            yield from chunks(text)


def archive_sections(path,pool=None):
    from extract import chunks
    budget=8_000_000
    for name,raw in members(path):
        if len(raw)>MAX_MEMBER:
            raise ValueError('oversized archive member')
        try:
            for n,part in enumerate(parse_member(name,raw,pool),1):
                if part.strip():
                    budget-=len(part)
                    if budget<0:
                        raise OverflowError('text limit')
                    for fragment in chunks(part.strip()):
                        yield '〔'+name+' · '+str(n)+'〕\n'+fragment
        except OverflowError:
            raise
        except Exception:
            # Keep a trace of the failure without creating fake search hits.
            yield None


def mail_parts(raw):
    from extract import chunks,html
    msg=email.message_from_bytes(raw,policy=email.policy.default)
    body=msg.get_body(preferencelist=('plain','html'))
    text='\n'.join(str(msg.get(k,'')) for k in ('Subject','From','To','Date'))
    if body:
        content=body.get_content()
        text+='\n'+(html(content) if body.get_content_subtype()=='html' else content)
    yield from chunks(text.strip())


def outline(data):
    from extract import html
    if isinstance(data,dict):
        for k,v in data.items():
            if k in ('title','text','plain','name','label','value') and isinstance(v,str):
                yield html(v)
            elif isinstance(v,(dict,list)):
                yield from outline(v)
    elif isinstance(data,list):
        for child in data:
            yield from outline(child)


def read_diagram(data):
    from extract import html
    tree=fromstring(data)
    parts=[]
    for node in tree.iter():
        tag=node.tag.split('}')[-1].lower()
        if tag in ('text','title','t','label','name','p','notes','content','description'):
            parts.append(''.join(node.itertext()))
        for key,value in node.attrib.items():
            if key.split('}')[-1].lower() in ('text','title','plaintext','label','value','unicodestring'):
                parts.append(html(value))
    return '\n'.join(dict.fromkeys(t.strip() for t in parts if t.strip()))


def special_sections(path):
    from extract import chunks,decode,pdf
    ext=path.suffix.lower()[1:]
    if ext in ARCHIVES:
        yield from archive_sections(path)
    elif ext in ('xps','oxps'):
        with pdf.open(stream=path.read_bytes(),filetype='xps') as doc:
            for page in doc:
                yield page.get_text('text',flags=0)
    elif ext=='msg':
        with olefile.OleFileIO(str(path)) as obj:
            lines=[]
            for tag in ('0037','0C1A','0E04','1000'):
                for ending in ('001F','001E'):
                    stream='__substg1.0_'+tag+ending
                    if obj.exists(stream):
                        raw=obj.openstream(stream).read(MAX_MEMBER)
                        lines.append(raw.decode('utf-16le','replace') if ending=='001F' else decode(raw))
                        break
            yield from chunks('\n'.join(lines))
    elif ext in MAIL:
        if path.stat().st_size>MAX_MEMBER:
            raise ValueError('mail too large')
        yield from mail_parts(path.read_bytes())
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            budget=64*1024**2
            for item in z.infolist():
                name=item.filename.lower()
                if not re.fullmatch(r'((.*/)?(content|document|map|page\d+|section\d+)\.xml|content\.json)',name):
                    continue
                budget-=item.file_size
                if budget<0 or item.file_size>24*1024**2:
                    raise ValueError('XML limit')
                data=z.read(item)
                text='\n'.join(outline(json.loads(data))) if name.endswith('.json') else read_diagram(data)
                yield from chunks(text)
    else:
        if path.stat().st_size>24*1024**2:
            raise ValueError('diagram too large')
        yield from chunks(read_diagram(path.read_bytes()))
