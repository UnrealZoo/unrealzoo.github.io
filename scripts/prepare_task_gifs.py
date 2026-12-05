#!/usr/bin/env python3
"""Create full-duration task GIFs; originals are read-only.

Run with Python + ffmpeg/ffprobe; Pillow is required for full-frame verification.
Gifsicle is needed for dense clips exceeding the size cap; set GIFSICLE to its path.
Source display proportions, including non-square sample aspect ratios, are
converted to square pixels before fitting inside the shared 16:9 canvas.
GIF is lossy: reduced spatial/temporal resolution and indexed color, no audio.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path
import struct
import subprocess
import tempfile
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'static/previews/tasks'
NAMES = ('navigation', 'tracking', 'cooperation')


def run(args):
    return subprocess.check_output(args, text=True)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def probe(path):
    return json.loads(run(['ffprobe', '-v', 'error', '-show_streams',
                           '-show_format', '-of', 'json', str(path)]))


def delay_offsets(data):
    """Walk GIF blocks, not byte-pattern matches inside compressed image data."""
    assert data[:6] in (b'GIF87a', b'GIF89a')
    pos = 13
    if data[10] & 128:
        pos += 3 * (2 ** ((data[10] & 7) + 1))
    offsets = []
    while pos < len(data):
        marker = data[pos]
        pos += 1
        if marker == 0x3b:
            break
        if marker == 0x21:
            label = data[pos]
            pos += 1
            if label == 0xf9:
                assert data[pos] == 4
                offsets.append(pos + 2)
        elif marker == 0x2c:
            packed = data[pos + 8]
            pos += 9
            if packed & 128:
                pos += 3 * (2 ** ((packed & 7) + 1))
            pos += 1  # LZW minimum code size
        else:
            raise ValueError(f'Unknown GIF block at {pos - 1}')
        while data[pos]:
            pos += data[pos] + 1
        pos += 1
    return offsets


def correct_final_delay(path, duration):
    """Change only final GCE delay: no re-quantization or discarded last frame."""
    data = bytearray(path.read_bytes())
    offsets = delay_offsets(data)
    target_cs = int((Decimal(str(duration)) * 100).quantize(
        Decimal('1'), rounding=ROUND_HALF_UP))
    prior_cs = sum(struct.unpack_from('<H', data, off)[0] for off in offsets[:-1])
    final_cs = target_cs - prior_cs
    if not 2 <= final_cs <= 65535:
        raise ValueError(f'Unsafe final frame delay: {final_cs}cs')
    struct.pack_into('<H', data, offsets[-1], final_cs)
    path.write_bytes(data)
    return final_cs * 10


def verify(path, source_duration):
    from PIL import Image
    durations = []
    with Image.open(path) as image:
        assert image.format == 'GIF' and image.info.get('loop') == 0
        size = image.size
        for index in range(getattr(image, 'n_frames', 1)):
            image.seek(index)
            image.load()  # Decode every frame, including delta-frame composition.
            image.convert('RGB').tobytes()
            durations.append(image.info['duration'])
    duration_ms = sum(durations)
    assert abs(duration_ms - source_duration * 1000) <= 20
    assert len(durations) > 1 and min(durations) >= 20
    return {'width': size[0], 'height': size[1], 'frames': len(durations),
            'duration_ms': duration_ms, 'final_frame_delay_ms': durations[-1],
            'minimum_frame_delay_ms': min(durations), 'loop': 0,
            'all_frames_decoded_with_pillow': True,
            'duration_error_ms': round(duration_ms - source_duration * 1000, 6)}


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    # Temporary palettes/candidates never enter the published site.
    scratch = Path(os.environ.get('TMPDIR', str(Path.home() / '.hermes/cache/scratch')))
    scratch.mkdir(parents=True, exist_ok=True)
    records = []
    with tempfile.TemporaryDirectory(prefix='task-gifs-', dir=scratch) as tmp:
        tmp = Path(tmp)
        for name in NAMES:
            source = ROOT / f'static/videos/{name}.mp4'
            source_hash = sha256(source)
            info = probe(source)
            stream = next(s for s in info['streams'] if s['codec_type'] == 'video')
            duration = float(info['format']['duration'])
            attempts = []
            for width, height, colors, dither, bayer_scale in [
                (384, 216, 128, 'bayer', 3),
                (384, 216, 96, 'bayer', 3),
                (384, 216, 64, 'bayer', 5),
                (384, 216, 64, 'none', 5),
                (384, 216, 32, 'none', 5),
            ]:
                # Match the source's displayed proportions, including anamorphic SAR.
                sar_text = stream.get('sample_aspect_ratio', '1:1')
                sar = Fraction(sar_text.replace(':', '/')) if sar_text not in ('N/A', '0:1') else Fraction(1)
                display_width = stream['width'] * float(sar)
                scale = min(width / display_width, height / stream['height'])
                content_width = round(display_width * scale)
                content_height = round(stream['height'] * scale)
                filters = (f'fps=12,scale={content_width}:{content_height}:flags=lanczos,'
                           f'setsar=1,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black')
                palette = tmp / f'{name}-palette.png'
                candidate = tmp / f'{name}.gif'
                palette_cmd = ['ffmpeg', '-v', 'error', '-y', '-threads', '1', '-i', str(source),
                               '-vf', filters + f',palettegen=max_colors={colors}:stats_mode=diff',
                               '-frames:v', '1', '-threads', '1', str(palette)]
                gif_cmd = ['ffmpeg', '-v', 'error', '-y', '-threads', '1', '-i', str(source),
                           '-i', str(palette), '-filter_complex_threads', '1', '-filter_complex',
                           f'[0:v]{filters}[v];[v][1:v]paletteuse=dither={dither}:bayer_scale={bayer_scale}:diff_mode=rectangle',
                           '-an', '-loop', '0', '-gifflags', '+transdiff', '-threads', '1', str(candidate)]
                run(palette_cmd)
                run(gif_cmd)
                correct_final_delay(candidate, duration)
                measurements = verify(candidate, duration)
                attempts.append({'width': width, 'height': height, 'colors': colors,
                                 'dither': dither, 'bayer_scale': bayer_scale,
                                 'bytes': candidate.stat().st_size})
                if candidate.stat().st_size < 2_000_000:
                    break
            optimizer = None
            if candidate.stat().st_size > 3_000_000:
                gifsicle = os.environ.get('GIFSICLE') or shutil.which('gifsicle')
                if not gifsicle:
                    raise RuntimeError('Install gifsicle or set GIFSICLE for this dense clip')
                optimized = tmp / f'{name}-optimized.gif'
                for loss in (80, 200, 300, 400):
                    command = [gifsicle, '-O3', f'--lossy={loss}', str(candidate),
                               '-o', str(optimized)]
                    run(command)
                    attempts.append({'optimizer': 'gifsicle', 'lossy': loss,
                                     'bytes': optimized.stat().st_size})
                    if optimized.stat().st_size <= 3_000_000:
                        break
                candidate = optimized
                correct_final_delay(candidate, duration)
                measurements = verify(candidate, duration)
                optimizer = {'command': command, 'lossy': loss,
                             'version': run([gifsicle, '--version']).splitlines()[0]}
            assert candidate.stat().st_size <= 3_000_000, attempts
            output = OUTPUT / f'{name}.gif'
            output.write_bytes(candidate.read_bytes())
            assert sha256(source) == source_hash, 'Original changed during processing'
            records.append({
                'name': name,
                'source': {'path': str(source.relative_to(ROOT)), 'bytes': source.stat().st_size,
                           'sha256': source_hash, 'duration_seconds': duration,
                           'video_duration_seconds': float(stream['duration']),
                           'width': stream['width'], 'height': stream['height'],
                           'sample_aspect_ratio_metadata': stream.get('sample_aspect_ratio'),
                           'display_aspect_ratio_metadata': stream.get('display_aspect_ratio'),
                           'frame_rate': stream['avg_frame_rate'], 'frames': int(stream['nb_frames'])},
                'output': {'path': str(output.relative_to(ROOT)), 'bytes': output.stat().st_size,
                           'sha256': sha256(output), **measurements},
                'encoding': {'fps': 12, 'palette_max_colors': colors, 'dither': dither,
                             'bayer_scale': bayer_scale, 'canvas': [width, height],
                             'content_size': [content_width, content_height],
                             'fit': 'contain; black letterbox; no cropping',
                             'pixel_aspect_policy': 'square pixels; preserve source display aspect ratio including SAR',
                             'complete_timeline': True, 'final_delay_policy':
                             'Patch only final GIF GCE to nearest centisecond of MP4 container duration',
                             'palette_command': palette_cmd, 'gif_command': gif_cmd,
                             'attempts': attempts, 'optimizer': optimizer}
            })
            print(json.dumps(records[-1]['output']), flush=True)
    manifest = {'schema_version': 1,
                'generator': 'scripts/prepare_task_gifs.py',
                'ffmpeg_version': run(['ffmpeg', '-version']).splitlines()[0],
                'notes': ['Genuine infinitely looping GIF89a images, not MP4 replacements.',
                          'Lossy downscaling, 12fps sampling and indexed-color quantization; GIF has no audio.',
                          'Full source container duration retained within centisecond rounding; no preview truncation.',
                          'MP4 SAR=4:3 is honored while converting to square-pixel GIF content.',
                          'GIF sizes are not claimed to be smaller than the original MP4s.',
                          'Dense cooperation clip additionally uses lossy GIF optimization to meet 3MB; fine texture is degraded.'],
                'assets': records}
    (OUTPUT / 'sources.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
