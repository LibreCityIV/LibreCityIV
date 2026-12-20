import hashlib
import re
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from check import ROOT, archive_check, generate, read, validate


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.items, self.pins, self.meta, self.files = read()

    def reject(self):
        with self.assertRaises(ValueError):
            validate(self.items, self.pins, self.meta, self.files)

    def test_baseline(self):
        self.assertEqual(len(self.files), 358)
        self.assertEqual(sum(bool(r['exact_reference']) for r in self.files), 210)
        self.assertEqual(sum(r['path'].endswith('.asi') for r in self.files), 8)
        self.assertEqual(sum(r['group'] == 'audio' for r in self.files), 27)
        self.assertEqual(sum('alias' in r['flags'] for r in self.files), 11)

    def test_cannot_enable_release_by_editing_manifest(self):
        self.meta['release_allowlist'].append('loader')
        self.reject()

    def test_uncertain_mod_cannot_be_bundled(self):
        next(m for m in self.items if m['id'] == 'vpa')['route'] = 'bundle'
        self.reject()

    def test_no_direct_nexus(self):
        next(m for m in self.items if m['id'] == 'solitude')['route'] = 'direct'
        self.reject()

    def test_protect_lighting(self):
        self.meta['ff_g5_overlap'].pop()
        self.reject()

    def test_competing_plugins(self):
        self.meta['exclusive_files'].remove('plugins/DLSS-IV.cfg')
        self.reject()

    def test_collision(self):
        self.files[-1]['path'] = self.files[0]['path'].lower()
        self.reject()

    def test_no_parent_directory(self):
        self.files[-1]['path'] = '../settings.ini'
        self.reject()

    def test_reject_modified_archive(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'fixture'
            f.write_bytes(b'123')
            pin = {'bytes': 3, 'sha256': hashlib.sha256(b'123').hexdigest()}
            archive_check(pin, f)
            f.write_bytes(b'124')
            with self.assertRaises(ValueError):
                archive_check(pin, f)

    def test_markup_escaped(self):
        self.items[0]['name'] = '<script>alert(1)</script>'
        page = generate(self.items, self.files)['site/catalog.html']
        self.assertNotIn(self.items[0]['name'], page)
        self.assertIn('&lt;script&gt;', page)

    def test_local_links(self):
        for f in ROOT.rglob('*.md'):
            if '.git' in f.parts:
                continue
            for target in re.findall(r'\]\(([^)]+)\)', f.read_text(encoding='utf-8')):
                if not target.startswith('https://'):
                    local = (f.parent / target.split('#')[0]).resolve()
                    self.assertTrue(local.is_relative_to(ROOT) and local.is_file(), target)

    def test_upstream_substitution(self):
        self.pins["fusion"]["url"] = self.pins["menu"]["url"]
        self.reject()

    def test_split_package(self):
        del self.pins["various-2"]
        self.reject()

    def test_all_entries_have_current_status(self):
        from collections import Counter
        self.assertEqual(Counter(m["route"] for m in self.items),
                         {"bundle": 6, "direct": 6, "guided": 8, "hold": 13})
        self.assertEqual(sum(m["identity"] == "candidate" for m in self.items), 11)
        self.assertEqual(sum(r['group'].startswith('unverified-') for r in self.files), 36)
        self.assertEqual(sum(p["local_verified"] for p in self.pins.values()), 14)

class InstallerMetadataTests(unittest.TestCase):
    def test_nexus_source_and_gallery(self):
        from check import nexus_list
        import json
        items = json.loads(nexus_list())
        doc = (ROOT / 'README.md').read_text()
        self.assertEqual(len(items), 15)
        self.assertTrue(all(set(m)=={'id','name','url'} for m in items))
        for mod in items:
            self.assertRegex(mod['url'], r'^https://www\.nexusmods\.com/gta4/mods/\d+\?tab=files$')
            self.assertIn(mod['url'].replace('?tab=files', '?tab=images'), doc)
        self.assertIn('## Nexus Mods', doc)
        self.assertNotIn('<details', doc)
        ui = (ROOT / 'site/player.html').read_text()
        self.assertIn('<div id="nexus">', ui)
        self.assertNotIn('Optional Nexus', ui)
        self.assertNotIn('по желанию', ui)
        self.assertNotIn('можно пропустить', ui)

    def test_joined_release(self):
        import json
        parts = json.loads((ROOT / 'profiles/required.json').read_text())['various']
        self.assertEqual(len(parts), 54)
        rows = read()[3]
        refs = {r['path'].lower(): r['sha256'] for r in rows if 'vf-zip' in r['exact_reference']}
        self.assertEqual(len(refs), 51)
        self.assertEqual(sum(refs.get(n.lower()) == h for n,h in parts.items()), 51)
        self.assertEqual(sum(n.endswith('.img') for n in refs), 6)
