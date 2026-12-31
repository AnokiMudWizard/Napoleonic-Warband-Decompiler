"""Small, independent fixtures. Run with python -B -m unittest -v."""
import gzip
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
