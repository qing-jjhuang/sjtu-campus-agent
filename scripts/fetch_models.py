"""Fetch pinned ONNX weights, never executing model repository code."""
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1] / 'runtime' / 'models'
FILES = {
    'bge-small-zh-v1.5': ('75c43b069aac4d136ba6bc1122f995fedcfd2781',
                         '15b717c382bcb518ba457b93ea6850ede7f4f1cd8937454aa06972366cd19bcc',
                         'cdb3043fc938fc918c06e66cf704c2ba58f88747'),
    'bge-reranker-base': ('280bcc27a84e0b898c251e06fddb25171bd9b101',
                          'dd98f3e67837d23210a6b7550c08cced4f61845b940ac45be3565840a10f3244',
                          '48564c5c7d3fa64d85d95e65414a542385f88b0f128fd8d4163fd7a57f2be05c')
}


def verified(path, digest):
    if not path.is_file():
        return False
    if len(digest) == 40:
        # A small non-LFS file is identified by its Git blob hash.
        return hashlib.sha1(f'blob {path.stat().st_size}\0'.encode() + path.read_bytes()).hexdigest() == digest
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() == digest


def fetch(spec):
    name, file, expected = spec
    revision = FILES[name][0]
    out = ROOT / name / Path(file).name
    out.parent.mkdir(parents=True, exist_ok=True)
    if verified(out, expected):
        return True
    tmp = out.with_suffix('.part')
    for attempt in range(8):
        host = 'hf-mirror.com' if attempt % 3 == 2 else 'huggingface.co'
        url = f'https://{host}/Xenova/{name}/resolve/{revision}/{file}'
        offset = tmp.stat().st_size if tmp.exists() else 0
        try:
            headers = {'Range': f'bytes={offset}-'} if offset else {}
            with requests.get(url, headers=headers, stream=True, timeout=(10,40)) as r:
                if r.status_code == 416:
                    tmp.unlink(missing_ok=True)
                    continue
                r.raise_for_status()
                append = r.status_code == 206 and r.headers.get('Content-Range','').startswith(f'bytes {offset}-')
                with tmp.open('ab' if append else 'wb') as f:
                    for chunk in r.iter_content(256*1024):
                        f.write(chunk)
            if verified(tmp,expected):
                tmp.replace(out)
                print(name, file, out.stat().st_size, 'verified', flush=True)
                return True
            tmp.unlink(missing_ok=True)
        except requests.RequestException as err:
            print(name, file, attempt+1, type(err).__name__, getattr(err.response,'status_code',None), flush=True)
    return False


if __name__ == '__main__':
    specs = [(n, f, v[i]) for n,v in FILES.items() for i,f in enumerate(['onnx/model_quantized.onnx','tokenizer.json'],1)]
    with ThreadPoolExecutor(3) as pool:
        if not all(list(pool.map(fetch,specs))):
            sys.exit('Some files unavailable. Rerun this script to retry.')
