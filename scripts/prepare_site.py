#!/usr/bin/env python3
"""Assemble the unchanged project homepage and current documentation for Pages.
Animation playback files use immutable URLs in the public documentation repo so
that the complete site remains under the GitHub Pages published-size limit.
Original sources and the 1080p main video are never recompressed by deployment.
"""
import argparse
import concurrent.futures
import hashlib
import html
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import urllib.parse
import urllib.request
import time


RAW = 'https://raw.githubusercontent.com/UnrealZoo/unrealzoo-docs/'
URL_ATTRIBUTE = re.compile(r'''(\b(?:src|href|poster)\s*=\s*["'])([^"']+)(["'])''', re.I)


def validate_commit(value):
    if not re.fullmatch(r'[0-9a-f]{40}', value):
        raise ValueError('Expected a complete source commit SHA')


def sync_required(current, docs_commit, website_commit, force=False):
    return force or current.get('docs_commit') != docs_commit or current.get('website_commit') != website_commit


def prepare(website, docs, output, docs_commit, website_commit, max_bytes=950_000_000, verify_remote=False):
    validate_commit(docs_commit)
    validate_commit(website_commit)
    website, docs, output = Path(website).resolve(), Path(docs).resolve(), Path(output).resolve()
    if output.exists():
        raise FileExistsError('Refusing to overwrite an existing publication directory')
    if not (website / 'index.html').is_file() or not (docs / 'index.html').is_file():
        raise ValueError('Both homepage and built documentation are required')
    for source in [website / 'static', docs]:
        if any(p.is_symlink() for p in source.rglob('*')):
            raise ValueError('Symlinks are not allowed in a Pages artifact')
    output.mkdir(parents=True)
    for name in ['index.html', 'CNAME', 'robots.txt', 'favicon.ico']:
        if (website / name).is_file():
            shutil.copy2(website / name, output / name)
    shutil.copytree(website / 'static', output / 'static')
    shutil.copytree(docs, output / 'doc')
    # Keep offline generator inputs and retired widgets in Git, not in Pages.
    # Check only files that will actually ship; retired bundles may reference one another.
    retired_paths = [
        'static/js/fontawesome.all.min.js', 'static/images/logo.png',
        'static/js/bulma-carousel.js', 'static/js/bulma-carousel.min.js',
        'static/js/bulma-slider.js', 'static/js/bulma-slider.min.js',
        'static/css/bulma-carousel.min.css', 'static/css/bulma-slider.min.css',
        'static/css/fontawesome.all.min.css', 'static/css/bulma.css.map.txt',
    ]
    retired = {output / name for name in retired_paths if (output / name).is_file()}
    for page in output.rglob('*'):
        if page not in retired and page.suffix in {'.html', '.js', '.css'}:
            text = page.read_text(errors='replace')
            for asset in retired:
                if asset.name in text:
                    raise ValueError('Retired asset is still referenced: ' + str(page.relative_to(output)))
    excluded_unused_runtime = [name for name in retired_paths if output / name in retired]
    for asset in retired:
        asset.unlink()
    (output / '.nojekyll').touch()
    external = {}
    for path in sorted((output / 'doc/notion/assets/web-video').glob('*.mp4')):
        key = path.relative_to(output / 'doc').as_posix()
        source_path = 'docs/en/' + key
        external[key] = {'path': key, 'url': RAW + docs_commit + '/' + urllib.parse.quote(source_path), 'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    referenced = set()
    for page in (output / 'doc').rglob('*.html'):
        parent = page.relative_to(output / 'doc').parent.as_posix()
        def replace(match):
            parsed = urllib.parse.urlsplit(html.unescape(match[2]))
            if parsed.scheme or parsed.netloc:
                return match[0]
            path = urllib.parse.unquote(parsed.path)
            if path.startswith('/doc/'):
                normalized = posixpath.normpath(path[len('/doc/'):])
            elif path.startswith('/'):
                return match[0]
            else:
                normalized = posixpath.normpath(posixpath.join(parent, path))
            if normalized not in external:
                return match[0]
            referenced.add(normalized)
            url = external[normalized]['url']
            if parsed.query:
                url += '?' + parsed.query
            if parsed.fragment:
                url += '#' + parsed.fragment
            return match[1] + html.escape(url, quote=True) + match[3]
        page.write_text(URL_ATTRIBUTE.sub(replace, page.read_text()))
    if referenced != set(external):
        raise ValueError('Cannot externalize unreferenced animation media')
    def check_remote(item):
        request = urllib.request.Request(item['url'], method='HEAD')
        with urllib.request.urlopen(request, timeout=45) as response:
            length = response.headers.get('Content-Length')
            if response.status != 200 or (length and int(length) != item['bytes']):
                raise ValueError('Immutable remote media not available: ' + item['path'])
    if verify_remote:
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(check_remote, external.values()))
    for key in external:
        (output / 'doc' / key).unlink()
    info = {'docs_repository': 'UnrealZoo/unrealzoo-docs', 'docs_commit': docs_commit, 'website_commit': website_commit, 'external_media': list(external.values()), 'excluded_unused_runtime': excluded_unused_runtime}
    (output / 'doc/build-info.json').write_text(json.dumps(info, indent=2) + '\n')
    size = sum(path.stat().st_size for path in output.rglob('*') if path.is_file())
    if size > max_bytes:
        raise ValueError(f'Publication size {size} exceeds safe budget {max_bytes}; refusing deployment')
    return {'published_bytes': size, 'externalized_count': len(external), 'docs_commit': docs_commit, 'website_commit': website_commit}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['check', 'build'])
    parser.add_argument('--docs-commit', required=True)
    parser.add_argument('--website-commit', required=True)
    parser.add_argument('--website', type=Path)
    parser.add_argument('--docs', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--verify-remote', action='store_true')
    args = parser.parse_args()
    validate_commit(args.docs_commit)
    validate_commit(args.website_commit)
    if args.mode == 'check':
        try:
            url = 'https://unrealzoo.site/doc/build-info.json?revision_check=' + str(time.time_ns())
            with urllib.request.urlopen(url, timeout=25) as response:
                current = json.load(response)
            if not isinstance(current, dict):
                current = {}
        except (OSError, ValueError):
            current = {}
        changed = sync_required(current, args.docs_commit, args.website_commit, args.force)
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as stream:
                stream.write('changed=' + str(changed).lower() + '\n' + 'docs_commit=' + args.docs_commit + '\n')
        print(json.dumps({'changed': changed, 'docs_commit': args.docs_commit}))
    else:
        if not all([args.website, args.docs, args.output]):
            parser.error('Build mode requires --website, --docs and --output')
        print(json.dumps(prepare(args.website, args.docs, args.output, args.docs_commit, args.website_commit, verify_remote=args.verify_remote), indent=2))


if __name__ == '__main__':
    main()
