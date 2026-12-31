"""Symbolic Python output and a data-only reader. No project code is executed."""
import ast
from collections import Counter
import json
import math
from pathlib import Path
import re

from wbtables import Block, Timer

CATALOG = json.loads(Path(__file__).with_name('opcodes.json').read_text(encoding='utf8'))
OPS = {int(n): k for n, k in CATALOG['operations'].items()}
TIMERS = {v: k for k, v in CATALOG['events'].items()}
HINTS = {(int(n), int(i)): tag for n, fields in CATALOG['hints'].items() for i, tag in fields.items()}
NAMES = {k: v for v, k in OPS.items()} | CATALOG['events'] | {'neg': 1 << 31, 'this_or_next': 1 << 30}
NAMES.update({f'reg{i}': (1 << 56) + i for i in range(128)})
NAMES.update({f'pos{i}': i for i in range(81)})
NAMES.update({f's{i}': i for i in range(128)})
NAMES.update(lt=(1 << 31) | 30, neq=(1 << 31) | 31, le=(1 << 31) | 32)
TAGS = {
    'strings': (3, 'str'), 'items': (4, 'itm'), 'troops': (5, 'trp'),
    'factions': (6, 'fac'), 'quests': (7, 'qst'), 'party_templates': (8, 'pt'),
    'parties': (9, 'p'), 'scenes': (10, 'scn'), 'mission_templates': (11, 'mt'),
    'game_menus': (12, 'mnu'), 'scripts': (13, 'script'), 'particle_systems': (14, 'psys'),
    'scene_props': (15, 'spr'), 'sounds': (16, 'snd'), 'map_icons': (18, 'icon'),
    'skills': (19, 'skl'), 'meshes': (20, 'mesh'), 'presentations': (21, 'prsnt'),
    'tracks': (23, 'track'), 'tableaus': (24, 'tableau'), 'animations': (25, 'anim'),
}
MASK = (1 << 56) - 1
CONTROL = {4, 5, 6, 7, 11, 12, 16, 17}


def walk(data):
    if isinstance(data, Block):
        yield from data
    elif isinstance(data, (tuple, list)):
        for value in data:
            yield from walk(value)


def profile(data):
    raw = tagged = 0
    for op, *args in walk(list(data.values())):
        if op & 0x3fffffff == 1 and args:
            tag = args[0] >> 56
            raw += tag == 0
            tagged += tag == 13
    mode = ('Mixed' if tagged else 'NW') if raw else ('Native' if tagged else 'Unknown')
    return mode, raw, tagged


