"""Download pinned model assets explicitly. The running app never downloads models."""
import hashlib
import urllib.request
from pathlib import Path

from semantic import MODEL, REV, HASHES, verify_model

def main():
    folder=Path(__file__).resolve().parent/'model'
    folder.mkdir(exist_ok=True)
    for name,expected in HASHES.items():
        asset='onnx/'+name if name.endswith('.onnx') else name
        dest=folder/name
        if dest.exists() and hashlib.sha256(dest.read_bytes()).hexdigest()==expected:
            continue
        src='https://huggingface.co/'+MODEL+'/resolve/'+REV+'/'+asset
        with urllib.request.urlopen(src,timeout=120) as response:
            data=response.read(100_000_000)
        if hashlib.sha256(data).hexdigest()!=expected:
            raise RuntimeError('Download did not match the expected model')
        part=folder/(name+'.part')
        part.write_bytes(data)
        part.replace(dest)
    verify_model(folder)
    print('Model ready:',MODEL,REV)

if __name__=='__main__':
    main()
