"""Reversible Warband module decompiler. Python 3.10+ standard library."""
import argparse
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

import wbassets
import wbdata
import wbtables
from wbcore import Reader
from wbsymbols import Symbols, constants, profile, read_python, walk

VERSION = '1.1.1'
FORMATS = wbtables.FORMATS | wbassets.FORMATS | wbdata.FORMATS
FIELDS = wbtables.FIELDS | wbassets.FIELDS | wbdata.FIELDS
HEADERS = {
    'conversation': 'dialogsfile', 'mission_templates': 'missionsfile',
    'item_kinds1': 'itemsfile', 'party_templates': 'partytemplatesfile',
    'particle_systems': 'particle_systemsfile', 'info_pages': 'infopagesfile',
    'postfx': 'postfx_paramsfile', 'scene_props': 'scene_propsfile',
    'map_icons': 'map_icons_file', 'simple_triggers': 'simple_triggers_file',
    'skins': 'skins_file',
}
MODULES = {'tableaus': 'tableau_materials', 'postfx_params': 'postfx', 'tracks': 'music'}
INDEX = 'warband.json'


def module_file(key):
    return 'module_' + MODULES.get(key, key) + '.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def encoding(blob):
    if blob.startswith(b'\xef\xbb\xbf'):
        return 'utf-8-sig'
    for enc in ('utf-8', 'cp1252', 'latin1'):
        try:
            blob.decode(enc)
            return enc
        except UnicodeDecodeError:
            pass