class Symbols:
    def __init__(self, data, mode):
        self.mode = mode
        self.reverse = {}
        self.values = {}
        self.stats = Counter()
        self.unknown = Counter()
        for key, (tag, prefix) in TAGS.items():
            for i, row in enumerate(data.get(key, [])):
                label = prefix + '_' + row[0]
                self.register(label, (tag << 56) + i, tag != 3)
        for i, name in enumerate(data.get('variables', [])):
            self.register('$' + name, (2 << 56) + i)
        for i, (_, text) in enumerate(data.get('quick_strings', [])):
            self.register('@' + text, (22 << 56) + i)

    def register(self, label, value, can_be_raw=False):
        if label in self.values:  # Duplicate IDs stay numeric past the first match.
            return
        prefix = label.split('_', 1)[0]
        if can_be_raw:
            raw = value & MASK
            # Mixed mods can use both representations for the very same object.
            plain = label if self.mode == 'NW' else 'raw:' + label
            typed = 'tag:' + label if self.mode == 'NW' else label
            self.values[plain] = raw
            self.reverse[prefix, raw] = plain
            label = typed
        self.values[label] = value
        self.reverse[value] = label

    def resolve(self, value):
        if type(value) is int:
            return value
        if isinstance(value, str):
            if re.fullmatch(r':local_[0-9]+', value):
                idx = int(value[7:])
                if idx <= MASK:
                    return (17 << 56) | idx
            if value in self.values:
                return self.values[value]
        raise ValueError(f'Invalid operand or unresolved reference {str(value)[:100]!r}')

    def arg(self, opcode, position, value):
        tag = value >> 56
        if tag == 1 and value & MASK < 128:
            return f'reg{value & MASK}'
        if tag == 17:
            return repr(f':local_{value & MASK}')
        if tag > 0:
            label = self.reverse.get(value)
            if label is not None:
                self.stats['tagged_refs'] += 1
                return repr(label)
            self.stats['unresolved'] += 1
        if tag == 0 and (opcode, position) in HINTS:
            prefix = HINTS[opcode, position]
            if prefix in ('s', 'pos') and f'{prefix}{value}' in NAMES:
                return f'{prefix}{value}'
            label = self.reverse.get((prefix, value))
            if label:
                self.stats['raw_refs'] += 1
                if opcode == 1:
                    self.stats['raw_calls_resolved'] += 1
                return repr(label)
            if opcode == 1:
                self.stats['unresolved_calls'] += 1
        return str(value)

    def operation(self, statement):
        code, *args = statement
        self.stats['operations'] += 1
        base = code & 0x3fffffff
        if base not in OPS or not 0 <= code <= 0xffffffff:
            self.unknown[code] += 1
            return repr(statement)
        parts = []
        if code & 0x80000000:
            parts.append('neg')
        if code & 0x40000000:
            parts.append('this_or_next')
        parts.append(OPS[base])
        values = [self.arg(base, i, v) for i, v in enumerate(args)]
        return '(' + ', '.join([' | '.join(parts)] + values) + (',' if not args else '') + ')'

    def render(self, value, level=1):
        if isinstance(value, Timer):
            return TIMERS.get(value, repr(float(value)))
        if not isinstance(value, (tuple, list)):
            return repr(value)
        start, end = ('(', ')') if isinstance(value, tuple) else ('[', ']')
        if not value:
            return start + end
        lines = []
        pad = '    ' * level
        if isinstance(value, Block):
            depth = 0
            for op in value:
                key = op[0] & 0x3fffffff
                if key in (3, 5):
                    depth = max(0, depth - 1)
                lines.append('    ' * min(depth, 24) + self.operation(op))
                if key in CONTROL:
                    depth += 1
        else:
            lines = [self.render(entry, level + int(isinstance(value, list))) for entry in value]
            if isinstance(value, tuple):
                return '(' + ', '.join(lines) + (',' if len(value) == 1 else '') + ')'
            if sum(map(len, lines)) < 100 and not any('\n' in line for line in lines):
                return '[' + ', '.join(lines) + ']'
        return start + '\n' + ''.join(pad + '    ' + line + ',\n' for line in lines) + pad + end

    def export(self, file, var, rows, fields):
        with file.open('w', encoding='utf8', newline='\n') as stream:
            stream.write('# -*- coding: utf-8 -*-\n# Napoleonic & Warband - Decompiler | ' + self.mode + '\n')
            stream.write('# ' + fields + '\nfrom wb_symbols import *\n\n' + var + ' = [\n')
            for i, row in enumerate(rows):
                stream.write(f'    # {i}\n    {self.render(row)},\n')
            stream.write(']\n')


def constants(path):
    path.write_text('# Numeric API for editors. The compiler uses its built-in dictionary.\n'
                    + ''.join(f'{name} = {value!r}\n' for name, value in NAMES.items()), encoding='utf8')


def literal(node):
    if isinstance(node, ast.Constant) and type(node.value) in (str, float, int):
        if isinstance(node.value, float) and not math.isfinite(node.value):
            raise ValueError(f'Non-finite value at line {node.lineno}')
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        n = literal(node.operand)
        if type(n) in (float, int):
            return -n if isinstance(node.op, ast.USub) else n
    if isinstance(node, ast.Name) and node.id in NAMES:
        return NAMES[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return literal(node.left) | literal(node.right)
    if isinstance(node, ast.Tuple):
        return tuple(literal(n) for n in node.elts)
    if isinstance(node, ast.List):
        return [literal(n) for n in node.elts]
    raise ValueError(f'Unsupported expression at line {node.lineno}')


def read_python(path, variable):
    body = ast.parse(path.read_text(encoding='utf-8-sig'), filename=path.name).body
    if body and isinstance(body[0], ast.ImportFrom):
        imp = body.pop(0)
        if imp.module != 'wb_symbols' or imp.level or len(imp.names) != 1 or imp.names[0].name != '*':
            raise ValueError('Unexpected import')
    if len(body) != 1 or not isinstance(body[0], ast.Assign):
        raise ValueError(f'Expected exactly one assignment to {variable}')
    assign = body[0]
    if len(assign.targets) != 1 or getattr(assign.targets[0], 'id', None) != variable:
        raise ValueError(f'Expected variable {variable}')
    if not isinstance(assign.value, ast.List):
        raise ValueError('Expected a list')
    return literal(assign.value)
