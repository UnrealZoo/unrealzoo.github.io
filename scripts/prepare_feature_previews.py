"""Create lightweight homepage preview excerpts from pinned original demos."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
GYM_SHA = '01f56d4180c8dba2f5ca65430a61cb59e76b2ba0'
MCP_SHA = '02d6e328c46689ef6c5a85e86d5a35fb4a74e9e3'
DEMOS = [
    ('mujoco', 'gym', 'doc/figs/new_features/mujoco_go1_parkour_third_person.gif'),
    ('mcp', 'mcp', 'examples/complex_scene_navigation/MCP_Scene_Nav_1080x576.gif'),
    ('lidar', 'gym', 'doc/figs/new_features/lidar_street_slam.gif'),
    ('drone', 'gym', 'doc/figs/new_features/drone_3d_navigation_v3.1.4.gif'),
    ('3dgs', 'gym', 'doc/figs/new_features/3dgs_dynamic_load.gif'),
    ('camera', 'gym', 'doc/figs/new_features/cine-focus-mqrc-demo-v4.gif'),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gym', type=Path, required=True)
    parser.add_argument('--mcp', type=Path, required=True)
    args = parser.parse_args()
    out = ROOT / 'static/previews'
    out.mkdir(parents=True, exist_ok=True)
    records = []
    for name, repo, relative in DEMOS:
        checkout = getattr(args, repo)
        sha = GYM_SHA if repo == 'gym' else MCP_SHA
        slug = 'UnrealZoo/unrealzoo-gym' if repo == 'gym' else 'unrealcv/unrealcv-runtime-mcp'
        source = checkout / relative
        data = source.read_bytes()
        blob = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
        expected = subprocess.check_output(['git', '-C', str(checkout), 'rev-parse', sha + ':' + relative], text=True).strip()
        if blob != expected:
            raise ValueError(f'Source differs from pinned commit: {source}')
        video, poster = out / (name + '.mp4'), out / (name + '.webp')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ignore_loop', '1', '-i', str(source),
                        '-t', '12', '-an', '-vf', "scale='min(960,iw)':-2", '-vsync', 'vfr',
                        '-c:v', 'libx264', '-preset', 'medium', '-crf', '24', '-pix_fmt', 'yuv420p',
                        '-movflags', '+faststart', str(video)], check=True)
        poster_time = {'mujoco': '2', 'camera': '4'}.get(name, '0.5')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', poster_time, '-i', str(video),
                        '-frames:v', '1', '-c:v', 'libwebp', '-quality', '82', str(poster)], check=True)
        subprocess.run(['ffmpeg', '-v', 'error', '-i', str(video), '-f', 'null', '-'], check=True)
        probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                                  '-show_entries', 'stream=width,height,nb_frames,duration',
                                                  '-of', 'json', str(video)], text=True))['streams'][0]
        if not 0 < float(probe['duration']) <= 12.2 or int(probe['nb_frames']) < 2:
            raise ValueError(f'Invalid excerpt: {probe}')
        records.append(dict(name=name, source_url=f'https://raw.githubusercontent.com/{slug}/{sha}/{relative}',
                            source_sha256=hashlib.sha256(data).hexdigest(), source_bytes=len(data),
                            video=video.relative_to(ROOT).as_posix(), poster=poster.relative_to(ROOT).as_posix(),
                            bytes=video.stat().st_size, poster_bytes=poster.stat().st_size,
                            sha256=hashlib.sha256(video.read_bytes()).hexdigest(), **probe))
    (out / 'sources.json').write_text(json.dumps({'policy':'Lossy homepage preview excerpts, at most 12 seconds, from original upstream GIFs; full originals remain in the linked documentation. No new runtime results are implied.', 'previews':records}, indent=2) + '\n')
    print(json.dumps({'previews':len(records), 'video_bytes':sum(x['bytes'] for x in records),
                      'poster_bytes':sum(x['poster_bytes'] for x in records)}, indent=2))


if __name__ == '__main__':
    main()