@contextmanager
def fresh(source, output):
    root, dest = Path(source).resolve(strict=True), Path(output).resolve()
    if dest.exists():
        raise FileExistsError(f'The destination already exists. Choose a new folder.\n{dest}')
    if dest.is_relative_to(root if root.is_dir() else root.parent):
        raise ValueError("Choose a destination outside the input folder.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix='.wbd-') as tmp:
        stage = Path(tmp) / 'data'
        stage.mkdir()
        yield stage
        if dest.exists():
            raise FileExistsError(dest)
        stage.rename(dest)


def read_table(filename, blob):
    var, version, decode, _ = FORMATS[filename]
    enc = encoding(blob)
    text = blob.decode(enc)
    head, body = '', text
    if version:
        stem = filename[:-4]
        name = HEADERS.get(stem, stem + 'file')
        match = re.match(r'\s*' + name + r'[ \t]+version[ \t]+' + str(version) + r'(?=\s|$)', text)
        if not match:
            raise ValueError(f'Expected header "{name} version {version}"')
        head, body = match.group(), text[match.end():]
    r = Reader(body, version)
    try:
        rows = decode(r)
        if r.remaining:
            raise ValueError(f'Found {r.remaining} extra values')
    except (ValueError, IndexError, OverflowError) as err:
        raise ValueError(f'value {r.pos} of {len(r.tokens)} — {err}') from err
    return rows, body, dict(header=head, encoding=enc, sha256=sha(blob), rows=len(rows),
                            newline='\r\n' if '\r\n' in text else '\n', extra=r.meta)


def write_body(name, rows, info, symbols):
    var, version, _, encode = FORMATS[name]
    return encode(rows, dict(info['extra'], symbols=symbols))


def remember_layout(folder, name, original, canonical, info):
    # Only separators and alternate spellings of numerically equal tokens survive.
    # No compiled table is copied into the project.
    model = canonical.split()
    tokens = original.split()
    if len(model) != len(tokens):
        raise ValueError(f'Token count mismatch ({len(tokens)} → {len(model)})')
    spellings = {}
    for i, (a, b) in enumerate(zip(tokens, model)):
        if a != b:
            try:
                if Decimal(a) == Decimal(b):
                    spellings.setdefault((b, a), []).append(i)
                    continue
            except InvalidOperation:
                pass
            raise ValueError(f'Serialization mismatch at value {i + 1}')
    info['spellings'] = [[a, b, indices] for (a, b), indices in spellings.items()]
    info['canonical'] = sha(canonical.encode('utf8'))
    separators = re.sub(r'\S+', '|', original)
    (folder / 'layout' / (name + '.gz')).write_bytes(
        gzip.compress(separators.encode('utf8'), compresslevel=5, mtime=0))


def formatted(folder, name, text, info):
    enc = info['encoding']
    if enc not in ('utf-8', 'utf-8-sig', 'cp1252', 'latin1'):
        raise ValueError('Unknown project encoding')
    if sha(text.encode('utf8')) == info['canonical']:
        tokens = text.split()
        with gzip.open(folder / 'layout' / (name + '.gz'), 'rb') as layout:
            sep = layout.read(64 * 1024 * 1024 + 1).decode('utf8').split('|')
        if len(sep) != len(tokens) + 1 or any(x and not x.isspace() for x in sep):
            raise ValueError('Invalid project separators')
        for canonical, original, indices in info['spellings']:
            if Decimal(original) != Decimal(canonical):
                raise ValueError('Invalid number format')
            for i in indices:
                if tokens[i] != canonical:
                    raise ValueError('Incorrect numeric token position')
                tokens[i] = original
        body = sep[0] + ''.join(a + b for a, b in zip(tokens, sep[1:]))
        result = (info['header'] + body).encode(enc)
        if sha(result) != info['sha256']:
            raise ValueError('SHA-256 mismatch after restoring the original formatting')
        return result
    # Structural edits can shift every token. Use the actual format writer.
    line = info['newline']
    head = (info['header'] + line) if info['header'] else ''
    return (head + text.replace('\n', line)).encode(enc)


def collect(source):
    source = Path(source)
    if source.is_file():
        name = source.name.lower()
        if name not in FORMATS:
            raise ValueError('Unrecognized table. Keep the original Warband TXT filename.')
        return {name: source}
    files = {f.name.lower(): f for f in source.iterdir() if f.is_file()}
    found = {name: files[name] for name in FORMATS if name in files}
    if not found:
        raise ValueError('No Warband tables found. Select the module folder containing scripts.txt.')
    return found


def notify(progress, i, total, name):
    if progress:
        progress(i, total, name)


def decompile(source, output, progress=None):
    files = collect(source)
    with fresh(source, output) as folder:
        (folder / 'layout').mkdir()
        info, data, bodies = {}, {}, {}
        total = 4 * len(files)
        for i, (name, path) in enumerate(files.items(), 1):
            try:
                var = FORMATS[name][0]
                data[var], bodies[name], info[name] = read_table(name, path.read_bytes())
            except Exception as exc:
                raise ValueError(f'{name} — {exc}') from exc
            notify(progress, i, total, name)
        mode, raw, tagged = profile(data)
        symbols = Symbols(data, mode)
        constants(folder / 'wb_symbols.py')
        for i, name in enumerate(files, 1):
            var = FORMATS[name][0]
            try:
                model = write_body(name, data[var], info[name], symbols)
                remember_layout(folder, name, bodies.pop(name), model, info[name])
                symbols.export(folder / module_file(var), var, data[var], FIELDS[var])
            except Exception as exc:
                raise ValueError(f'{name} — {exc}') from exc
            notify(progress, len(files) + i, total, module_file(var))
        report = dict(files=len(files), scripts=len(data.get('scripts', [])), profile=mode,
                      operations=symbols.stats['operations'], unknown=sum(symbols.unknown.values()),
                      changed=0, raw_calls=raw, tagged_calls=tagged, unknown_codes=dict(symbols.unknown))
        report.update(symbols.stats)
        save_json(folder / INDEX, dict(format=1, version=VERSION, tables=info, report=report))
        del data, symbols
        # Always read the written Python back, independently from the source directory.
        checked = _compile(folder, None, progress, 2 * len(files))
        if checked['changed']:
            raise ValueError(f"Verification failed — {', '.join(checked['changes'])}")
    return checked


def _compile(folder, output, progress, start=0):
    project = json.loads((folder / INDEX).read_text(encoding='utf8'))
    tables = project['tables']
    if project['format'] != 1 or not tables or set(tables) - FORMATS.keys():
        raise ValueError('Unknown project format')
    data = {}
    total = start + 2 * len(tables)
    for i, name in enumerate(tables, 1):
        var = FORMATS[name][0]
        path = folder / module_file(var)
        try:
            data[var] = read_python(path, var)
        except Exception as exc:
            raise ValueError(f'{path.name} — {exc}') from exc
        notify(progress, start + i, total, path.name)
    symbols = Symbols(data, project['report']['profile'])
    changes, hashes = [], {}
    refreshed = {}
    for i, (name, info) in enumerate(tables.items(), 1):
        var = FORMATS[name][0]
        try:
            body = write_body(name, data[var], info, symbols)
            blob = formatted(folder, name, body, info)
            hashes[name] = sha(blob)
            if hashes[name] != info['sha256']:
                changes.append(name)
                rows, _, new = read_table(name, blob)
                original_issues = info['extra'].get('call_issues', {})
                for issue, count in new['extra'].get('call_issues', {}).items():
                    if count > original_issues.get(issue, 0):
                        raise ValueError(f'call_script: {issue}')
                if len(rows) != len(data[var]) or write_body(name, rows, new, symbols).split() != body.split():
                    raise ValueError('Edited data changed when read back')
                refreshed[var] = rows
            if output is not None:
                (output / name).write_bytes(blob)
        except Exception as exc:
            raise ValueError(f'{module_file(var)} → {name} — {exc}') from exc
        notify(progress, start + len(tables) + i, total, name)
    if changes:
        # Recount after an edit, including insertions and changes in the opcode set.
        for name, info in tables.items():
            var = FORMATS[name][0]
            if var not in refreshed and name in wbtables.FORMATS:
                body = write_body(name, data[var], info, symbols)
                refreshed[var] = FORMATS[name][2](Reader(body, FORMATS[name][1]))
        for statement in walk(list(refreshed.values())):
            symbols.operation(statement)
        mode, raw, tagged = profile(refreshed)
        report = dict(files=len(tables), scripts=len(data.get('scripts', [])), profile=mode,
                      operations=symbols.stats['operations'], unknown=sum(symbols.unknown.values()),
                      raw_calls=raw, tagged_calls=tagged, unknown_codes=dict(symbols.unknown))
        report.update(symbols.stats)
    else:
        report = project['report']
    return dict(report, changed=len(changes), changes=changes, hashes=hashes)


def verify(project, progress=None):
    return _compile(Path(project), None, progress)


def rebuild(project, output, progress=None):
    with fresh(project, output) as folder:
        return _compile(Path(project), folder, progress)


def main():
    if len(sys.argv) == 1 or sys.argv[1:] == ['gui']:
        from wbui import run
        run()
        return 0
    parser = argparse.ArgumentParser(description='Napoleonic & Warband - Decompiler ' + VERSION)
    parser.add_argument('--version', action='version', version=VERSION)
    subs = parser.add_subparsers(dest='command', required=True)
    for name in ('decompile', 'rebuild', 'verify'):
        p = subs.add_parser(name)
        p.add_argument('source', type=Path)
        if name != 'verify':
            p.add_argument('output', type=Path)
        p.add_argument('--report', type=Path, help='Write the results to a new JSON file')
    args = parser.parse_args()
    try:
        if args.command == 'verify':
            result = verify(args.source)
        else:
            func = decompile if args.command == 'decompile' else rebuild
            result = func(args.source, args.output)
        code = 1 if args.command == 'verify' and result['changed'] else 0
    except Exception as error:
        result, code = {'error': str(error)}, 2
    if args.report:
        with args.report.open('x', encoding='utf8') as stream:
            json.dump(result, stream, indent=2, ensure_ascii=False)
    if sys.stdout:
        print(json.dumps({k: v for k, v in result.items() if k != 'hashes'}, indent=2))
    return code


if __name__ == '__main__':
    sys.exit(main())
