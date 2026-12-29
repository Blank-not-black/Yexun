"""Integration check for an installed app with synthetic files and a disposable profile."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import urllib.request
from urllib.parse import urlsplit

def check(app):
    app=app.resolve()
    exe=app/'Yexun.exe'
    py=app/'runtime/python.exe'
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('PYTHON','YEXUN_'))}
    env['PATH']=os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot']
    with tempfile.TemporaryDirectory(prefix='Yexun QA ') as tmp:
        data=Path(tmp)/'索引'
        docs=Path(tmp)/'课程 讲义'
        docs.mkdir()
        doc=docs/'示例.md'
        doc.write_text('拥塞控制让网络发送速率适应路由器的拥堵程度。',encoding='utf8')
        cmd=[str(py),'-B','-X','utf8',str(app/'app.py'),'--headless','--data',str(data)]
        with subprocess.Popen(cmd,env=env,cwd=tmp,stdout=subprocess.PIPE,encoding='utf8',
                              creationflags=subprocess.CREATE_NO_WINDOW) as p:
            try:
                url=urlsplit(p.stdout.readline().strip())
                assert url.hostname=='127.0.0.1' and len(url.fragment)>30
                origin='http://'+url.netloc
                client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                def call(op,**kwargs):
                    req=urllib.request.Request(origin+'/'+op,json.dumps(kwargs).encode(),
                        {'Origin':origin,'Content-Type':'application/json','X-Key':url.fragment})
                    with client.open(req,timeout=50) as response:
                        return json.load(response)
                assert b'<html' in client.open(origin,timeout=5).read()
                s=call('status')
                assert s['encrypted'] and not s['roots'] and s['picker'] and s['ocr']
                subprocess.run(cmd,cwd=tmp,env=env,check=True,timeout=20,creationflags=subprocess.CREATE_NO_WINDOW)
                call('settings',addRoot=str(docs))
                for _ in range(150):
                    s=call('status')
                    if not s['busy']: break
                    time.sleep(.4)
                assert not s['busy'] and s['stats'].get('ready')==1,s.get('notice')
                assert call('search',mode='full',q='拥塞控制')['count']==1
                assert s['semantic']['indexed']==1,s['semantic']
                assert call('search',mode='semantic',q='传输太快怎么办')['count']==1
                call('quit')
                assert p.wait(timeout=10)==0
            finally:
                if p.poll() is None: p.terminate()
        subprocess.run([exe,'--check',data],check=True,timeout=50,env=env,cwd=tmp,creationflags=subprocess.CREATE_NO_WINDOW)
        assert doc.is_file() and not (data/'config.json').exists()
        print('PASS: first launch, duplicate launch, folder, encryption, text, semantic, exit, launcher')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('directory',type=Path)
    check(cli.parse_args().directory)
