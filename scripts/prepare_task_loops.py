#!/usr/bin/env python3
"""Build silent looping task MP4s and posters; preserve original GIFs/videos."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess

from prepare_homepage_videos import ROOT, atoms, probe, sha, video

OUT = ROOT / 'static/previews/task-loops'


def run(args):
    subprocess.run([str(x) for x in args], check=True, cwd=ROOT)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    gifs = json.loads((ROOT / 'static/previews/tasks/sources.json').read_text())['assets']
    manifest = {'policy': 'Silent H264 loops replace silent GIF presentation only. Original GIFs and videos remain unchanged. Integer content fitting error is below 0.1%; canvas stays 16:9. No duration cuts or losslessness claim.', 'assets': []}
    for record in gifs:
        name = record['name']
        source = ROOT / 'static/videos' / (name + '.mp4')
        source_hash = sha(source)
        meta = probe(source)
        stream = video(meta)
        dar = Fraction(stream['display_aspect_ratio'].replace(':', '/'))
        candidates = []
        for width in range(2, 641, 2):
            height = max(2, round(float(Fraction(width, 2) / dar)) * 2)
            error = abs(float(Fraction(width, height) / dar) - 1)
            if height <= 360 and error < .001:
                candidates.append((width * height, width, height, error))
        _, width, height, aspect_error = max(candidates)
        duration = record['output']['duration_ms'] / 1000
        destination = OUT / (name + '.mp4')
        poster = OUT / (name + '.webp')
        vf = f'fps=24,scale={width}:{height}:flags=lanczos,setsar=1,pad=640:360:(ow-iw)/2:(oh-ih)/2:color=black,tpad=stop_mode=clone:stop_duration=0.2'
        command = ['ffmpeg', '-v', 'error', '-y', '-threads', '2', '-i', source.relative_to(ROOT),
                   '-vf', vf, '-t', str(duration), '-an', '-c:v', 'libx264', '-preset', 'slow',
                   '-crf', '28', '-maxrate', '350k', '-bufsize', '700k', '-pix_fmt', 'yuv420p',
                   '-bf', '0', '-g', '24', '-keyint_min', '24', '-sc_threshold', '0',
                   '-movflags', '+faststart', destination.relative_to(ROOT)]
        run(command)
        result = probe(destination)
        output = video(result)
        assert output['width'] == 640 and output['height'] == 360
        assert output['sample_aspect_ratio'] == '1:1' and output['display_aspect_ratio'] == '16:9'
        assert Fraction(output['avg_frame_rate']) == 24
        assert len(result['streams']) == 1 and output['codec_name'] == 'h264'
        assert abs(float(result['format']['duration']) - duration) < 1/24 + .001
        boxes = atoms(destination)
        assert next(b['offset'] for b in boxes if b['type'] == 'moov') < next(b['offset'] for b in boxes if b['type'] == 'mdat')
        run(['ffmpeg', '-v', 'error', '-xerror', '-i', destination, '-f', 'null', '-'])
        run(['ffmpeg', '-v', 'error', '-y', '-ss', '0.5', '-i', destination, '-frames:v', '1', '-c:v', 'libwebp', '-quality', '65', poster])
        assert source_hash == sha(source)
        result['format']['filename'] = str(destination.relative_to(ROOT))
        manifest['assets'].append({'name': name, 'source': str(source.relative_to(ROOT)),
            'source_sha256': source_hash, 'gif_path': record['output']['path'],
            'gif_sha256': record['output']['sha256'], 'gif_bytes': record['output']['bytes'],
            'gif_duration_seconds': duration, 'content_size': [width, height],
            'content_aspect_relative_error': aspect_error,
            'path': str(destination.relative_to(ROOT)), 'bytes': destination.stat().st_size,
            'sha256': sha(destination), 'poster': str(poster.relative_to(ROOT)),
            'poster_bytes': poster.stat().st_size, 'metadata': result,
            'command': [str(x) for x in command], 'full_decode_passed': True})
    (OUT / 'sources.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({a['name']: a['bytes'] for a in manifest['assets']}))


if __name__ == '__main__':
    main()
