#!/usr/bin/env python3
"""Keep changed homepage CSS/JS cache keys aligned with their contents."""
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def main():
    page = ROOT / 'index.html'
    text = page.read_text()
    for name in ['static/css/index.css', 'static/css/homepage-updates.css', 'static/js/index.js']:
        version = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:12]
        pattern = re.escape('./' + name) + r'(?:\?v=[a-f0-9]+)?'
        text, count = re.subn(pattern, './' + name + '?v=' + version, text)
        if count != 1:
            raise ValueError(f'Expected one homepage reference to {name}, found {count}')
    page.write_text(text)


if __name__ == '__main__':
    main()
