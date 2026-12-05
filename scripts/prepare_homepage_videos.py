#!/usr/bin/env python3
"""Build lossy, timestamp-preserving homepage previews; originals are read-only.

Requires Python 3 stdlib, ffmpeg/libx264 and ffprobe. Run from any directory.
Scene inputs contain ~30,000 encoded frames/sec but independent keyframes every
~1/120 sec. Decode only those keyframes, then resample their ORIGINAL timestamps
at 30 fps. This deliberately discards intervening frames, not a metadata retag or
full-frame preservation. Teaser is normally decoded and resampled at 30 fps.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from fractions import Fraction

ROOT = Path(__file__).resolve().parents[1]
NAMES = ('teaser', 'town', 'cave', 'factory', 'forest', 'parkinglot')
OUT = ROOT / 'static/previews/optimized'


def run(args):
    return subprocess.check_output([str(x) for x in args], stderr=subprocess.PIPE)


def probe(path):
    return json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', path]))


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def atoms(path):
    result = []
    with path.open('rb') as f:
        end = path.stat().st_size
        while f.tell() < end:
            pos = f.tell()
            size, kind = struct.unpack('>I4s', f.read(8))
            if size == 1:
                size = struct.unpack('>Q', f.read(8))[0]
            if size == 0:
                size = end - pos
            if size < 8:
                raise ValueError('Invalid MP4 atom')
            result.append({'type': kind.decode('ascii'), 'offset': pos, 'size': size})
            f.seek(pos + size)
    return result


def audio_packets(path):
    packets = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'a',
        '-show_packets', '-show_data_hash', 'sha256', '-show_entries',
        'packet=pts_time,dts_time,duration_time,size,data_hash', '-of', 'json', path]))['packets']
    return packets


def cadence(path):
    packets = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
        '-show_packets', '-show_entries', 'packet=pts_time,flags', '-of', 'json', path]))['packets']
    ts = [float(p['pts_time']) for p in packets if 'K' in p['flags']]
    gaps = [b-a for a, b in zip(ts, ts[1:])]
    return {'keyframes': len(ts), 'first_timestamp': ts[0], 'last_timestamp': ts[-1],
            'max_gap_seconds': max(gaps), 'mean_gap_seconds': sum(gaps)/len(gaps)}


def video(meta):
    return next(s for s in meta['streams'] if s['codec_type'] == 'video')


def ratio(value):
    return Fraction(value.replace(':', '/'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--names', nargs='+', choices=NAMES, default=list(NAMES))
    parser.add_argument('--scratch', type=Path, default=Path(os.environ.get('TMPDIR', str(Path.home() / '.cache' / 'unrealzoo-homepage'))))
    args = parser.parse_args()
    args.scratch.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / 'sources.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {
        'schema_version': 1, 'policy': 'Derived lossy homepage previews; original files remain unchanged and accessible. No claim of full-frame or mathematical lossless preservation.',
        'tools': {'ffmpeg': run(['ffmpeg', '-version']).decode().splitlines()[0]}, 'assets': {}}
    for name in args.names:
        source = ROOT / ('static/videos/teaser.mp4' if name == 'teaser' else f'static/videos/scene/{name}.mp4')
        source_sha = sha(source)
        src = probe(source)
        sv = video(src)
        key_sampling = name != 'teaser'
        cd = cadence(source) if key_sampling else None
        if cd is not None and (cd['max_gap_seconds'] > 1/60 or cd['first_timestamp'] != 0 or
                               float(sv['duration']) - cd['last_timestamp'] > 1/30):
            raise ValueError(f'{name}: keyframes not dense enough for preview sampling')
        destination = OUT / f'{name}.mp4'
        with tempfile.TemporaryDirectory(prefix='homepage-video-', dir=args.scratch) as tmp:
            tmpout = Path(tmp) / 'preview.mp4'
            command = ['ffmpeg', '-hide_banner', '-v', 'error', '-y', '-threads', '2']
            if key_sampling:
                command += ['-skip_frame', 'nokey']
            command += ['-i', str(source), '-map', '0:v:0', '-map', '0:a?',
                '-vf', 'fps=30:round=near', '-c:v', 'libx264', '-preset', 'slow',
                '-crf', '26', '-maxrate', '1000k', '-bufsize', '2000k', '-threads', '2',
                '-pix_fmt', 'yuv420p', '-g', '60', '-keyint_min', '30',
                '-c:a', 'copy', '-map_metadata', '-1', '-movflags', '+faststart', str(tmpout)]
            run(command)
            result = probe(tmpout)
            ov = video(result)
            source_packets, output_packets = audio_packets(source), audio_packets(tmpout)
            assert [p['data_hash'] for p in source_packets] == [p['data_hash'] for p in output_packets], 'Audio packet payload changed'
            audio_timing_max = max((abs(float(a.get(k, 0))-float(b.get(k, 0)))
                for a,b in zip(source_packets, output_packets) for k in ('pts_time', 'dts_time')), default=0)
            assert audio_timing_max < 0.0001, 'Audio timestamp changed'
            duration_error = abs(float(ov['duration']) - float(sv['duration']))
            assert duration_error <= 1/30 + 0.00001, 'Video timeline changed'
            container_error = abs(float(result['format']['duration']) - float(src['format']['duration']))
            assert container_error <= 1/30 + 0.00001, 'Container timeline changed'
            dar_error = abs(float(ratio(ov['display_aspect_ratio']) / ratio(sv['display_aspect_ratio']))-1)
            assert dar_error < 0.0001, 'Display aspect changed'
            assert (sv['width'], sv['height']) == (ov['width'], ov['height'])
            assert ov['codec_name'] == 'h264' and ov['pix_fmt'] == 'yuv420p' and ratio(ov['avg_frame_rate']) == 30
            assert tmpout.stat().st_size < 3_000_000, 'Preview exceeds 3 decimal MB'
            structure = atoms(tmpout)
            assert next(a['offset'] for a in structure if a['type'] == 'moov') < next(a['offset'] for a in structure if a['type'] == 'mdat')
            run(['ffmpeg', '-v', 'error', '-xerror', '-threads', '2', '-i', tmpout, '-map', '0:v', '-map', '0:a?', '-f', 'null', '-'])
            assert sha(source) == source_sha, 'Original changed'
            os.replace(tmpout, destination)
        src['format']['filename'] = str(source.relative_to(ROOT))
        result['format']['filename'] = str(destination.relative_to(ROOT))
        manifest['assets'][name] = {
            'source': {'path': str(source.relative_to(ROOT)), 'sha256': source_sha, 'metadata': src, 'top_level_atoms': atoms(source)},
            'output': {'path': str(destination.relative_to(ROOT)), 'sha256': sha(destination), 'metadata': result, 'top_level_atoms': structure},
            'encoding_command': [(str(destination) if x == str(tmpout) else x).replace(str(ROOT) + '/', '') for x in command],
            'sampling': {'policy': 'Decode independent keyframes only, retaining original PTS; nearest-timestamp fps filter at 30 fps.' if key_sampling else 'Normal full decode; nearest-timestamp fps filter at 30 fps.', 'source_keyframe_cadence': cd},
            'verification': {'full_output_audio_video_decode': 'passed', 'source_sha256_unchanged': True,
                'audio_packet_payload_hashes_identical': True, 'audio_packet_count': len(source_packets),
                'audio_max_timestamp_delta_seconds': audio_timing_max, 'video_duration_delta_seconds': duration_error,
                'container_duration_delta_seconds': container_error, 'relative_display_aspect_error': dar_error,
                'native_encoded_dimensions_preserved': True, 'moov_before_mdat': True}}
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
        print(json.dumps({'name': name, 'bytes': destination.stat().st_size, 'video_duration': ov['duration'], 'container_duration': result['format']['duration'], 'frames': ov['nb_frames'], 'dar': ov['display_aspect_ratio']}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
