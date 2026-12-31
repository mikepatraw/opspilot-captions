"""Explicit preparation ONLY after session/audio preflight. Never used by production."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys
import urllib.request
import zipfile

NAME = 'vosk-model-small-en-us-0.15'
URL = 'https://alphacephei.com/vosk/models/' + NAME + '.zip'
SHA = '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498'

def main():
    root = Path(sys.argv[1]); root.mkdir(exist_ok=False)
    archive = root / 'input.zip'
    with urllib.request.urlopen(URL, timeout=60) as response, archive.open('xb') as output:
        total = 0
        while chunk := response.read(1024*1024):
            total += len(chunk)
            if total > 50*1024*1024: raise ValueError('MODEL_SIZE_BOUND')
            output.write(chunk)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA: raise ValueError('MODEL_HASH_STOP')
    with zipfile.ZipFile(archive) as source:
        if sum(x.file_size for x in source.infolist()) > 100*1024*1024: raise ValueError('MODEL_EXPANSION_BOUND')
        for item in source.infolist():
            path = PurePosixPath(item.filename)
            if (path.is_absolute() or '..' in path.parts or not path.parts or
                path.parts[0] != NAME or '\\' in item.filename or ':' in item.filename or
                (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError('MODEL_MEMBER_STOP')
        source.extractall(root)
    print(json.dumps({'gate':'model_identity', 'model':NAME, 'archive_sha256':SHA,
                      'archive_bytes':total, 'provenance':URL, 'license':'Apache-2.0'}))

if __name__ == '__main__': main()
