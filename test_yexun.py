"""Offline tests. All documents are generated in a disposable directory."""
import csv
import http.client
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
import zipfile

from app import Library,export_csv,page_image
from catalog import connect,scan,pdf
from search import search,detail


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.root=self.base/'docs'
        self.root.mkdir()
        self.path=self.root/'=raw.md'
        self.path.write_text('计算 机\n网络\n关键信息 TCP 快速查找','utf8')
        self.hidden=self.root/'skip'
        self.hidden.mkdir()
        (self.hidden/'bad.txt').write_text('hidden text','utf8')
        (self.root/'~$temp.docx').write_text('temp','utf8')
        (self.base/'config.json').write_text(json.dumps(dict(roots=[str(self.root)],
          exclude=[str(self.hidden)],interval=0,priority=[],workers=1)),'utf8')
        self.db=connect(self.base,True)
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def lookup(self,q,**opts):
        return search(self.db,dict(q=q,**opts))
    def test_modes_and_updates(self):
        scan(self.base)
        self.assertEqual(self.lookup('')['count'],1)
        for q,m in [('计 算机网络','body'),('TCP','body'),('算机','body'),('TCP -UDP','boolean'),
                    ('udp | TCP 网络','boolean'),('T.P','regex'),('计算机网路','fuzzy'),('raw','name')]:
            self.assertEqual(self.lookup(q,mode=m)['count'],1,(q,m))
        self.assertEqual(self.lookup('TCP -网络',mode='boolean')['count'],0)
        self.assertEqual(self.lookup('raw',mode='body')['count'],0)
        self.assertEqual(self.lookup('TCP',ext='pdf')['count'],0)
        with self.assertRaises(ValueError):
            self.lookup('[',mode='regex')
        data=self.lookup('计算机网络')['items'][0]
        self.assertTrue(data['marks'])
        self.assertEqual(list(csv.reader(io.StringIO(export_csv(self.db,{}).decode('utf-8-sig'))))[1][0],"'=raw.md")
        self.path.write_text('Replacement word','utf8')
        scan(self.base)
        self.assertEqual(self.lookup('计算机网络')['count'],0)
        self.assertEqual(self.lookup('replacement')['count'],1)
        self.path.unlink()
        scan(self.base)
        self.assertEqual(self.lookup('')['count'],0)
        self.db.execute("insert into ft(ft,rank) values('integrity-check',1)")
    def sample(self,filename,passwd=''):
        with pdf.open() as doc:
            for text in ['chapter one','network test']:
                page=doc.new_page()
                page.insert_text((70,90),text,fontsize=24)
            args=dict(encryption=pdf.PDF_ENCRYPT_AES_256,owner_pw='sample-owner',user_pw=passwd) if passwd else {}
            doc.save(self.root/filename,**args)
    def test_locked_and_preview(self):
        self.sample('sample.pdf')
        for i in ('a','b'):
            self.sample(i+'.pdf','demo-12')
        scan(self.base)
        hit=self.lookup('network',mode='body')['items'][0]
        self.assertEqual(hit['num'],2)
        self.assertTrue(page_image(hit,2).startswith(b'\xff\xd8'))
        d=self.lookup('',scope='locked')
        self.assertEqual(d['count'],2)
        did=d['items'][0]['id']
        scan(self.base,dict(id=did,password='bad',batch=True))
        self.assertEqual(self.lookup('',scope='locked')['count'],2)
        scan(self.base,dict(id=did,password='demo-12',batch=True))
        scan(self.base)
        self.assertEqual(self.lookup('network',mode='body')['count'],3)
        self.assertIn('network',detail(self.db,dict(id=did,num=2))['text'])
        for file in self.base.glob('catalog.db*'):
            self.assertNotIn(b'demo-12',file.read_bytes())
    def test_office(self):
        with zipfile.ZipFile(self.root/'f.docx','w') as z:
            z.writestr('word/document.xml','<root><p><r><t>局域</t></r><r><t>网络</t></r></p></root>')
        scan(self.base)
        self.assertEqual(self.lookup('局域网络')['count'],1)
    def test_service(self):
        scan(self.base)
        lib=Library(self.base)
        thread=threading.Thread(target=lib.server.serve_forever,daemon=True)
        thread.start()
        def request(origin,key,host):
            client=http.client.HTTPConnection('127.0.0.1',lib.server.server_port,timeout=3)
            client.request('POST','/search',b'{}',{'Host':host,'Origin':origin,'X-Key':key})
            r=client.getresponse()
            r.read()
            client.close()
            return r.status
        try:
            origin='http://'+lib.host
            self.assertEqual(request(origin,'',lib.host),403)
            self.assertEqual(request('https://example.org',lib.token,lib.host),403)
            self.assertEqual(request(origin,lib.token,'example.org'),403)
            self.assertEqual(request(origin,lib.token,lib.host),200)
        finally:
            lib.server.shutdown()
            lib.server.server_close()
    @unittest.skipUnless(Path(__file__).with_name('NativeOCR.exe').is_file(),'Windows OCR required')
    def test_scanned(self):
        with pdf.open() as text, pdf.open() as scanned:
            p=text.new_page()
            p.insert_text((50,110),'NETWORK SEARCH 2026',fontsize=34)
            image=p.get_pixmap(matrix=pdf.Matrix(2,2)).tobytes('png')
            s=scanned.new_page()
            s.insert_image(s.rect,stream=image)
            scanned.save(self.root/'scan.pdf')
        scan(self.base)
        result=self.lookup('2026',mode='body')
        self.assertEqual(result['count'],1)
        item=result['items'][0]
        self.assertTrue(detail(self.db,dict(id=item['id'],num=1,q='2026'))['rects'])


if __name__=='__main__':
    unittest.main()
