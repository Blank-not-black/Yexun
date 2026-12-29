"""Read unprotected PalmDOC records. No DRM or protected data support."""
import struct
import subprocess
import os
from pathlib import Path


def huff_text(path,offset,count,total,flags):
    """Use calibre's installed HUFF/CDIC decoder for an unprotected book."""
    exe=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Calibre2/calibre-debug.exe'
    if not exe.is_file():
        raise ValueError('Calibre is required for HUFF/CDIC')
    helper="""
import sys,struct
from calibre.ebooks.mobi.huffcdic import HuffReader
p=sys.argv[-5]
first,n,total,flags=map(int,sys.argv[-4:])
with open(p,'rb') as f:
    f.seek(76)
    starts=[struct.unpack('>II',f.read(8))[0] for _ in range(struct.unpack('>H',f.read(2))[0])]
    starts.append(f.seek(0,2))
    def get(i):
        nbytes=starts[i+1]-starts[i]
        if not 0<nbytes<=1048576:raise ValueError()
        f.seek(starts[i])
        return f.read(nbytes)
    if struct.unpack_from('>H',get(0),12)[0]:raise ValueError()
    reader=HuffReader([get(i) for i in range(first,first+n)])
    out=bytearray()
    for i in range(1,total+1):
        data=get(i)
        for _ in range(bin(flags>>1).count('1')):
            k=0
            for v in data[-4:]:
                if v&128:k=0
                k=(k<<7)|(v&127)
            if k<1 or k>len(data):raise ValueError()
            data=data[:-k]
        if flags&1 and data:data=data[:-((data[-1]&3)+1)]
        out.extend(reader.unpack(data))
        if len(out)>67174400:raise ValueError()
    sys.stdout.buffer.write(out)
"""
    return subprocess.run([str(exe),'-c','exec('+repr(helper)+',{})',str(path),*map(str,(offset,count,total,flags))],
        timeout=35,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).stdout


def decompress(data):
    out=bytearray()
    i=0
    while i<len(data):
        tag=data[i]
        i+=1
        if 1<=tag<=8:
            out.extend(data[i:i+tag])
            i+=tag
        elif tag<128:
            out.append(tag)
        elif tag<192:
            value=(tag<<8)+data[i]
            i+=1
            offset=(value>>3)&2047
            if not offset or offset>len(out):
                raise ValueError('bad PalmDOC reference')
            for _ in range((value&7)+3):
                out.append(out[-offset])
        else:
            out.extend((32,tag^128))
        if len(out)>65536:
            raise ValueError('record too large')
    return out


def trim(data,flags):
    for _ in range((flags>>1).bit_count()):
        val=0
        for byte in data[-4:]:
            if byte&128:
                val=0
            val=(val<<7)|(byte&127)
        if val>len(data) or val<1:
            raise ValueError('bad record metadata')
        data=data[:-val]
    if flags&1 and data:
        data=data[:-((data[-1]&3)+1)]
    return data


def read_book(path):
    with path.open('rb') as stream:
        stream.seek(76)
        n=struct.unpack('>H',stream.read(2))[0]
        starts=[struct.unpack('>II',stream.read(8))[0] for _ in range(n)]
        starts.append(path.stat().st_size)
        def record(i):
            size=starts[i+1]-starts[i]
            if not 0<size<=1024*1024:
                raise ValueError('bad record')
            stream.seek(starts[i])
            return stream.read(size)
        header=record(0)
        method,_,length,count,_,protection,_=struct.unpack_from('>HHIHHHH',header)
        if protection or method not in (1,2,17480) or count>=n or length>64*1024**2:
            raise ValueError('unsupported ebook')
        flags=0
        encoding='utf-8'
        if header[16:20]==b'MOBI':
            header_len=struct.unpack_from('>I',header,20)[0]
            if struct.unpack_from('>I',header,28)[0]==1252:
                encoding='cp1252'
            if header_len>=228 and len(header)>=244:
                flags=struct.unpack_from('>H',header,242)[0]
        if method==17480:
            start,size=struct.unpack_from('>II',header,112)
            if not 1<=size<=128 or start+size>n:
                raise ValueError('Invalid HUFF/CDIC table')
            return huff_text(path,start,size,count,flags)[:length].decode(encoding,'replace')
        text=bytearray()
        for index in range(1,count+1):
            part=trim(record(index),flags)
            text.extend(part if method==1 else decompress(part))
            if len(text)>length+65536:
                raise ValueError('ebook too large')
        return text[:length].decode(encoding,'replace')
