"""Check every catalogue entry has one illustrated player guide and local navigation."""
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote
import json
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = ROOT / 'docs/mods'
LINK = re.compile(r'(!?)\[[^\]]+\]\(([^)]+)\)')


class ModGuideTests(unittest.TestCase):
    def test_player_pages(self):
        packages = json.loads((ROOT / 'downloads/mod-catalogue.json').read_bytes())['packages']
        slugs = {p['id'] for p in packages}
        self.assertEqual(len(slugs), len(packages))
        self.assertEqual({p.stem for p in GUIDES.glob('*.md')} - {'README'}, slugs)
        for slug in sorted(slugs):
            with self.subTest(slug=slug):
                page = (GUIDES / (slug + '.md')).read_text(encoding='utf8')
                self.assertEqual(len(re.findall('^# ', page, re.M)), 1)
                self.assertIn('![', page)
                self.assertIn('**', page)
                self.assertIn('INSTALLING-MODS.md', page)
                for index in (GUIDES/'README.md', ROOT/'README.md'):
                    self.assertIn(slug + '.md)', index.read_text(encoding='utf8'))

    def test_gallery_previews(self):
        gallery = (GUIDES / 'README.md').read_text(encoding='utf8')
        previews = {}
        for path in GUIDES.glob('*.md'):
            if path.name == 'README.md':
                continue
            with self.subTest(guide=path.name):
                page = path.read_text(encoding='utf8')
                preview = re.search(r'\[!\[[^\]]+\]\(([^)]+)\)\]\(\1\?raw=1\)', page)
                self.assertIsNotNone(preview, 'Missing full-size preview link')
                src = preview.group(1)
                self.assertRegex(gallery, rf'\[<img src="{re.escape(src)}"[^>]*>\]\({re.escape(path.name)}\)')
                picture = (GUIDES / unquote(src)).resolve()
                self.assertTrue(picture.is_relative_to(ROOT / 'docs/mod-screenshots'))
                digest = sha256(picture.read_bytes()).digest()
                self.assertNotIn(digest, previews, f'Preview already used by {previews.get(digest)}')
                previews[digest] = path.name

    def test_map_setup_bookmark(self):
        setup = (ROOT / 'docs/INSTALLING-MODS.md').read_text(encoding='utf8')
        # Older launcher builds link directly to this bookmark.
        self.assertIn('<a name="map-game-folder-0147"></a>', setup)

    def test_navigation_and_images(self):
        for path in [ROOT / 'README.md', ROOT / 'docs/INSTALLING-MODS.md', ROOT / 'docs/CAB-CAMERA.md', *GUIDES.glob('*.md')]:
            for image, url in LINK.findall(path.read_text(encoding='utf8')):
                if url.startswith(('https://', '#')):
                    continue
                dest = (path.parent / unquote(re.split('[?#]', url)[0])).resolve()
                self.assertTrue(dest.is_relative_to(ROOT) and dest.exists(), (path, url))
                if image:
                    data = dest.read_bytes()
                    self.assertTrue(data.startswith((b'\x89PNG', b'\xff\xd8', b'RIFF')), dest)
                    self.assertGreater(len(data), 4096)
