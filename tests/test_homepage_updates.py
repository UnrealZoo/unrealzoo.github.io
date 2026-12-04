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
        self.links, self.videos, self.ids, self.text = [], [], [], []
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == 'a': self.links.append(d.get('href'))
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
        self.assertIn('UE5.7', text)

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

    def test_six_consistent_opt_in_feature_previews(self):
        videos = [v for v in self.page.videos if v.get('class') == 'uz-feature-video']
        self.assertEqual(len(videos), 6)
        for v in videos:
            self.assertEqual(v.get('preload'), 'none')
            self.assertNotIn('autoplay', v)
            self.assertIn('controls', v)
            for key in ['src', 'poster']:
                self.assertTrue((ROOT / v[key]).is_file(), v[key])
        m = json.loads((ROOT / 'static/previews/sources.json').read_text())
        self.assertEqual(len(m['previews']), 6)
        for record in m['previews']:
            self.assertLessEqual(float(record['duration']), 12.2)
            self.assertRegex(record['source_url'], r'/[0-9a-f]{40}/')

    def test_unused_interpolation_preload_is_guarded(self):
        script = (ROOT / 'static/js/index.js').read_text()
        self.assertIn("document.getElementById('interpolation-image-wrapper')", script)
        self.assertIn("document.getElementById('interpolation-slider')", script)
        self.assertIn("attr('aria-expanded'", script)


if __name__ == '__main__':
    unittest.main()
