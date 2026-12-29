"""Integration tests for 0.2. Run under an interactive Windows account for DPAPI."""
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile

from app import Library
from catalog import connect,scan
import semantic
import special
import vault
from search import search


class ExtraTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.folder=self.base/'index'
        self.folder.mkdir()
        self.root=self.base/'docs'
        self.root.mkdir()
        self.cfg=dict(roots=[str(self.root)],archives=True,interval=0)
        (self.folder/'config.json').write_text(json.dumps(self.cfg),'utf8')
        (self.root/'example.md').write_text('数据库事务应当具备原子性与隔离性。计算机网络的分层结构。','utf8')
        (self.root/'other.txt').write_text('清晨去海边散步看日出，傍晚回家做晚饭。','utf8')
        self.db=connect(self.folder,True)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def test_archives(self):
        with zipfile.ZipFile(self.root/'sample.zip','w') as z:
            z.writestr('资料/复习.txt','多线程调度与互斥访问')
        for stem,name in [('traversal','../bad.txt'),('software','d/setup.exe'),('source','a.py'),
                          ('unsafe','c:/test.txt'),('game','game/main.txt'),('nested','more.zip')]:
            with zipfile.ZipFile(self.root/(stem+'.zip'),'w') as z:
                z.writestr('another.md','不可见资料')
                z.writestr(name,'excluded')
        import py7zr
        with py7zr.SevenZipFile(self.root/'中文.7z','w') as z:
            z.writestr('这里是电路笔记'.encode(),'notes.txt')
        scan(self.folder)
        self.assertEqual(search(self.db,dict(q='多线程调度'))['count'],1)
        self.assertEqual(search(self.db,dict(q='电路笔记'))['count'],1)
        self.assertEqual(search(self.db,dict(q='不可见资料'))['count'],0)
        self.assertEqual(search(self.db,dict(ext='zip,7z'))['count'],2)
        self.assertFalse((self.base/'bad.txt').exists())

    def test_drawings(self):
        (self.root/'note.mm').write_text('<map><node TEXT="磁盘调度算法"/></map>','utf8')
        with zipfile.ZipFile(self.root/'flow.vsdx','w') as z:
            z.writestr('visio/pages/page1.xml','<Page><Text>分支预测失败</Text></Page>')
        with zipfile.ZipFile(self.root/'mind.xmind','w') as z:
            z.writestr('content.json',json.dumps([{'rootTopic':{'title':'计算机系统结构'}}]))
        scan(self.folder)
        for q in ['磁盘调度','分支预测','系统结构']:
            self.assertEqual(search(self.db,dict(q=q))['count'],1)
        self.assertEqual(search(self.db,dict(mode='han',q='計算機網絡'))['count'],1)
        self.assertEqual(search(self.db,dict(q='分支预测',excludeMatches=True))['count'],4)

    def test_encrypted_office(self):
        from msoffcrypto.format.ooxml import OOXMLFile
        try:
            from docx import Document
        except ImportError:
            self.skipTest('python-docx required for fixture')
        buf=io.BytesIO()
        doc=Document()
        doc.add_paragraph('独立验证加密文档的提取结果')
        doc.save(buf)
        buf.seek(0)
        with (self.root/'protected.docx').open('wb') as out:
            OOXMLFile(buf).encrypt('fixture-only-pass',out)
        scan(self.folder)
        locked=search(self.db,dict(scope='locked'))['items'][0]
        scan(self.folder,{'id':locked['id'],'password':'incorrect'})
        self.assertEqual(search(self.db,dict(scope='locked'))['count'],1)
        scan(self.folder,{'id':locked['id'],'password':'fixture-only-pass'})
        self.assertEqual(search(self.db,dict(q='独立验证'))['count'],1)

    def test_bookmarks_and_tags(self):
        scan(self.folder)
        service=Library(self.folder)
        try:
            selected=service.dispatch('search',dict(q='数据库'))['items'][0]
            service.dispatch('tags',dict(id=selected['id'],tags=['复习','计网']))
            service.dispatch('bookmark',dict(id=selected['id'],num=1,title='重点'))
            self.assertEqual(service.dispatch('search',dict(tag='复习'))['count'],1)
            self.assertEqual(service.dispatch('library',{})['bookmarks'][0]['title'],'重点')
            (self.root/'example.md').unlink()
            scan(self.folder)
            self.assertFalse(service.dispatch('library',{})['bookmarks'])
        finally:
            service.server.server_close()

    @unittest.skipUnless(os.name=='nt','CurrentUser DPAPI needed')
    def test_vault(self):
        scan(self.folder)
        self.db.close()
        target=self.base/'encrypted'
        vault.migrate(self.folder,target)
        self.assertFalse((target/'config.json').exists())
        self.assertNotIn(str(self.root).encode(),(target/vault.PROFILE).read_bytes())
        self.assertNotIn('数据库事务'.encode(),(target/vault.INDEX).read_bytes())
        db=sqlite3.connect(target/vault.INDEX)
        with self.assertRaises(sqlite3.DatabaseError):
            db.execute('select * from pages').fetchall()
        db.close()
        service=Library(target)
        try:
            service.dispatch('settings',{'history':True})
            service.dispatch('search',{'q':'事务','record':True})
            self.assertEqual(service.dispatch('library',{})['history'][0]['q'],'事务')
        finally:
            service.server.server_close()
        restored=self.base/'restored'
        vault.migrate(target,restored)
        self.db=connect(restored)
        self.assertEqual(search(self.db,dict(q='数据库事务'))['count'],1)
        self.assertEqual(self.db.execute('select count(*) from history').fetchone()[0],1)
        with self.assertRaises(FileExistsError):
            vault.migrate(target,restored)

    @unittest.skipUnless(semantic.available(),'Install model to test semantic retrieval')
    def test_vectors(self):
        scan(self.folder)
        semantic.build(self.db,False)
        result=search(self.db,{'q':'关系型数据库如何保证并发写操作不相互干扰','mode':'semantic'})
        self.assertEqual(result['items'][0]['name'],'example.md')
        self.assertTrue(result['items'][0]['passage'])
        self.assertEqual(search(self.db,dict(q='网络',mode='hybrid',ext='txt'))['count'],1)
        (self.root/'example.md').unlink()
        scan(self.folder)
        semantic.build(self.db,False)
        self.assertEqual(search(self.db,dict(q='网络',mode='semantic'))['count'],1)
        self.assertEqual(semantic.statistics(self.db)['indexed'],1)


if __name__=='__main__':
    unittest.main()
