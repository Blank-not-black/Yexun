"""Windows DPAPI (CurrentUser) protects the SQLCipher key and index settings."""
import ctypes
from ctypes import wintypes
from contextlib import closing
import json
import os
from pathlib import Path
import secrets
import sqlite3

PROFILE = 'profile.dpapi'
INDEX = 'catalog.db'


class Blob(ctypes.Structure):
    _fields_ = [('length',wintypes.DWORD),('data',ctypes.c_void_p)]


def protect(data, decrypt=False):
    if os.name != 'nt':
        raise OSError('Windows DPAPI is required for this profile')
    raw = ctypes.create_string_buffer(data)
    src = Blob(len(data),ctypes.addressof(raw))
    dst = Blob()
    dll = ctypes.WinDLL('crypt32',use_last_error=True)
    fn = dll.CryptUnprotectData if decrypt else dll.CryptProtectData
    fn.argtypes = [ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,
                   ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(dst.data,dst.length)
    finally:
        ctypes.memset(dst.data,0,dst.length)
        free = ctypes.WinDLL('kernel32').LocalFree
        free.argtypes=[ctypes.c_void_p]
        free.restype=ctypes.c_void_p
        free(dst.data)


def profile(folder):
    blob=(Path(folder)/PROFILE).read_bytes()
    result=json.loads(protect(blob,True))
    if result.get('version')!=1 or len(bytes.fromhex(result['key']))!=32:
        raise ValueError('Invalid profile')
    return result


def write_profile(folder,settings,*,create=False):
    folder=Path(folder)
    dest=folder/PROFILE
    if create:
        if dest.exists() or (folder/INDEX).exists():
            raise FileExistsError('目标已有索引或密钥')
        obj={'version':1,'key':secrets.token_hex(32)}
    else:
        obj=profile(folder)
    obj['config']=settings
    temp=dest.with_suffix('.tmp-'+secrets.token_hex(6))
    payload=protect(json.dumps(obj,ensure_ascii=False).encode())
    with temp.open('xb') as out:
        out.write(payload)
        out.flush()
        os.fsync(out.fileno())
    if json.loads(protect(temp.read_bytes(),True))!=obj:
        raise RuntimeError('配置复核失败')
    os.replace(temp,dest)


def keytext(obj):
    return "x'"+bytes.fromhex(obj['key']).hex()+"'"


def driver():
    from sqlcipher3 import dbapi2 as sql
    return sql


def open_index(folder,init=False):
    folder=Path(folder)
    path=folder/INDEX
    if not init and not path.exists():
        raise FileNotFoundError(path)
    if (folder/PROFILE).exists():
        sql=driver()
        secret=keytext(profile(folder))
        db=sql.connect(str(path),timeout=25)
        try:
            db.set_key(secret)
            if not db.execute('pragma cipher_version').fetchone():
                raise RuntimeError('SQLCipher unavailable')
            db.execute('select count(*) from sqlite_master').fetchone()
        except Exception:
            db.close()
            raise
    else:
        if not (folder/'config.json').is_file():
            raise FileNotFoundError('缺少配置。不会自动创建明文索引')
        sql=sqlite3
        db=sql.connect(path,timeout=25)
    db.row_factory=sql.Row
    db.execute('pragma temp_store=memory')
    return db


def counts(db):
    return tuple(db.execute('select count(*),sum(star),sum(priority),sum(total) from docs').fetchone())+tuple(
        db.execute('select count(*),sum(length(norm)),sum(length(boxes)) from pages').fetchone())


def verify(folder):
    with closing(open_index(folder)) as db:
        if not (Path(folder)/PROFILE).exists():
            raise ValueError('Expected encrypted index')
        if list(db.execute('pragma cipher_integrity_check')):
            raise ValueError('SQLCipher integrity check failed')
        if db.execute('pragma integrity_check').fetchone()[0]!='ok' or db.execute('pragma foreign_key_check').fetchone():
            raise ValueError('Database integrity check failed')
        db.execute("insert into ft(ft,rank) values('integrity-check',1)")
        db.commit()
        return counts(db)


def migrate(source,target):
    """Fail closed. The input is never modified. Switch to target only after verification."""
    source,target=Path(source).resolve(),Path(target).resolve()
    if source==target or not (source/INDEX).is_file():
        raise ValueError('需要独立目标目录和现有源索引')
    if target.exists() and any(target.iterdir()):
        raise FileExistsError('目标目录必须为空')
    target.mkdir(parents=True,exist_ok=True)
    secure=(source/PROFILE).exists()
    settings=profile(source)['config'] if secure else json.loads((source/'config.json').read_text('utf-8-sig'))
    write_profile(target,settings,create=True)
    sql=driver()
    with closing(sql.connect(str(source/INDEX),timeout=20)) as db:
        if secure:
            db.set_key(keytext(profile(source)))
        db.execute('pragma temp_store=memory')
        db.execute('ATTACH DATABASE ? AS safe KEY ?', (str(target/INDEX),keytext(profile(target))))
        db.execute('begin immediate')
        before=counts(db)
        db.execute("select sqlcipher_export('safe')").fetchone()
        db.commit()
        db.execute('detach database safe')
    if verify(target)!=before:
        raise RuntimeError('迁移前后统计不一致')
    return before
