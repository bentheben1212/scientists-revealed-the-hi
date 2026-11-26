#!/usr/bin/env python3
"""What earlier runs of the tested games learned (where their code starts, the render states they met), as the newest published Windows app
ships it in its engine/games folder: python tools/linux/fetch_learned.py <folder>

This repository leaves games/ out (CONTRIBUTING.md), so a PC without a developer's games/ folder takes the published app's: make_app.py then
packs it as it is (--learned <folder>). That folder holds no game's code: make_app.py's bundle_logs made it so before it was published.
The zip is the one the Windows app's updater would take (builder/updater.py): the newest build among the releases, checked against the
SHA-256 GitHub publishes for it. $GITHUB_TOKEN, if set, is sent to GitHub's API only, which then allows more requests (CI shares its address)."""
import json
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'builder'))
import updater  # noqa: E402


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = os.path.abspath(sys.argv[1])
    headers = dict(updater.HEADERS)
    if os.environ.get('GITHUB_TOKEN'):
        headers['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    with urllib.request.urlopen(urllib.request.Request(updater.API, headers=headers), timeout=60) as r:
        release = updater.newest(json.loads(r.read()))
    if not release:
        sys.exit(f'no published app found at {updater.SOURCE}/releases')
    print(f'{release.tag}: {release.url} ({release.size >> 20} MB)', flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = updater.download(release, tmp)  # whole, and its SHA-256 GitHub's, or an UpdateError
        prefix = updater.TOP + '/engine/games/'
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.startswith(prefix) and not n.endswith('/')]
            if not names:
                sys.exit(f'{release.tag} has no {prefix}')
            shutil.rmtree(out, ignore_errors=True)
            for n in names:
                rel = n[len(prefix):]
                if os.path.isabs(rel) or '..' in rel.replace('\\', '/').split('/'):
                    sys.exit(f'{n}: a path outside the folder')
                os.makedirs(os.path.dirname(os.path.join(out, rel)), exist_ok=True)
                with z.open(n) as src, open(os.path.join(out, rel), 'wb') as dst:
                    shutil.copyfileobj(src, dst)
    games = sorted(os.listdir(out))
    print(f'{len(names)} files for {len(games)} games, from {release.tag}, in {out}')


if __name__ == '__main__':
    main()
