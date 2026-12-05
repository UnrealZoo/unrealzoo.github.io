import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('prepare_site', Path(__file__).resolve().parents[1] / 'scripts/prepare_site.py')


class PrepareSiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.web = self.root / 'website'
        self.docs = self.root / 'docs'
        self.out = self.root / 'published'
        for path in [self.web / 'static', self.web / 'doc', self.docs / 'notion/assets/web-video', self.docs / 'notion/page', self.docs / 'zh/notion/page']:
            path.mkdir(parents=True, exist_ok=True)
        (self.web / 'index.html').write_text('unchanged homepage')
        (self.web / 'CNAME').write_text('unrealzoo.site\n')
        (self.web / 'static/video.mp4').write_bytes(b'unchanged homepage video')
        (self.web / 'doc/old.html').write_text('old snapshot')
        (self.web / 'README.md').write_text('not published')
        (self.docs / 'index.html').write_text('new docs')
        (self.docs / 'notion/assets/web-video/clip-web.mp4').write_bytes(b'complete animation')
        (self.docs / 'notion/assets/main.mp4').write_bytes(b'96MB video placeholder fixture')
        (self.docs / 'notion/page/index.html').write_text('<video src="../assets/web-video/clip-web.mp4" poster="../assets/poster.jpg"></video><a href="../assets/web-video/clip-web.mp4">Download</a>')
        (self.docs / 'zh/notion/page/index.html').write_text('<video src="../../../notion/assets/web-video/clip-web.mp4"></video>')
        assert SPEC and SPEC.loader
        self.module = importlib.util.module_from_spec(SPEC)
        SPEC.loader.exec_module(self.module)
        self.sha = 'a' * 40
        self.websha = 'b' * 40

    def build(self, **kwargs):
        return self.module.prepare(self.web, self.docs, self.out, self.sha, self.websha, **kwargs)

    def test_preserves_homepage_and_its_assets(self):
        self.build()
        for path in ['index.html', 'static/video.mp4', 'CNAME']:
            self.assertEqual((self.out / path).read_bytes(), (self.web / path).read_bytes())
        self.assertTrue((self.out / '.nojekyll').exists())
        self.assertFalse((self.out / 'README.md').exists())

    def test_replaces_old_snapshot_with_complete_new_docs(self):
        self.build()
        self.assertEqual((self.out / 'doc/index.html').read_text(), 'new docs')
        self.assertFalse((self.out / 'doc/old.html').exists())
        self.assertEqual((self.out / 'doc/notion/assets/main.mp4').read_bytes(), (self.docs / 'notion/assets/main.mp4').read_bytes())

    def test_externalizes_only_animation_playback_with_immutable_source_url(self):
        self.build()
        url = 'https://raw.githubusercontent.com/UnrealZoo/unrealzoo-docs/' + self.sha + '/docs/en/notion/assets/web-video/clip-web.mp4'
        for path in ['notion/page/index.html', 'zh/notion/page/index.html']:
            self.assertIn('src="' + url + '"', (self.out / 'doc' / path).read_text())
        text = (self.out / 'doc/notion/page/index.html').read_text()
        self.assertIn('href="' + url + '"', text)
        self.assertIn('poster="../assets/poster.jpg"', text)
        self.assertFalse((self.out / 'doc/notion/assets/web-video/clip-web.mp4').exists())
        self.assertTrue((self.docs / 'notion/assets/web-video/clip-web.mp4').exists())

    def test_records_actual_source_commits_and_preserved_media(self):
        result = self.build()
        info = json.loads((self.out / 'doc/build-info.json').read_text())
        self.assertEqual(info['docs_commit'], self.sha)
        self.assertEqual(info['website_commit'], self.websha)
        self.assertEqual(len(info['external_media']), 1)
        self.assertEqual(info['external_media'][0]['bytes'], len(b'complete animation'))
        self.assertEqual(result['externalized_count'], 1)

    def test_refuses_existing_output_without_deleting_it(self):
        self.out.mkdir()
        (self.out / 'keep').write_text('safe')
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual((self.out / 'keep').read_text(), 'safe')

    def test_rejects_invalid_commit(self):
        with self.assertRaises(ValueError):
            self.module.prepare(self.web, self.docs, self.out, 'not-a-sha', self.websha)
        self.assertFalse(self.out.exists())

    def test_excludes_retired_runtime_bundle_but_keeps_repository_source(self):
        bundle = self.web / 'static/js/fontawesome.all.min.js'
        bundle.parent.mkdir(parents=True)
        bundle.write_bytes(b'old offline icon-extraction input')
        self.build()
        self.assertTrue(bundle.is_file())
        self.assertFalse((self.out / 'static/js/fontawesome.all.min.js').exists())
        info = json.loads((self.out / 'doc/build-info.json').read_text())
        self.assertEqual(info['excluded_unused_runtime'], ['static/js/fontawesome.all.min.js'])

    def test_retired_logo_is_not_published_but_original_media_is(self):
        logo = self.web / 'static/images/logo.png'
        logo.parent.mkdir(parents=True)
        logo.write_bytes(b'offline favicon source')
        gif = self.web / 'static/original.gif'
        gif.write_bytes(b'preserved original animation fixture')
        self.build()
        self.assertTrue(logo.is_file())
        self.assertFalse((self.out / 'static/images/logo.png').exists())
        self.assertEqual((self.out / 'static/original.gif').read_bytes(), gif.read_bytes())
        self.assertEqual((self.out / 'static/video.mp4').read_bytes(), (self.web / 'static/video.mp4').read_bytes())

    def test_refuses_to_omit_a_still_referenced_runtime_bundle(self):
        bundle = self.web / 'static/js/fontawesome.all.min.js'
        bundle.parent.mkdir(parents=True)
        bundle.write_bytes(b'old icon bundle')
        (self.web / 'index.html').write_text('<script src="static/js/fontawesome.all.min.js"></script>')
        with self.assertRaisesRegex(ValueError, 'still referenced'):
            self.build()

    def test_enforces_publish_budget(self):
        with self.assertRaises(ValueError):
            self.build(max_bytes=10)

    def test_rejects_unreferenced_external_media(self):
        (self.docs / 'notion/assets/web-video/unreferenced.mp4').write_bytes(b'unknown source')
        with self.assertRaises(ValueError):
            self.build()

    def test_revision_check_skips_only_identical_published_revisions(self):
        current = {'docs_commit': self.sha, 'website_commit': self.websha}
        self.assertFalse(self.module.sync_required(current, self.sha, self.websha))
        self.assertTrue(self.module.sync_required({}, self.sha, self.websha))
        self.assertTrue(self.module.sync_required(current, 'c' * 40, self.websha))
        self.assertTrue(self.module.sync_required(current, self.sha, self.websha, force=True))


if __name__ == '__main__':
    unittest.main()
