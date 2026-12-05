#!/usr/bin/env python3
"""Build responsive overview images, tiny favicon, poster and used SVG icons."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from xml.sax.saxutils import escape
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def main():
    records = []
    source = ROOT / 'static/images/overview.png'
    with Image.open(source) as image:
        for width in [960, 1600, image.width]:
            height = round(image.height * width / image.width)
            output = ROOT / f'static/images/overview-{width}.webp'
            resized = image if width == image.width else image.resize((width, height), Image.Resampling.LANCZOS)
            resized.save(output, quality=90, method=6)
            records.append({'source': source.relative_to(ROOT).as_posix(),
                            'source_sha256': sha256(source.read_bytes()).hexdigest(),
                            'output': output.relative_to(ROOT).as_posix(),
                            'bytes': output.stat().st_size, 'width': width, 'height': height,
                            'sha256': sha256(output.read_bytes()).hexdigest(),
                            'encoding': 'lossy WebP quality 90'})
    source = ROOT / 'static/images/logo.png'
    with Image.open(source) as image:
        # Keep the logo's proportions inside a square transparent favicon.
        image = image.convert('RGBA')
        image.thumbnail((32, 32), Image.Resampling.LANCZOS)
        canvas = Image.new('RGBA', (32, 32))
        canvas.alpha_composite(image, ((32-image.width)//2, (32-image.height)//2))
        canvas.save(ROOT / 'static/images/favicon-32.png', optimize=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-ss', '0.5', '-i', str(ROOT / 'static/videos/teaser.mp4'),
                    '-frames:v', '1', '-vf', 'scale=960:540,setsar=1', '-c:v', 'libwebp',
                    '-quality', '82', '-y', str(ROOT / 'static/previews/teaser.webp')], check=True)
    code = '''const fs=require('fs'),vm=require('vm');
const c={window:{},setTimeout,clearTimeout};vm.createContext(c);
vm.runInContext(fs.readFileSync('static/js/fontawesome.all.min.js','utf8'),c);
let styles=c.window.___FONT_AWESOME___.styles;
console.log(JSON.stringify([['fas','book'],['fas','file-pdf'],['far','images'],['fab','github'],['fab','youtube']].map(([p,n])=>({id:n,data:styles[p][n]}))));'''
    icons = json.loads(subprocess.check_output(['node', '-e', code], cwd=ROOT, text=True))
    license_text = 'Font Awesome Free 5.15.1 by @fontawesome — https://fontawesome.com. Icons licensed CC BY 4.0: https://creativecommons.org/licenses/by/4.0/. Selected paths extracted unchanged from the existing repository bundle; packaged as symbols.'
    svg = '<svg xmlns="http://www.w3.org/2000/svg">\n<metadata>' + escape(license_text) + '</metadata>\n'
    for icon in icons:
        width, height, _, _, path = icon['data']
        paths = path if isinstance(path, list) else [path]
        svg += f'<symbol id="{icon["id"]}" viewBox="0 0 {width} {height}">' + ''.join('<path d="'+escape(p, {'"':'&quot;'})+'"/>' for p in paths) + '</symbol>\n'
    svg += '</svg>\n'
    (ROOT / 'static/images/icons.svg').write_text(svg)
    (ROOT / 'static/images/icons.LICENSE.txt').write_text(license_text + '\n')
    for path in ['static/images/favicon-32.png', 'static/previews/teaser.webp', 'static/images/icons.svg']:
        output = ROOT / path
        records.append({'output': path, 'bytes': output.stat().st_size,
                        'sha256': sha256(output.read_bytes()).hexdigest()})
    (ROOT / 'reports/homepage-image-assets.json').write_text(json.dumps(records, indent=2) + '\n')
    print(json.dumps(records, indent=2))


if __name__ == '__main__':
    main()
