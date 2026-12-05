#!/usr/bin/env python3
"""Build display-sized lossy homepage MP4s (Python stdlib + FFmpeg).

Run with --inventory PATH for initial generation; subsequent runs use the input
rows embedded in sources.json. Originals and upstream GIFs are never modified.
Dense 30000-fps inputs use verified original-PTS keyframe sampling, not full
frame preservation. Six feature inputs are existing full preview excerpts.
"""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import tempfile

from prepare_homepage_videos import (ROOT, run, probe, sha, atoms, audio_packets,
                                     video, ratio)

OUT = ROOT / 'static/previews/display'
MANIFEST = OUT / 'sources.json'


def dar(stream):
    value = stream.get('display_aspect_ratio', 'N/A')
    if value != 'N/A':
        return ratio(value)
    sar = stream.get('sample_aspect_ratio', '1:1')
    return Fraction(stream['width'], stream['height']) * (ratio(sar) if sar != 'N/A' else 1)


def relative_metadata(meta, path):
    meta['format']['filename'] = path
    return meta


def verify(source, selected, src, current, target_fps, limit):
    result = probe(selected)
    sv, ov = video(src), video(result)
    ap, bp = audio_packets(source), audio_packets(selected)
    assert len(ap) == len(bp), 'Audio packet count changed'
    assert [p['data_hash'] for p in ap] == [p['data_hash'] for p in bp], 'Audio payload changed'
    timing = max((abs(float(a.get(k, 0)) - float(b.get(k, 0)))
                  for a, b in zip(ap, bp) for k in ('pts_time', 'dts_time', 'duration_time')), default=0)
    assert timing < 0.0001, 'Audio timestamps/durations changed'
    vd = float(ov['duration']) - float(sv['duration'])
    cd = float(result['format']['duration']) - float(src['format']['duration'])
    previous_vd = float(ov['duration']) - float(video(current)['duration'])
    previous_cd = float(result['format']['duration']) - float(current['format']['duration'])
    tolerance = 1 / float(target_fps) + 0.00001
    assert max(abs(vd), abs(cd), abs(previous_vd), abs(previous_cd)) <= tolerance, 'Timeline changed'
    assert dar(ov) == dar(sv), 'Exact display aspect changed'
    assert ov['width'] <= limit and ov['width'] <= sv['width'], 'Width/upscale violation'
    assert ov['height'] <= sv['height'], 'Height upscale'
    assert ratio(ov['avg_frame_rate']) <= target_fps, 'Frame rate upsampled'
    assert ov['codec_name'] == 'h264' and ov['pix_fmt'] == 'yuv420p'
    structure = atoms(selected)
    faststart = next(a['offset'] for a in structure if a['type'] == 'moov') < next(a['offset'] for a in structure if a['type'] == 'mdat')
    assert faststart, 'Missing faststart'
    run(['ffmpeg', '-v', 'error', '-xerror', '-threads', '2', '-i', selected,
         '-map', '0:v', '-map', '0:a?', '-f', 'null', '-'])
    return result, {'full_output_audio_video_decode': 'passed', 'audio_packet_count': len(ap),
                    'audio_packet_payload_hashes_identical': True, 'audio_max_timestamp_delta_seconds': timing,
                    'video_duration_delta_seconds': vd, 'container_duration_delta_seconds': cd,
                    'previous_video_duration_delta_seconds': previous_vd,
                    'previous_container_duration_delta_seconds': previous_cd,
                    'exact_display_aspect_preserved': True, 'moov_before_mdat': faststart}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory', type=Path)
    parser.add_argument('--names', nargs='+', help='Optional subset of unique manifest IDs')
    parser.add_argument('--verify-only', action='store_true', help='Recheck selected assets without encoding or writing')
    parser.add_argument('--scratch', type=Path, default=Path(os.environ.get('TMPDIR', str(Path.home() / '.cache/unrealzoo-display'))))
    args = parser.parse_args()
    old = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    rows = json.loads(args.inventory.read_text()) if args.inventory else old['inputs']
    assert len(rows) == 33, 'Expected 33 homepage video occurrences'
    args.scratch.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    previous = json.loads((ROOT / 'static/previews/optimized/sources.json').read_text())['assets']
    features = {p['name']: p for p in json.loads((ROOT / 'static/previews/sources.json').read_text())['previews']}
    manifest = {'schema_version': 1,
                'policy': 'Lossy display-sized previews; no cropping, timeline truncation, or claims of losslessness/full-frame preservation. Original files and three task GIFs remain untouched. Retain already-efficient feature previews or feature candidates saving less than 15%; resize legacy clips to the display/FPS limits even when byte savings are small.',
                'tools': {'ffmpeg': run(['ffmpeg', '-version']).decode().splitlines()[0]},
                'inputs': rows, 'assets': old.get('assets', {})}
    for index, row in enumerate(rows):
        feature = 1 <= index <= 6
        name = ('feature-' if feature else '') + row['name']
        if args.names and name not in args.names:
            continue
        source_rel, current_rel = str(Path(row['original'])), str(Path(row['current']))
        source, current = ROOT / source_rel, ROOT / current_rel
        source_hash, current_hash = sha(source), sha(current)
        src, current_meta = probe(source), probe(current)
        sv = video(src)
        fps = min(Fraction(24), ratio(sv['avg_frame_rate']))
        if args.verify_only:
            asset = old['assets'][name]
            assert source_hash == asset['source']['sha256'] and current_hash == asset['current']['sha256']
            selected = ROOT / asset['selected_path']
            assert sha(selected) == asset['output']['sha256']
            verify(source, selected, src, current_meta, fps, row['width_limit'])
            print(f'{name}: hashes, full decode, timeline, DAR, size, fps, audio packets passed', flush=True)
            continue
        display = dar(sv)
        width = min(row['width_limit'], sv['width']) // 2 * 2
        height = max(2, round(float(Fraction(width, 2) / display)) * 2)
        sar = display * Fraction(height, width)
        dense = ratio(sv['avg_frame_rate']) > 1000
        cd = None
        if dense:
            proof = previous[row['name']]
            assert proof['source']['sha256'] == source_hash, 'Cadence proof source mismatch'
            cd = proof['sampling']['source_keyframe_cadence']
            assert cd['max_gap_seconds'] <= 1/60 and cd['first_timestamp'] == 0
            assert float(sv['duration']) - cd['last_timestamp'] <= 1/24
        reason = None
        command = []
        # Avoid generation loss on the tiny already display-sized feature clip.
        if feature and source.stat().st_size < 120000 and sv['width'] <= width:
            reason = 'Already display-sized and below 120000 bytes; no recode.'
        destination = OUT / (name + '.mp4')
        candidate_bytes = None
        with tempfile.TemporaryDirectory(prefix='display-video-', dir=args.scratch) as tmp:
            candidate = Path(tmp) / 'preview.mp4'
            if reason is None:
                maxrate = '340k' if name == 'teaser' else '300k'
                # Terminal/diagram content benefits from CRF 28 rather than 30.
                crf = '28' if name in ('feature-mcp', 'feature-lidar', 'town') else '30'
                # Fast foliage/camera motion needs more headroom at the widest card breakpoint.
                if name == 'town':
                    maxrate = '480k'
                command = ['ffmpeg', '-hide_banner', '-v', 'error', '-y', '-threads', '2']
                if dense:
                    command += ['-skip_frame', 'nokey']
                command += ['-i', source_rel, '-map', '0:v:0', '-map', '0:a?',
                            '-vf', f'fps={fps}:round=near,scale={width}:{height}:flags=lanczos,setsar={sar.numerator}/{sar.denominator}:max=65535',
                            '-c:v', 'libx264', '-preset', 'slow', '-crf', crf,
                            '-maxrate', maxrate, '-bufsize', '960k' if name == 'teaser' else '600k',
                            '-threads', '2', '-pix_fmt', 'yuv420p', '-g', str(max(1, round(float(fps)))),
                            '-keyint_min', '1', '-sc_threshold', '0', '-c:a', 'copy',
                            '-map_metadata', '-1', '-movflags', '+faststart', str(candidate)]
                subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                candidate_bytes = candidate.stat().st_size
                if feature and candidate_bytes > current.stat().st_size * 0.85:
                    reason = 'Candidate savings below 15%; retain current to avoid unnecessary generation loss.'
            selected = current if reason else candidate
            result, verification = verify(source, selected, src, current_meta, fps, row['width_limit'])
            assert sha(source) == source_hash and sha(current) == current_hash, 'Input changed'
            verification['source_sha256_unchanged'] = True
            verification['current_sha256_unchanged'] = True
            if not reason:
                os.replace(candidate, destination)
            elif destination.exists():
                destination.unlink()
        selected = current if reason else destination
        selected_rel = str(selected.relative_to(ROOT))
        for i, arg in enumerate(command):
            if arg == str(candidate):
                command[i] = str(destination.relative_to(ROOT))
        provenance = features[row['name']] if feature else (previous[row['name']]['source'] if dense or name == 'teaser' else None)
        manifest['assets'][name] = {
            'occurrence_index': index, 'width_limit': row['width_limit'],
            'source': {'path': source_rel, 'sha256': source_hash, 'bytes': source.stat().st_size, 'metadata': relative_metadata(src, source_rel)},
            'current': {'path': current_rel, 'sha256': current_hash, 'bytes': current.stat().st_size, 'metadata': relative_metadata(current_meta, current_rel)},
            'provenance': provenance, 'selected_path': selected_rel, 'retained_current': bool(reason), 'retention_reason': reason,
            'output': {'path': selected_rel, 'sha256': sha(selected), 'bytes': selected.stat().st_size, 'metadata': relative_metadata(result, selected_rel), 'top_level_atoms': atoms(selected)},
            'candidate_bytes': candidate_bytes, 'gain_fraction': 1 - selected.stat().st_size / current.stat().st_size,
            'encoding_command': command,
            'sampling': {'target_fps': str(fps), 'policy': 'Decode independent keyframes only; nearest original PTS sampling.' if dense else ('Retain original encoded clip.' if reason else 'Full decode; nearest original PTS sampling without shortening the existing excerpt.'), 'source_keyframe_cadence': cd},
            'verification': verification}
        MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
        print(json.dumps({'id': name, 'selected_path': selected_rel, 'bytes': selected.stat().st_size,
                          'retained': bool(reason), 'video_delta': verification['video_duration_delta_seconds']}), flush=True)
    if not args.names:
        assert len(manifest['assets']) == 33


if __name__ == '__main__':
    main()
