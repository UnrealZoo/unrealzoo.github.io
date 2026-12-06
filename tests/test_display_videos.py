"""Display-sized videos: runtime selection and dependency-free asset gates."""
from fractions import Fraction
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Media(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources, self.links = [], []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        source = attrs.get('data-src')
        if tag in ('video', 'source') and source and attrs.get('class') != 'uz-task-video':
            self.sources.append(str(Path(source)))
        if tag == 'a':
            self.links.append(attrs.get('href'))


class DisplayVideosTests(unittest.TestCase):
    def test_all_selected_videos_fit_display_and_remain_complete(self):
        manifest = json.loads((ROOT / 'static/previews/display/sources.json').read_text())
        self.assertEqual(len(manifest['assets']), 33)
        page = Media()
        page.feed((ROOT / 'index.html').read_text())
        self.assertEqual(len(page.sources), 33)
        self.assertCountEqual(page.sources, [a['selected_path'] for a in manifest['assets'].values()])
        before, after = 0, 0
        for name, a in manifest['assets'].items():
            path = ROOT / a['selected_path']
            data = path.read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), a['output']['sha256'])
            self.assertEqual(len(data), a['output']['bytes'])
            self.assertIn(a['selected_path'], page.links)  # no-script player link
            stream = next(s for s in a['output']['metadata']['streams'] if s['codec_type'] == 'video')
            fps = Fraction(stream['avg_frame_rate'])
            self.assertLessEqual(stream['width'], 960 if name == 'teaser' else 640)
            self.assertLessEqual(fps, 24)
            self.assertEqual(stream['codec_name'], 'h264')
            self.assertEqual(stream['pix_fmt'], 'yuv420p')
            verified = a['verification']
            self.assertEqual(verified['full_output_audio_video_decode'], 'passed')
            self.assertTrue(verified['source_sha256_unchanged'])
            self.assertTrue(verified['current_sha256_unchanged'])
            self.assertTrue(verified['exact_display_aspect_preserved'])
            self.assertTrue(verified['audio_packet_payload_hashes_identical'])
            for key in ['video_duration_delta_seconds', 'container_duration_delta_seconds',
                        'previous_video_duration_delta_seconds', 'previous_container_duration_delta_seconds']:
                self.assertLessEqual(abs(verified[key]), 1 / float(fps) + .00001)
            positions, offset = {}, 0
            while offset < len(data):
                size, kind = struct.unpack_from('>I4s', data, offset)
                if size == 1: size = struct.unpack_from('>Q', data, offset + 8)[0]
                self.assertGreaterEqual(size, 8)
                positions[kind] = offset
                offset += size
            self.assertEqual(offset, len(data))
            self.assertLess(positions[b'moov'], positions[b'mdat'])
            before += a['current']['bytes']
            after += len(data)
        self.assertLess(after, before * .4)
        hero = manifest['assets']['teaser']
        self.assertLess(hero['output']['bytes'], 1_250_000)
        self.assertEqual(manifest['assets']['feature-mujoco']['selected_path'], 'static/previews/mujoco.mp4')


if __name__ == '__main__':
    unittest.main()
