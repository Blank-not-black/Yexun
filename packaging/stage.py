"""Build an isolated, offline x64 distribution from checked runtime and wheel files."""
import argparse
import base64
import hashlib
from importlib import metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

TOOLS=Path(__file__).resolve().parent
BASE=TOOLS.parent
sys.path.insert(0,str(BASE))
import semantic

def checked(path,sha):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
        raise ValueError('Unexpected SHA-256: '+path.name)
    return path

def dependencies(dest):
    sources=[]
    for line in (TOOLS/'windows.lock').read_text('utf8').splitlines():
        name,version=line.split('==')
        dist=metadata.distribution(name)
        if dist.version!=version or not dist.files:
            raise ValueError('Check '+name)
        sources.append(f'{line}  https://pypi.org/project/{name}/{version}/#files')
        for item in dist.files:
            path=Path(item)
            if (path.is_absolute() or '..' in path.parts or '__pycache__' in path.parts
                or path.suffix in ('.pyc','.pyo','.pth') or path.name.lower() in
                ('record','direct_url.json','installer','requested','uv_cache.json','cache.json')):
                continue
            if not item.hash or item.hash.mode!='sha256':
                raise ValueError('Missing wheel hash: '+str(path))
            data=dist.locate_file(item).read_bytes()
            actual=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
            if item.hash.value!=actual:
                raise ValueError('Wheel changed: '+str(path))
            target=dest/'packages'/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
    (dest/'DEPENDENCIES.txt').write_text('\n'.join(sources)+'\n',encoding='utf8')

def stage(args):
    dest=args.out.resolve()
    dest.mkdir(parents=True,exist_ok=False)
    runtime=dest/'runtime'
    with zipfile.ZipFile(checked(args.python,'9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38')) as archive:
        archive.extractall(runtime)
    (runtime/'python313._pth').write_text('python313.zip\n.\n..\n..\\packages\n',encoding='ascii')
    for dll in ('msvcp140.dll','msvcp140_1.dll'):
        shutil.copyfile(args.crt/dll,runtime/dll)
    dependencies(dest)
    for name in ['app.py','books.py','catalog.py','extract.py','recognize.py','search.py',
                 'semantic.py','special.py','vault.py','NativeOCR.exe','LICENSE',
                 'THIRD_PARTY_NOTICES.txt','README.md','SECURITY.md','docs/usage.md',
                 'packaging/BGE-LICENSE.txt','packaging/TOKENIZERS-LICENSE.txt',
                 'packaging/COMPONENTS.md','packaging/README.md','packaging/windows.lock']:
        (dest/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(BASE/name,dest/name)
    for p in (BASE/'static').rglob('*'):
        if p.is_file() and p.suffix in ('.html','.css','.js','.svg'):
            target=dest/p.relative_to(BASE)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,target)
    (dest/'model').mkdir()
    for name,digest in semantic.HASHES.items():
        shutil.copyfile(checked(args.model/name,digest),dest/'model'/name)
    semantic.verify_model(dest/'model')
    checked(args.language,'7d544b9bb1d142cfa11f2e5d3cc8abe2e55f8e066c5124e3772675aa236e1278')
    shutil.copyfile(args.language,dest.parent/'ChineseSimplified.isl')
    compiler=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler,'/nologo','/codepage:65001','/target:winexe','/platform:x64','/optimize+',
                    '/r:System.Windows.Forms.dll','/win32icon:'+str(dest.parent/'Yexun.ico'),
                    '/out:'+str(dest/'Yexun.exe'),TOOLS/'Launcher.cs'],check=True)
    print('Staged',sum(p.stat().st_size for p in dest.rglob('*') if p.is_file()),'bytes')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for option in ('out','python','model','crt','language'):
        parser.add_argument('--'+option,type=Path,required=True)
    stage(parser.parse_args())
