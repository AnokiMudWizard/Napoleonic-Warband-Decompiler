"""Reproduce the numeric API dictionary from the official NW 1.210 source archive.

No imports or execution from the archive. Run only to refresh the bundled data.
"""
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

ARCHIVE = 'e6f1e50dd21374481c2b46a228e4fdcded1a653367959d686e9789002ac98782'
KINDS = {
    'script': 'script', 'troop': 'trp', 'item': 'itm', 'item_kind': 'itm',
    'scene': 'scn', 'mesh': 'mesh', 'faction': 'fac', 'quest': 'qst',
    'sound': 'snd', 'animation': 'anim', 'anim': 'anim', 'menu': 'mnu',
    'party_template': 'pt', 'mission_template': 'mt', 'party': 'p',
    'presentation': 'prsnt', 'track': 'track', 'tableau_material': 'tableau',
    'particle_system': 'psys', 'par_sys': 'psys', 'map_icon': 'icon', 'skill': 'skl',
}


def generate(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError('Archive NW 1.210 inattendue')
    with zipfile.ZipFile(path) as z:
        def header(key):
            name, = [n for n in z.namelist() if n.endswith('/mm dev - MS/header_' + key + '.py')]
            return z.read(name).decode('latin1')
        hdr = header('operations')
        timers = header('triggers')
    operations = {int(n): k for k, n in re.findall(r'^(\w+)\s*=\s*(\d+)\b', hdr, re.M)}
    events = {k: float(n) for k, n in re.findall(r'^(ti_\w+)\s*=\s*(-?[\d.]+)', timers, re.M)}
    hints = {}
    for opcode, name in operations.items():
        sig = re.search(r'\(' + name + r'\s*,([^)]+)\)', hdr)
        if not sig:
            continue
        for position, arg in enumerate(sig.group(1).split(',')):
            register = re.fullmatch(r'[\s\[]*<(position_no|string_register)(?:_\d+)?>[\s\]]*', arg)
            if register:
                hints.setdefault(opcode, {})[position] = 'pos' if register.group(1) == 'position_no' else 's'
                continue
            match = re.fullmatch(r'[\s\[]*<(\w+)_id>[\s\]]*', arg)
            if not match:
                continue
            kind = match.group(1)
            prefix = KINDS.get(kind)
            # Many other "scene_prop_id" operands actually name dynamic instances.
            if kind == 'scene_prop' and opcode in (1810, 1811, 1812, 1813):
                prefix = 'spr'
            if prefix:
                hints.setdefault(opcode, {})[position] = prefix
    assert len(operations) == 1054 and hints[1][0] == 'script'
    return dict(operations=operations, events=events, hints=hints)


if __name__ == '__main__':
    data = generate(Path(sys.argv[1]))
    Path(__file__).with_name('opcodes.json').write_text(
        json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='utf8')
