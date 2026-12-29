"""Read documents without starting any application or extracting ZIP members to disk."""
import email
import email.policy
import os
import re
import struct
import zipfile
from html.parser import HTMLParser
from pathlib import Path

from defusedxml.ElementTree import fromstring
import olefile
import pymupdf as pdf
import xlrd
from special import ARCHIVES, MIND, MAIL, special_sections
from striprtf.striprtf import rtf_to_text

pdf.TOOLS.mupdf_display_errors(False)
pdf.TOOLS.mupdf_display_warnings(False)
BASE = 'pdf md txt doc docx ppt pptx xls xlsx ofd epub azw3 tex docm pptm xlsm rtf odt odp ods mobi fb2 eml wps et dps'.split()
IMAGES = 'jpg jpeg png bmp tif tiff webp'.split()
EXTRA = 'html htm csv tsv log rst mdx json xml py js ts c cpp h java sql css go rs xmind mm'.split()
BASE.extend(sorted(MIND|MAIL|{'html','htm','csv','tsv','opml','org','rst','mdx','azw','prc'}))
EXTRA.extend(sorted(ARCHIVES))
IGNORE = {'.git', 'node_modules', 'venv', 'target', 'dist', 'build', '__pycache__',
          'site-packages', '$recycle.bin', 'system volume information'}


def files(cfg):
    kinds = set(cfg.get('types', BASE)) & set(BASE + IMAGES + EXTRA)
    if cfg.get('archives'):
        kinds.update(ARCHIVES)
    skip = set(map(Path, cfg.get('exclude', [])))
    seen = set()
    for root in map(Path, cfg['roots']):
        if not root.is_dir() or root in skip:
            continue
        for base, dirs, names in os.walk(root):
            b = Path(base)
            dirs[:] = [d for d in dirs if not d.startswith('.') and d.lower() not in IGNORE
                       and b/d not in skip and not (b/d).is_symlink()
                       and not getattr(b/d, 'is_junction', lambda: False)()]
            for name in names:
                p = b/name
                if (p in seen or name.startswith(('~$', '.', '.~')) or p in skip
                        or p.suffix.lower()[1:] not in kinds or p.is_symlink()):
                    continue
                try:
                    st = p.stat()
                    attrs = getattr(st, 'st_file_attributes', 0)
                    if attrs & 0x1000 or attrs & 0x400 and attrs & (0x40000 | 0x400000):
                        continue  # leave cloud placeholders offline
                    if not p.resolve().is_relative_to(root.resolve()):
                        continue
                except OSError:
                    continue
                seen.add(p)
                yield p, str(root), st


def decode(data):
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', 'replace')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return data.decode('gb18030', 'replace')


class HTMLText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hide = 0
        self.out = []

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script'):
            self.hide += 1
        elif tag in ('p','br','tr','div','li','h1','h2','h3'):
            self.out.append('\n')

    def handle_endtag(self, tag):
        if tag in ('style','script'):
            self.hide = max(self.hide-1, 0)

    def handle_data(self, data):
        if not self.hide:
            self.out.append(data)


def html(source):
    parser = HTMLText()
    parser.feed(source)
    return ''.join(parser.out)


def chunks(text):
    # Logical sections for formats without stable physical page numbers.
    while len(text) > 16000:
        end = text.rfind('\n', 9000, 16000) + 1 or 16000
        yield text[:end]
        text = text[end:]
    if text:
        yield text


def xml_parts(path):
    with zipfile.ZipFile(path) as z:
        budget = 180 * 1024**2
        def read(name):
            nonlocal budget
            size = z.getinfo(name).file_size
            budget -= size
            if size > 48 * 1024**2 or budget < 0:
                raise ValueError('XML size limit')
            return z.read(name)
        names = sorted(z.namelist(), key=lambda n: re.sub(r'\d+', lambda m:m[0].zfill(9), n))
        if 'xl/workbook.xml' in names:
            strings = []
            if 'xl/sharedStrings.xml' in names:
                strings = [''.join(n.itertext()) for n in fromstring(read('xl/sharedStrings.xml'))]
            for name in names:
                if re.fullmatch(r'xl/worksheets/sheet\d+.xml', name):
                    lines = []
                    for row in fromstring(read(name)).iterfind('.//{*}row'):
                        line = []
                        for cell in row.findall('{*}c'):
                            v = cell.findtext('{*}v') or cell.findtext('{*}f') or ''.join(cell.itertext())
                            if cell.get('t') == 's' and v.isdecimal() and int(v) < len(strings):
                                v = strings[int(v)]
                            line.append(v)
                        lines.append('\t'.join(line))
                    yield from chunks('\n'.join(lines))
            return
        for name in names:
            if re.fullmatch(r'word/(document|footnotes|endnotes|header\d+|footer\d+)\.xml|ppt/slides/slide\d+\.xml',name):
                tree = fromstring(read(name))
                lines = [''.join(t.text or '' for t in p.iterfind('.//{*}t'))
                         for p in tree.iterfind('.//{*}p')]
                if name.startswith('ppt'):
                    yield '\n'.join(lines)
                else:
                    yield from chunks('\n'.join(lines))
            elif re.fullmatch(r'.*/Pages/Page_\d+/Content\.xml', name, re.I):
                yield '\n'.join(n.text or '' for n in fromstring(read(name)).iterfind('.//{*}TextCode'))
            elif name in ('content.xml', 'content.json'):
                raw = read(name)
                yield from chunks(' '.join(fromstring(raw).itertext()) if name.endswith('xml') else decode(raw))


