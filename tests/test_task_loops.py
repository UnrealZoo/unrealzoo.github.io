"""Silent MP4 task loops replace GIFs without changing their cards."""
from fractions import Fraction
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tasks, self.videos, self.images = [], [], []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'video':
            self.videos.append(attrs)
            if attrs.get('class') == 'uz-task-video': self.tasks.append(attrs)
        if tag == 'img': self.images.append(attrs)


class TaskLoopsTests(unittest.TestCase):
    def test_task_loops_are_small_faststart_silent_and_complete(self):
        source = (ROOT / 'index.html').read_text()
        page = Page(); page.feed(source)
        self.assertEqual(len(page.videos), 36)
        self.assertEqual(len(page.tasks), 3)
        self.assertFalse(any('.gif' in (a.get('src', '') + a.get('data-src', '')) for a in page.images))
        manifest = json.loads((ROOT / 'static/previews/task-loops/sources.json').read_text())
        self.assertEqual({a['name'] for a in manifest['assets']}, {'navigation', 'tracking', 'cooperation'})
        self.assertCountEqual([v['data-src'] for v in page.tasks], [a['path'] for a in manifest['assets']])
        old, new = 0, 0
        for asset in manifest['assets']:
            data = (ROOT / asset['path']).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), asset['sha256'])
            self.assertEqual(hashlib.sha256((ROOT / asset['gif_path']).read_bytes()).hexdigest(), asset['gif_sha256'])
            self.assertTrue((ROOT / asset['poster']).is_file())
            streams = asset['metadata']['streams']; self.assertEqual(len(streams), 1)
            v = streams[0]
            self.assertEqual((v['width'], v['height']), (640, 360))
            self.assertEqual(v['display_aspect_ratio'], '16:9')
            self.assertEqual(Fraction(v['avg_frame_rate']), 24)
            self.assertEqual(v['pix_fmt'], 'yuv420p')
            self.assertLess(asset['content_aspect_relative_error'], .001)
            self.assertLess(abs(float(asset['metadata']['format']['duration']) - asset['gif_duration_seconds']), 1/24+.001)
            self.assertTrue(asset['full_decode_passed'])
            offset, boxes = 0, {}
            while offset < len(data):
                size, kind = struct.unpack_from('>I4s', data, offset)
                if size == 1: size = struct.unpack_from('>Q', data, offset+8)[0]
                self.assertGreaterEqual(size, 8); boxes[kind] = offset; offset += size
            self.assertEqual(offset, len(data)); self.assertLess(boxes[b'moov'], boxes[b'mdat'])
            old += asset['gif_bytes']; new += len(data)
        self.assertLess(new, old * .25)
        for video in page.tasks:
            for attr in ['muted', 'loop', 'playsinline', 'data-autoplay']: self.assertIn(attr, video)
            self.assertEqual(video['preload'], 'none')
            self.assertNotIn('controls', video)
            self.assertNotIn('src', video)
        self.assertEqual(source.count('class="uz-task-toggle"'), 36)
        self.assertEqual(source.count('class="uz-task-original"'), 36)


if __name__ == '__main__':
    unittest.main()
