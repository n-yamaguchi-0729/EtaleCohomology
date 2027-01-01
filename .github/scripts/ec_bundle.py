"""Restore only the exact published Linux bundle. No GitHub credentials are used."""
import hashlib
import http.client
import os
from pathlib import Path
import shutil
import time
import urllib.error
import urllib.request

REPO = 'n-yamaguchi-0729/EtaleCohomology'
SOURCE = '4db3b059a9aecd858f0888156d2d8af5d05c016c'
RELEASE = 'https://github.com/' + REPO + '/releases/download/cache-' + SOURCE + '-linux-x86_64/'
ARCHIVE = 'bd3419528617a6e17150fe9223b46f1f37f33af8500fbf2adee9ad8405969f13'
PARTS = [
    (1992294400, '9c4886b756d23a8248ef121b4f97df23ab4ed16edddcf549ee27ab9bccd100c3'),
    (1992294400, '29eb94b0d9099af51a4e1e714286f0acb7c344d05fdc06181994178d8d052673'),
    (1992294400, '0aa9ac9775030c5e8e78ade5c73c4111e1ea8769da994f99294505eabdd76073'),
    (1258866419, 'b50eda6eaad38f6234a37f84a76fef7856708ac78a40a002231541c3799b1f3e'),
]
BLOCK = 128 * 1024 * 1024


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read_block(url, pos, end, total):
    req = urllib.request.Request(url, headers={
        'Range': f'bytes={pos}-{end}', 'Accept-Encoding': 'identity', 'User-Agent': 'EC-proof-cache'})
    with urllib.request.urlopen(req, timeout=75) as response:
        require(response.status == 206 and response.url.startswith('https://')
                and response.headers.get('Content-Range') == f'bytes {pos}-{end}/{total}',
                'Wrong byte range or asset length')
        data = response.read(end-pos+2)
        if len(data) < end-pos+1:
            raise OSError('Incomplete transfer')
        require(len(data) == end-pos+1, 'Oversized range')
        return data


def restore(directory):
    size = sum(s for s, _ in PARTS)
    require(shutil.disk_usage(directory).free > size + 12 * 1024**3, 'Insufficient disk')
    partial = directory / 'objects.partial'
    whole = hashlib.sha256()
    deadline = time.monotonic()+1800
    with partial.open('xb') as f:
        for idx, (length, checksum) in enumerate(PARTS, 1):
            part = hashlib.sha256()
            url = RELEASE + f'objects.tar.zst.part-{idx:03}'
            for offset in range(0, length, BLOCK):
                end = min(offset+BLOCK, length)-1
                for attempt in range(4):
                    require(time.monotonic() < deadline, 'Download budget exhausted')
                    try:
                        data = read_block(url, offset, end, length)
                        break
                    except (OSError, http.client.HTTPException) as exc:
                        if attempt == 3 or (isinstance(exc, urllib.error.HTTPError)
                                and exc.code not in (408, 429, 500, 502, 503, 504)):
                            raise RuntimeError(f'Asset {idx}, offset {offset} unavailable') from None
                        print('Retrying incomplete range', idx, offset, type(exc).__name__, flush=True)
                        time.sleep(2**attempt)
                f.write(data)
                part.update(data)
                whole.update(data)
                del data
                print('Restored bytes', f.tell(), '/', size, flush=True)
            require(part.hexdigest() == checksum, f'Part {idx} digest mismatch')
        require(f.tell() == size and whole.hexdigest() == ARCHIVE, 'Archive mismatch')
    partial.rename(directory/'objects.tar.zst')


if __name__ == '__main__':
    require(os.environ['GITHUB_REPOSITORY'] == REPO and os.environ['GITHUB_REF'] == 'refs/heads/main'
            and os.environ['RUNNER_ENVIRONMENT'] == 'github-hosted', 'Wrong runner')
    folder = Path(os.environ['RUNNER_TEMP'])/'bundle'
    folder.mkdir()
    restore(folder)
