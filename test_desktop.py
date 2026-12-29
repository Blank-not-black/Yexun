"""First run and desktop integration. All files are temporary."""
from pathlib import Path
import tempfile
import time
import unittest
import app
import vault


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name)
        self.data=base/'加密库'
        self.docs=base/'笔记 与讲义'
        self.docs.mkdir()
        app.initialize(self.data,[])

    def test_guards(self):
        for value in ('','.',self.data,self.data.parent,Path.home(),self.docs.anchor):
            with self.subTest(value=value),self.assertRaises(ValueError):
                app.check_root(value,self.data)
        child=self.docs/'child'
        child.mkdir()
        for path,other in [(child,self.docs),(self.docs,child),(child,child)]:
            with self.assertRaises(ValueError):
                app.check_root(path,self.data,[other])

    def test_keep_profile(self):
        previous=(self.data/vault.PROFILE).read_bytes()
        with self.assertRaises(FileExistsError):
            app.initialize(self.data,[str(self.docs)])
        self.assertEqual(previous,(self.data/vault.PROFILE).read_bytes())

    def test_first_folder(self):
        (self.docs/'网络.md').write_text('拥塞控制与窗口调节',encoding='utf8')
        lib=app.Library(self.data)
        self.addCleanup(lib.server.server_close)
        self.assertEqual(lib.dispatch('status',{})['roots'],[])
        lib.dispatch('settings',{'addRoot':str(self.docs)})
        end=time.monotonic()+75
        while lib.busy and time.monotonic()<end:
            time.sleep(.1)
        self.assertFalse(lib.busy)
        self.assertEqual(app.config(self.data)['roots'],[str(self.docs)])
        self.assertEqual(lib.dispatch('search',{'q':'窗口调节'})['count'],1)
        self.assertEqual(vault.verify(self.data)[0],1)
        self.assertFalse((self.data/'config.json').exists())
