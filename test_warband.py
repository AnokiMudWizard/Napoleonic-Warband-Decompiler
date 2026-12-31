"""Small, independent fixtures. Run with python -B -m unittest -v."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from warband import decompile, rebuild, verify, read_table


class TestDecompiler(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / 'Démo'
        self.src.mkdir()
        self.script = self.src / 'scripts.txt'
        self.project = self.root / 'Python'
        self.module = self.project / 'module_scripts.py'
        self.dest = self.root / 'TXT'

    def scripts(self, code, target='b'):
        self.script.write_bytes(('scriptsfile version 1\r\n2\r\na -1\n ' + code
                                 + '\t\r\n' + target + ' 0.12500001\n0\n').encode())

    def test_nw_zero_tagged_and_unknown(self):
        self.scripts(f'4 1 1 0 1 1 1 1 1 {(13<<56)+1} 99999 1 -18')
        report = decompile(self.src, self.project)
        self.assertEqual((report['profile'], report['unknown'], report['raw_calls_resolved']), ('Mixed', 1, 2))
        text = self.module.read_text(encoding='utf8')
        for s in ("'raw:script_a'", "'raw:script_b'", "'script_b'", '(99999, -18)', '0.12500001'):
            self.assertIn(s, text)
        rebuild(self.project, self.dest)
        self.assertEqual(self.script.read_bytes(), (self.dest / 'scripts.txt').read_bytes())

    def test_edit_call_and_append(self):
        self.scripts('1 1 1 1')
        decompile(self.script, self.project)
        text = self.module.read_text(encoding='utf8').replace("'script_b'", "'script_a'")
        edited = text.rstrip()[:-1] + "    ('c', [(assign, reg1, 27)]),\n]\n"
        self.module.write_text(edited, encoding='utf8')
        result = verify(self.project)
        self.assertEqual(result['changes'], ['scripts.txt'])
        self.assertEqual((result['scripts'], result['operations']), (3, 2))
        rebuild(self.project, self.dest)
        rows = read_table('scripts.txt', (self.dest / 'scripts.txt').read_bytes())[0]
        self.assertEqual(rows[0], ('a', [(1, 0)]))
        self.assertEqual(rows[-1], ('c', [(2133, (1 << 56) + 1, 27)]))

    def test_flags_variables_strings(self):
        self.scripts(f'3 {0xc000001f} 2 {17<<56} {2<<56} 2320 2 0 {3<<56} 2320 2 1 {22<<56}')
        (self.src / 'variables.txt').write_bytes(b'count\n')
        (self.src / 'strings.txt').write_bytes(b'stringsfile version 1\n1\nstr_hello test\n')
        (self.src / 'quick_strings.txt').write_bytes(b'1\nqstr_test L\x92ete\n')
        decompile(self.src, self.project)
        txt = self.module.read_text(encoding='utf8')
        for mark in ('neg | this_or_next | eq', ':local_0', '$count', 'str_hello', 's0', '@L'):
            self.assertIn(mark, txt)
        self.assertEqual(verify(self.project)['changed'], 0)

    def test_data_only(self):
        self.scripts('0')
        decompile(self.src, self.project)
        flag = self.root / 'flag'
        self.module.write_text(f"scripts = [open({str(flag)!r},'w')]\n", encoding='utf8')
        with self.assertRaises(ValueError):
            rebuild(self.project, self.dest)
        self.assertFalse(flag.exists() or self.dest.exists())

    def test_bad_input_no_outputs(self):
        for body in ('0 17', '1 1 2 0', '-1', '3 1 0', '1 0 -7'):
            with self.subTest(body=body):
                self.scripts(body)
                with self.assertRaises(ValueError):
                    decompile(self.src, self.project)
                self.assertFalse(self.project.exists())
        self.script.write_bytes(b'scriptsfile version 888\n0\n')
        with self.assertRaises(ValueError):
            decompile(self.script, self.project)

    def test_fresh_output_and_layout(self):
        self.scripts('1 1 1 1')
        with self.assertRaises(ValueError):
            decompile(self.src, self.src / 'out')
        decompile(self.src, self.project)
        with self.assertRaises(FileExistsError):
            decompile(self.src, self.project)
        with self.assertRaises(FileExistsError):
            rebuild(self.project, self.src)
        layout = self.project / 'layout' / 'scripts.txt.gz'
        self.assertFalse(gzip.decompress(layout.read_bytes()).replace(b'|', b'').strip())
        layout.write_bytes(gzip.compress(b'invalid'))
        with self.assertRaises(ValueError):
            verify(self.project)

    def test_numeric_spelling_and_utf8_bom(self):
        payload = b'\xef\xbb\xbfmap_icons_file version 1\r\n1\r\na 0 mesh 1.0 0 0 -0.0 0.0 0 \n'
        (self.src / 'map_icons.txt').write_bytes(payload)
        decompile(self.src, self.project)
        rebuild(self.project, self.dest)
        self.assertEqual((self.dest / 'map_icons.txt').read_bytes(), payload)

    def test_unresolved_call(self):
        self.scripts('1 1 1 23')
        report = decompile(self.src, self.project)
        self.assertEqual(report['unresolved_calls'], 1)
        self.assertIn('(call_script, 23)', self.module.read_text(encoding='utf8'))

    def test_sparse_party_template(self):
        source = self.src / 'party_templates.txt'
        original = b'partytemplatesfile version 1\r\n1\r\npt_camp Camp 0 0 1 0 -1 1 4 6 0 -1 2 7 9 0 -1 -1 \r\n'
        source.write_bytes(original)
        decompile(source, self.project)
        rebuild(self.project, self.dest)
        self.assertEqual((self.dest / source.name).read_bytes(), original)
        path = self.project / 'module_party_templates.py'
        body = path.read_text(encoding='utf8')
        self.assertIn('[(), (1, 4, 6, 0), (), (2, 7, 9, 0)]', body)
        path.write_text(body.replace('(1, 4, 6, 0)', '(1, 5, 6, 0)'), encoding='utf8')
        edited = self.root / 'edited'
        rebuild(self.project, edited)
        self.assertEqual((edited / source.name).read_bytes().split(), original.replace(b'1 4 6', b'1 5 6').split())

    def test_wrong_call_target_even_if_raw_index_is_identical(self):
        self.scripts('1 1 1 0')
        (self.src / 'skills.txt').write_bytes(b'1\nskl_test Test 0 1 Description\n')
        decompile(self.src, self.project)
        source = self.module.read_text(encoding='utf8')
        for bad in ("(call_script, 'skl_test')", "(neg | call_script, 'tag:skl_test')",
                    "(this_or_next | call_script,)", "(call_script, 288230376151711744)"):
            with self.subTest(call=bad):
                self.module.write_text(source.replace("(call_script, 'script_a')", bad), encoding='utf8')
                with self.assertRaisesRegex(ValueError, 'call_script'):
                    verify(self.project)
                with self.assertRaisesRegex(ValueError, 'call_script'):
                    rebuild(self.project, self.dest)
                self.assertFalse(self.dest.exists())

    def test_keep_existing_calls_and_accept_dynamic_new_targets(self):
        self.scripts(f'2 1 0 1 1 {19 << 56}')
        (self.src / 'variables.txt').write_bytes(b'count\n')
        (self.src / 'skills.txt').write_bytes(b'1\nskl_test Test 0 1 Description\n')
        decompile(self.src, self.project)
        source = self.module.read_text(encoding='utf8').rstrip()[:-1]
        extra = ("    ('new', [(call_script, reg1), (call_script, '$count'), "
                 "(call_script, ':local_3'), (call_script, 0), (call_script, 'script_b')]),\n]\n")
        self.module.write_text(source + extra, encoding='utf8')
        result = rebuild(self.project, self.dest)
        self.assertEqual((result['operations'], result['raw_calls'], result['tagged_calls']), (7, 1, 1))
        rows = read_table('scripts.txt', (self.dest / 'scripts.txt').read_bytes())[0]
        self.assertEqual(rows[0][1], [(1,), (1, 19 << 56)])
        self.assertEqual(rows[-1][1], [(1, (1 << 56) + 1), (1, 2 << 56), (1, (17 << 56) + 3),
                                       (1, 0), (1, (13 << 56) + 1)])
        self.module.write_text(source + extra.replace('(call_script, reg1)', '(call_script,)'), encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'missing target'):
            verify(self.project)

    def test_legacy_call_in_unchanged_table(self):
        self.scripts('1 1 0')
        (self.src / 'simple_triggers.txt').write_bytes(b'simple_triggers_file version 1\n1\n5.0 0\n')
        decompile(self.src, self.project)
        index = self.project / 'warband.json'
        info = json.loads(index.read_text(encoding='utf8'))
        info['tables']['scripts.txt']['extra'].pop('call_issues')
        index.write_text(json.dumps(info), encoding='utf8')
        self.assertEqual(verify(self.project)['changed'], 0)
        trigger = self.project / 'module_simple_triggers.py'
        trigger.write_text('simple_triggers = [(7, [(call_script, 0)])]', encoding='utf8')
        self.assertEqual(verify(self.project)['changes'], ['simple_triggers.txt'])
        trigger.write_text('simple_triggers = [(7, [(call_script,)])]', encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'missing target'):
            verify(self.project)

    def test_duplicates_keep_distinct_indices(self):
        self.scripts('2 1 1 0 1 1 1', target='a')
        decompile(self.src, self.project)
        text = self.module.read_text(encoding='utf8')
        self.assertIn("(call_script, 'script_a')", text)
        self.assertIn('(call_script, 1)', text)
        rebuild(self.project, self.dest)
        self.assertEqual(self.script.read_bytes(), (self.dest / 'scripts.txt').read_bytes())

    def test_no_rounding(self):
        (self.src / 'simple_triggers.txt').write_bytes(b'simple_triggers_file version 1\n1\n0.12345678 0\n')
        decompile(self.src, self.project)
        rebuild(self.project, self.dest)
        self.assertEqual((self.src / 'simple_triggers.txt').read_bytes(),
                         (self.dest / 'simple_triggers.txt').read_bytes())


if __name__ == '__main__':
    unittest.main()
