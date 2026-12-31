"""End-to-end check of the Windows executable, operating on isolated copies."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
import sys

from check_nw import compare
from warband import collect, read_table, sha, save_json


def validate(executable, root, system, *cases):
    root.mkdir()
    digest = sha(executable.read_bytes())

    def case_check(entry):
        label, name = entry.split('=', 1)
        if not label.isalnum():
            raise ValueError('Case name must be alphanumeric')
        source = Path(name)
        directory = root / label
        directory.mkdir()
        original, project, compiled = [directory / key for key in ('input', 'python', 'txt')]
        original.mkdir()
        listing = collect(source)
        before = {name: sha(file.read_bytes()) for name, file in listing.items()}
        for name, file in listing.items():
            shutil.copyfile(file, original / name)

        def run(action, src, dest, log):
            report = directory / (log + '.json')
            args = [str(executable), action, str(src)]
            if dest:
                args.append(str(dest))
            job = subprocess.run(args + ['--report', str(report)], timeout=150,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
            result = json.loads(report.read_text(encoding='utf8'))
            if job.returncode:
                raise RuntimeError(f'{label} {action} {job.returncode} {result.get("error", "")}')
            return result

        report = run('decompile', original if source.is_dir() else original / source.name, project, 'export')
        verify = run('verify', project, None, 'verify')
        rebuilt = run('rebuild', project, compiled, 'rebuild')
        after = {file.name: sha(file.read_bytes()) for file in compiled.iterdir()}
        if not all(item['hashes'] == before == after and not item['changed']
                   for item in (report, verify, rebuilt)):
            raise ValueError(label + ' SHA-256 mismatch')
        if any((original / name).read_bytes() != (compiled / name).read_bytes() for name in before):
            raise ValueError(label + ' byte mismatch')
        for py in project.glob('*.py'):
            compile(py.read_bytes(), str(py.name), 'exec')
        report['python_files_valid'] = len(list(project.glob('*.py')))
        if label == 'NW':
            report['official_comparison'] = compare(system, project)
        if label in ('NW', 'NWE'):
            scripts = project / 'module_scripts.py'
            text = scripts.read_text(encoding='utf8')
            old = "('game_start', []),"
            if text.count(old) != 1:
                raise ValueError('Expected empty game_start')
            text = text.replace(old, "('game_start', [(assign, reg1, 2026), (call_script, 'script_test_extra')]),")
            scripts.write_text(text.rstrip()[:-1] + "    ('test_extra', [(assign, reg2, 42)]),\n]\n", encoding='utf8')
            strings = project / 'module_strings.py'
            text = strings.read_text(encoding='utf8')
            strings.write_text(text.rstrip()[:-1] + "    ('test_extra', 'Test été'),\n]\n", encoding='utf8')
            modified = directory / 'modified'
            check = run('rebuild', project, modified, 'edit')
            if sorted(check['changes']) != ['scripts.txt', 'strings.txt'] or check['scripts'] != report['scripts'] + 1:
                raise ValueError('Unexpected changes')
            if check['operations'] != report['operations'] + 3:
                raise ValueError('Operation count mismatch')
            for name in set(before) - set(check['changes']):
                if (modified / name).read_bytes() != (original / name).read_bytes():
                    raise ValueError('Unrelated file changed')
            rows = read_table('scripts.txt', (modified / 'scripts.txt').read_bytes())[0]
            if rows[0] != ('game_start', [(2133, (1 << 56) + 1, 2026), (1, report['scripts'])]):
                raise ValueError('Wrong target after editing')
            if rows[-1] != ('test_extra', [(2133, (1 << 56) + 2, 42)]):
                raise ValueError('Missing operation')
            if read_table('strings.txt', (modified / 'strings.txt').read_bytes())[0][-1] != ('test_extra', 'Test été'):
                raise ValueError('Encoding mismatch')
            second = run('decompile', modified, directory / 'second', 'recheck')
            if second['hashes'] != check['hashes']:
                raise ValueError('Re-export mismatch')
            report['edit'] = {'scripts_added': 1, 'operations_added': 3, 'changed': check['changes'],
                              'added_string': True, 'verified_again': True}
        if any(sha(p.read_bytes()) != before[k] for k, p in listing.items()):
            raise ValueError('Input changed during the test')
        print(label, report['files'], report['scripts'], report['operations'], 'PASS', flush=True)
        return label, report

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(pool.map(case_check, cases))
    save_json(root / 'results.json', {'executable_sha256': digest, 'cases': results})


if __name__ == '__main__':
    validate(*map(Path, sys.argv[1:4]), *sys.argv[4:])
