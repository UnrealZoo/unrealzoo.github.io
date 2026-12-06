"""Keep current platform messaging distinct from the original paper release."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.videos, self.ids, self.text, self.tags = [], [], [], [], []
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        self.tags.append((tag, d.copy()))
        if tag == 'a': self.links.append(d.get('href'))
        for key in ['src', 'poster']:
            if 'data-' + key in d: d[key] = d['data-' + key]
        if tag == 'video': self.videos.append(d)
        if 'id' in d: self.ids.append(d['id'])
    def handle_data(self, data):
        self.text.append(data)


class HomepageUpdatesTests(unittest.TestCase):
    def setUp(self):
        self.source = (ROOT / 'index.html').read_text()
        self.page = Page()
        self.page.feed(self.source)

    def test_release_date_and_paper_year_are_distinct(self):
        text = re.sub(r'\s+', ' ', ''.join(self.page.text))
        self.assertRegex(text, r'Apr 2026\s*:\s*UnrealZoo v3\.0')
        self.assertNotIn('Apr 2025', text)
        self.assertIn('ICCV 2025 (Highlight)', text)
        self.assertIn('zhong2025unrealzoo', self.source)
        self.assertIn('UnrealZoo+', text)

    def test_two_news_entries_are_after_resources_before_teaser(self):
        self.assertIn('id="project-news"', self.source)
        self.assertEqual(self.source.count('class="uz-news-entry"'), 2)
        text = re.sub(r'\s+', ' ', ''.join(self.page.text))
        self.assertRegex(text, r'Oct 2026\s*:\s*UnrealZoo v3\.1')
        self.assertNotIn('Latest: UnrealZoo v3.1', self.source)
        self.assertLess(self.source.index('publication-links'), self.source.index('id="project-news"'))
        self.assertLess(self.source.index('id="project-news"'), self.source.index('id="teaser"'))
        self.assertLess(self.source.index('<time datetime="2026-10">'),
                        self.source.index('<time datetime="2026-04">'))

    def test_current_workflows_and_bilingual_docs_are_discoverable(self):
        for href in ['/doc/getting-started/', '/doc/mujoco/', '/doc/runtime-mcp/',
                     '/doc/perception-and-customization/', '/doc/import-custom-assets/', '/doc/zh/']:
            self.assertIn(href, self.page.links)
        self.assertIn('unrealzoo-plus', self.page.ids)
        self.assertEqual(len(self.page.ids), len(set(self.page.ids)))

    def test_integrated_overview_precedes_a_single_features_group(self):
        self.assertIn('id="overview"', self.source)
        self.assertIn('id="features"', self.source)
        self.assertNotIn('>Paper overview<', self.source)
        self.assertLess(self.source.index('id="overview"'), self.source.index('id="features"'))
        self.assertLess(self.source.index('id="features"'), self.source.index('id="unrealzoo-plus"'))
        overview = self.source.split('id="overview"', 1)[1].split('</section>', 1)[0]
        for phrase in ['Unreal Engine', 'UnrealCV', 'MuJoCo', 'MCP', 'Gym', 'UnrealZoo+']:
            self.assertIn(phrase, overview)
        features = self.source.split('id="features"', 1)[1].split('<!-- /Features -->', 1)[0]
        for title in ['Enriching Scenes', 'Enriching Bodies',
                      'Enriching Interactions', 'Gym Interface for Agents']:
            self.assertIn(title, features)
        self.assertNotIn('youtube.com/embed', features)

    def test_three_looping_task_videos_share_one_responsive_grid(self):
        self.assertEqual(self.source.count('class="uz-task-card"'), 3)
        self.assertIn('class="uz-task-grid"', self.source)
        for name in ['navigation', 'tracking', 'cooperation']:
            self.assertIn(f'static/previews/task-loops/{name}.mp4', self.source)
            self.assertNotIn(f'data-src="static/previews/tasks/{name}.gif"', self.source)
            self.assertIn(f'./static/videos/{name}.mp4', self.page.links)
        css = (ROOT / 'static/css/homepage-updates.css').read_text()
        self.assertRegex(css, r'\.uz-task-grid\s*\{[^}]*repeat\(3,\s*minmax\(0,\s*1fr\)\)')
        self.assertIn('data-autoplay', (ROOT / 'static/js/index.js').read_text())

    def test_original_task_gifs_remain_complete_preserved_archives(self):
        import struct
        import hashlib
        from fractions import Fraction
        manifest = json.loads((ROOT / 'static/previews/tasks/sources.json').read_text())
        records = {asset['name']: asset for asset in manifest['assets']}
        durations = {'navigation': 10.667, 'tracking': 8.963, 'cooperation': 12.587}
        for name, source_duration in durations.items():
            data = (ROOT / f'static/previews/tasks/{name}.gif').read_bytes()
            record = records[name]
            self.assertEqual(hashlib.sha256(data).hexdigest(), record['output']['sha256'])
            content_width, content_height = record['encoding']['content_size']
            source_ratio = float(Fraction(record['source']['display_aspect_ratio_metadata'].replace(':', '/')))
            self.assertLess(abs(content_width / content_height / source_ratio - 1), .005)
            self.assertIn(data[:6], (b'GIF87a', b'GIF89a'))
            width, height = struct.unpack_from('<HH', data, 6)
            self.assertEqual(width * 9, height * 16)
            self.assertLessEqual(width, 480)
            self.assertLess(len(data), 3_000_000)
            self.assertIn(b'NETSCAPE2.0\x03\x01\x00\x00\x00', data)
            position = 13 + (3 * (2 ** ((data[10] & 7) + 1)) if data[10] & 128 else 0)
            frames, centiseconds = 0, 0
            def skip_blocks(offset):
                while data[offset]:
                    offset += data[offset] + 1
                return offset + 1
            while data[position] != 0x3B:
                tag = data[position]
                position += 1
                if tag == 0x21:
                    label = data[position]
                    position += 1
                    if label == 0xF9:
                        centiseconds += struct.unpack_from('<H', data, position + 2)[0]
                    position = skip_blocks(position)
                elif tag == 0x2C:
                    packed = data[position + 8]
                    position += 9 + (3 * (2 ** ((packed & 7) + 1)) if packed & 128 else 0)
                    position = skip_blocks(position + 1)
                    frames += 1
                else:
                    self.fail(f'Invalid GIF block {tag:#x}: {name}')
            self.assertEqual(position + 1, len(data))
            self.assertGreater(frames, 1)
            self.assertAlmostEqual(centiseconds / 100, source_duration, delta=.02)

    def test_all_features_share_one_card_and_media_layout(self):
        self.assertEqual(self.source.count('<article class="uz-feature-card"'), 9)
        self.assertEqual(self.source.count('class="uz-feature-copy"'), 12)
        self.assertNotIn('class="hero is-light is-small"', self.source)
        self.assertEqual(self.source.count('class="uz-feature-carousel"'), 3)
        self.assertEqual(self.source.count('class="uz-carousel-arrow '), 6)
        legacy = [v for v in self.page.videos if v.get('id') and v.get('id') != 'teaser' and v.get('class') != 'uz-task-video']
        self.assertEqual(len(legacy), 26)
        for video in legacy:
            poster = ROOT / video['poster']
            self.assertTrue(poster.is_file(), str(poster))
            self.assertEqual(poster.read_bytes()[:4], b'RIFF')
        script = (ROOT / 'static/js/index.js').read_text()
        self.assertNotIn('bulmaCarousel.attach', script)
        self.assertIn('data-step', script)
        css = (ROOT / 'static/css/homepage-updates.css').read_text()
        self.assertIn('.uz-feature-grid, .uz-task-grid', css)
        self.assertIn('.uz-feature-card, .uz-task-card', css)
        self.assertNotIn('.uz-current-platform { padding: 2.5rem 1rem;', css)

    def test_features_start_with_cards_without_redundant_intro(self):
        for phrase in ['Current platform ·', 'More than worlds:',
                       'Build on the original UnrealZoo collection with practical workflows',
                       'id="current-platform-title"', 'class="uz-section-intro"']:
            self.assertNotIn(phrase, self.source)
        self.assertIn('id="unrealzoo-plus"', self.source)
        self.assertIn('id="features-title"', self.source)

    def test_six_consistent_automatic_feature_previews(self):
        videos = [v for v in self.page.videos if v.get('class') == 'uz-feature-video']
        self.assertEqual(len(videos), 6)
        for v in videos:
            self.assertEqual(v.get('preload'), 'none')
            self.assertNotIn('autoplay', v)
            self.assertNotIn('controls', v)
            self.assertIn('data-autoplay', v)
            self.assertIn('data-buffered-loop', v)
            for key in ['src', 'poster']:
                self.assertTrue((ROOT / v[key]).is_file(), v[key])
        m = json.loads((ROOT / 'static/previews/sources.json').read_text())
        self.assertEqual(len(m['previews']), 6)
        for record in m['previews']:
            self.assertLessEqual(float(record['duration']), 12.2)
            self.assertRegex(record['source_url'], r'/[0-9a-f]{40}/')

    def test_teaser_reserves_full_container_width_before_metadata(self):
        css = (ROOT / 'static/css/homepage-updates.css').read_text()
        self.assertIn('.hero.teaser > .container { width: 100%; }', css)
        teaser = next(v for v in self.page.videos if v.get('id') == 'teaser')
        self.assertEqual((teaser['width'], teaser['height']), ('960', '540'))

    def test_every_inline_video_uses_the_same_buffered_loop_policy(self):
        for video in self.page.videos:
            self.assertIn('data-autoplay', video)
            self.assertIn('data-buffered-loop', video)
            self.assertIn('muted', video)
            self.assertIn('loop', video)
            self.assertIn('playsinline', video)
            self.assertNotIn('controls', video)
            self.assertIn('aria-label', video)
        self.assertEqual(len(self.page.videos), 36)
        self.assertEqual(self.source.count('class="uz-task-toggle"'), 36)
        self.assertEqual(self.source.count('class="uz-task-original"'), 36)
        self.assertNotIn('class="uz-preview-play"', self.source)

    def test_runtime_cache_keys_match_content(self):
        import hashlib
        for path in ['static/css/index.css', 'static/css/homepage-updates.css', 'static/js/index.js']:
            version = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()[:12]
            self.assertIn('./' + path + '?v=' + version, self.source)

    def test_optimized_videos_are_verified_and_faststart(self):
        import hashlib
        from fractions import Fraction
        import struct
        manifest = json.loads((ROOT / 'static/previews/optimized/sources.json').read_text())
        self.assertEqual(set(manifest['assets']), {'teaser', 'town', 'cave', 'factory', 'forest', 'parkinglot'})
        for name, asset in manifest['assets'].items():
            path = ROOT / asset['output']['path']
            self.assertLess(path.stat().st_size, 3_000_000)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), asset['output']['sha256'])
            stream = next(v for v in asset['output']['metadata']['streams'] if v['codec_type'] == 'video')
            self.assertEqual(Fraction(stream['avg_frame_rate']), 30)
            self.assertEqual(stream['codec_name'], 'h264')
            self.assertEqual(stream['pix_fmt'], 'yuv420p')
            self.assertLessEqual(asset['verification']['video_duration_delta_seconds'], 1/30 + .00001)
            self.assertTrue(asset['verification']['audio_packet_payload_hashes_identical'])
            self.assertTrue(asset['verification']['source_sha256_unchanged'])
            positions = {}
            with path.open('rb') as source:
                while source.tell() < path.stat().st_size:
                    offset = source.tell()
                    size, kind = struct.unpack('>I4s', source.read(8))
                    if size == 1: size = struct.unpack('>Q', source.read(8))[0]
                    self.assertGreaterEqual(size, 8)
                    positions[kind] = offset
                    source.seek(offset + size)
            self.assertLess(positions[b'moov'], positions[b'mdat'])
            # Older previews stay available to cached pages; active media is tested separately.

    def test_no_unused_template_or_blocking_dependencies(self):
        script = (ROOT / 'static/js/index.js').read_text()
        for text in ['preloadInterpolationImages', 'bulmaSlider', 'bulmaCarousel', '$(document)']:
            self.assertNotIn(text, script)
        self.assertIn('aria-expanded', script)
        for tag, attrs in self.page.tags:
            if tag == 'script' and attrs.get('src'):
                self.assertFalse(attrs['src'].startswith('http'))
                self.assertIn('defer', attrs)
            if tag == 'link':
                self.assertNotIn('fonts.googleapis', attrs.get('href', ''))
                self.assertNotIn('fontawesome', attrs.get('href', ''))
                self.assertNotIn('bulma-carousel', attrs.get('href', ''))
                self.assertNotIn('bulma-slider', attrs.get('href', ''))

    def test_media_are_really_deferred_and_embed_is_click_to_load(self):
        raw_videos = [attrs for tag, attrs in self.page.tags if tag == 'video']
        for video in raw_videos:
            self.assertNotIn('src', video)
            self.assertNotIn('poster', video)
            self.assertNotIn('autoplay', video)
            self.assertEqual(video.get('preload'), 'none')
        for tag, attrs in self.page.tags:
            if tag == 'source' and attrs.get('type') == 'video/mp4':
                self.assertNotIn('src', attrs)
                self.assertIn('data-src', attrs)
        self.assertFalse(any(tag == 'iframe' for tag, _ in self.page.tags))
        self.assertIn('data-youtube=', self.source)
        self.assertEqual(self.source.count('class="uz-preview-play"'), 0)
        self.assertIn('srcset=', self.source)
        favicon = ROOT / 'static/images/favicon-32.png'
        self.assertTrue(favicon.is_file())
        self.assertLess(favicon.stat().st_size, 5000)



if __name__ == '__main__':
    unittest.main()
