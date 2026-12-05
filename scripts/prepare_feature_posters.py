#!/usr/bin/env python3
"""Extract contain-fit card posters without modifying original demonstrations."""
from fractions import Fraction
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


class Sources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.records = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == 'video' and 'data-autoplay' in data and data.get('id') != 'teaser':
            self.current = {'id': data['id']}
        elif tag == 'source' and self.current is not None:
            self.current['source'] = data.get('data-original-src') or data.get('data-src') or data['src']

    def handle_endtag(self, tag):
        if tag == 'video' and self.current is not None:
            self.records.append(self.current)
            self.current = None


def main():
    parser = Sources()
    parser.feed((ROOT / 'index.html').read_text())
    output = ROOT / 'static/previews/features'
    output.mkdir(parents=True, exist_ok=True)
    records = []
    for item in parser.records:
        source = ROOT / item['source']
        probe = json.loads(subprocess.check_output([
            'ffprobe', '-v', 'error', '-show_streams', '-show_format',
            '-of', 'json', str(source)]))
        stream = next(s for s in probe['streams'] if s['codec_type'] == 'video')
        sar_text = stream.get('sample_aspect_ratio', '1:1')
        sar = Fraction(sar_text.replace(':', '/')) if sar_text not in ('N/A', '0:1') else Fraction(1)
        display_width = stream['width'] * float(sar)
        factor = min(640 / display_width, 360 / stream['height'])
        width, height = round(display_width * factor), round(stream['height'] * factor)
        seek = min(.5, float(probe['format']['duration']) / 2)
        poster = output / (item['id'] + '.webp')
        filters = f'scale={width}:{height},setsar=1,pad=640:360:(ow-iw)/2:(oh-ih)/2:color=0x101820'
        subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-threads', '1',
                        '-ss', str(seek), '-i', str(source), '-frames:v', '1',
                        '-vf', filters, '-c:v', 'libwebp', '-quality', '82',
                        '-y', str(poster)], check=True)
        records.append({'id': item['id'], 'source': source.relative_to(ROOT).as_posix(),
                        'source_sha256': sha256(source.read_bytes()).hexdigest(),
                        'poster': poster.relative_to(ROOT).as_posix(),
                        'poster_sha256': sha256(poster.read_bytes()).hexdigest(),
                        'bytes': poster.stat().st_size, 'timestamp_seconds': seek,
                        'sample_aspect_ratio': str(sar), 'content_size': [width, height],
                        'canvas_size': [640, 360]})
    (ROOT / 'reports/feature-card-posters.json').write_text(json.dumps(records, indent=2) + '\n')
    print(json.dumps({'posters': len(records), 'bytes': sum(r['bytes'] for r in records)}))


if __name__ == '__main__':
    main()