def doc_text(ole):
    # Word 97–2003 piece table. Use only the main text story.
    data = ole.openstream('WordDocument').read()
    flags = struct.unpack_from('<H', data, 10)[0]
    if flags & 0x100:
        raise ValueError('protected')
    table = ole.openstream('1Table' if flags & 0x200 else '0Table').read()
    offset, count = struct.unpack_from('<II', data, 0x1a2)
    parts = table[offset:offset+count]
    while parts[:1] == b'\x01':
        parts = parts[3+struct.unpack_from('<H', parts, 1)[0]:]
    if parts[:1] != b'\x02':
        raise ValueError('unsupported Word format')
    body = parts[5:]
    n = (struct.unpack_from('<I', parts, 1)[0]-4)//12
    if n < 0 or n > min(500000, len(body)//12):
        raise ValueError('invalid piece table')
    cp = struct.unpack_from('<%dI' % (n+1), body)
    end = struct.unpack_from('<I',data,76)[0]
    out = []
    for i in range(n):
        length = min(end,cp[i+1])-cp[i]
        if length <= 0:
            continue
        pos = struct.unpack_from('<I',body,4*(n+1)+8*i+2)[0]
        if pos & 0x40000000:
            pos = (pos & 0x3fffffff)//2
            out.append(data[pos:pos+length].decode('cp1252','replace'))
        else:
            out.append(data[pos:pos+2*length].decode('utf-16le','replace'))
    return ''.join(out).replace('\r','\n')


def ppt_text(raw, depth=0):
    offset = 0
    while offset+8 <= len(raw) and depth < 24:
        ver, kind, size = struct.unpack_from('<HHI',raw,offset)
        offset += 8
        if offset+size > len(raw):
            break
        atom = raw[offset:offset+size]
        offset += size
        if ver & 15 == 15:
            yield from ppt_text(atom, depth+1)
        elif kind in (4000,4008):
            yield atom.decode('utf-16le' if kind == 4000 else 'cp1252','replace')


def sections(path):
    ext = path.suffix.lower()[1:]
    if ext in ARCHIVES|MIND|MAIL:
        yield from special_sections(path)
    elif ext == 'epub' and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            budget=96*1024**2
            for name in z.namelist():
                if name.lower().endswith(('.html','.xhtml','.htm')):
                    size=z.getinfo(name).file_size
                    budget-=size
                    if budget<0 or size>16*1024**2:
                        raise ValueError('EPUB size limit')
                    yield from chunks(html(decode(z.read(name))).strip())
    elif ext in ('mobi','azw3','azw','prc'):
        from books import read_book
        yield from chunks(html(read_book(path)))
    elif ext in ('epub','fb2'):
        with pdf.open(stream=path.read_bytes(),filetype=ext) as book:
            for p in book:
                yield p.get_text('text',flags=0)
    elif ext in BASE + ['xmind'] and not olefile.isOleFile(path) and zipfile.is_zipfile(path):
        yield from xml_parts(path)
    elif ext in ('xls','et') and olefile.isOleFile(path):
        book = xlrd.open_workbook(str(path), on_demand=True)
        try:
            for tab in book.sheets():
                yield from chunks(tab.name+'\n'+'\n'.join('\t'.join(map(str,tab.row_values(i))) for i in range(tab.nrows)))
        finally:
            book.release_resources()
    elif ext in ('doc','ppt','wps','dps') and olefile.isOleFile(path):
        with olefile.OleFileIO(str(path)) as ole:
            if ole.exists('PowerPoint Document'):
                yield from chunks('\n'.join(ppt_text(ole.openstream('PowerPoint Document').read())))
            else:
                yield from chunks(doc_text(ole))
    else:
        if path.stat().st_size > 32 * 1024**2:
            raise ValueError('plain text too large')
        raw = path.read_bytes()
        text = decode(raw)
        if ext == 'eml':
            msg = email.message_from_bytes(raw, policy=email.policy.default)
            body = msg.get_body(preferencelist=('plain','html'))
            text = str(msg.get('Subject',''))+'\n'
            if body:
                text += html(body.get_content()) if body.get_content_subtype() == 'html' else body.get_content()
        elif text.startswith(r'{\rtf'):
            text = rtf_to_text(text, errors='ignore')
        elif ext in ('html','htm') or '<html' in text[:2000].lower():
            text = html(text)
        elif '\x00' in text[:1024]:
            raise ValueError('binary')
        yield from chunks(text)
