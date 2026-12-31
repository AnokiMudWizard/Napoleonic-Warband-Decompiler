"""Warband 1.x tables containing scripting bytecode."""
from wbcore import word, number


class Block(list):
    """Distinguishes operations from other nested arrays during export."""


class Timer(float):
    """First trigger interval or re-arm value, possibly a named event."""


# call_script with either, both or neither of neg and this_or_next.
_CALLS = {1 | (flags << 30) for flags in range(4)}


def _record_unusual_call(r, args):
    # Keep pre-existing anomalies when another part of the table is edited.
    # Raw script indices, registers, variables and unknown extension tags are
    # valid here. Only reject known non-script object types in new calls.
    if not args:
        issue = "missing target"
    else:
        tag = args[0] >> 56
        if not 3 <= tag <= 25 or tag in (13, 17):
            return
        issue = f"non-script target {args[0]} (tag {tag})"
    issues = r.meta.setdefault("call_issues", {})
    issues[issue] = issues.get(issue, 0) + 1


def block(r):
    code = Block()
    for _ in range(r.count()):
        op = r.i()
        statement = (op, *(r.i() for _ in range(r.count())))
        if op in _CALLS:
            _record_unusual_call(r, statement[1:])
        code.append(statement)
    return code


def pack(code, symbols):
    seq = [str(len(code))]
    for op, *args in code:
        if type(op) != int:
            raise ValueError("expected an integer opcode")
        # A wrong object name can otherwise become a valid raw script index,
        # even leaving every byte unchanged (e.g. item 0 and script 0).
        if (op in _CALLS and args and isinstance(args[0], str)
                and not args[0].startswith(("script_", "raw:script_"))
                and symbols.resolve(args[0]) >> 56 == 0):
            raise ValueError(f"call_script: expected a script target, got {args[0]!r}")
        seq.extend((str(op), str(len(args))))
        seq.extend(str(symbols.resolve(x)) for x in args)
    return ' '.join(seq)


def simple(r):
    return [(Timer(r.f()), block(r)) for _ in range(r.count())]


def full(r):
    return [(Timer(r.f()), r.f(), Timer(r.f()), block(r), block(r)) for _ in range(r.count())]


def triggers(rows, symbols, timed=False):
    lines = [str(len(rows))]
    if timed:
        for tick, delay, reset, cond, code in rows:
            lines.append(f'{number(tick)} {number(delay)} {number(reset)}  {pack(cond, symbols)}  {pack(code, symbols)} ')
    else:
        for tick, code in rows:
            lines.append(f'{number(tick)}  {pack(code, symbols)} ')
    return '\n'.join(lines) + '\n'


def read_script(r):
    name, timing = r.take(), r.f()
    return (name, block(r)) if timing == -1 else (name, timing, block(r))


def script(row, s):
    if len(row) == 2:
        name, code = row
        timing = '-1'
    else:
        name, timing, code = row
        timing = number(timing)
    return f'{name} {timing}\n {pack(code, s)} \n'


def read_mission(r):
    name, alias = r.id('mst_'), r.take()
    flags, kind, desc = r.i(), r.i(), r.text()
    entries = [(*(r.i() for _ in range(5)), [r.i() for _ in range(r.count())])
               for _ in range(r.count())]
    data = (name, flags, kind, desc, entries, full(r))
    return data if name == alias else (*data, alias)


def mission(row, s):
    name, flags, kind, desc, groups, events, *alias = row
    if len(alias) > 1:
        raise ValueError("invalid mission alias")
    out = f'mst_{name} {alias[0] if alias else name} {flags}  {kind}\n{word(desc)} \n\n{len(groups)} '
    for entry, spawn, override, ai, count, items in groups:
        out += f'{entry} {spawn} {override} {ai} {count} {len(items)}  '
        out += ''.join(f'{x} ' for x in items) + '\n'
    return out + triggers(events, s, True) + '\n\n'


def read_menu(r):
    data = r.id('menu_'), r.i(), r.text(), r.take(), block(r)
    choices = [(r.id('mno_'), block(r), r.text(), block(r), r.text()) for _ in range(r.count())]
    return (*data, choices)


def menu(row, s):
    name, flags, text, mesh, code, choices = row
    head = f'menu_{name} {flags} {word(text)} {mesh} {pack(code, s)} {len(choices)}\n'
    return head + ''.join(
        f' mno_{k}  {pack(cond, s)}  {word(t)}  {pack(action, s)}  {word(door)} '
        for k, cond, t, action, door in choices) + '\n'


def read_dialog(r):
    return (r.take(), r.i(), r.i(), block(r), r.text(), r.i(), block(r), r.take())


def dialog(row, s):
    name, speaker, start, cond, text, end, action, voice = row
    return f'{name} {speaker} {start}  {pack(cond,s)} {word(text)}  {end}  {pack(action,s)} {voice} \n'


def read_item(r):
    name, label, plural = r.id('itm_'), r.text(), r.text()
    meshes = [(r.take(), r.i()) for _ in range(r.count())]
    flags, caps, price, modifiers = r.i(), r.i(), r.i(), r.i()
    stats = (r.f(), *(r.i() for _ in range(12)))
    factions = [r.i() for _ in range(r.count())]
    return name, label, plural, meshes, flags, caps, price, modifiers, stats, factions, simple(r)


def item(row, s):
    name, label, plural, meshes, flags, caps, price, mods, stats, factions, events = row
    if len(stats) != 13:
        raise ValueError(f'itm_{name} must have 13 stats')
    line = f' itm_{name} {word(label)} {word(plural)} {len(meshes)} '
    line += ''.join(f' {mesh} {mask} ' for mesh, mask in meshes)
    line += f' {flags} {caps} {price} {mods} {number(stats[0])} ' + ' '.join(map(str, stats[1:]))
    line += f'\n {len(factions)}\n'
    if factions:
        line += ''.join(f' {fac}' for fac in factions) + '\n'
    return line + triggers(events, s) + '\n'


def read_tableau(r):
    return (r.id('tab_'), r.i(), r.take(), *(r.i() for _ in range(6)), block(r))


def tableau(row, s):
    name, flags, material, w, h, x, y, x2, y2, code = row
    return f'tab_{name} {flags} {material} {w} {h} {x} {y} {x2} {y2} {pack(code,s)} \n'


def read_icon(r):
    return (r.take(), r.i(), r.take(), r.f(), r.i(), r.f(), r.f(), r.f(), simple(r))


def icon(row, s):
    name, flags, mesh, scale, sound, x, y, z, events = row
    return f'{name} {flags} {mesh} {number(scale)} {sound} {number(x)} {number(y)} {number(z)} ' + triggers(events, s) + '\n\n'


def read_prop(r):
    return r.id('spr_'), r.i(), r.i(), r.take(), r.take(), simple(r)


def prop(row, s):
    name, flags, hp, mesh, collision, events = row
    return f'spr_{name} {flags} {hp} {mesh} {collision} ' + triggers(events, s) + '\n\n'


def read_presentation(r):
    return r.id('prsnt_'), r.i(), r.i(), simple(r)


def presentation(row, s):
    name, flags, mesh, events = row
    return f'prsnt_{name} {flags} {mesh} ' + triggers(events, s) + '\n\n'


def table(name, version, read, write):
    def decode(r):
        return [read(r) for _ in range(r.count())]

    def encode(rows, meta):
        s = meta['symbols']
        return f'{len(rows)}\n' + ''.join(write(row, s) for row in rows)
    return name, version, decode, encode


def names(r):
    return [r.take() for _ in range(r.remaining)]


def lines(rows, meta):
    return ''.join(t + '\n' for t in rows)


FORMATS = {
    'scripts.txt': table('scripts', 1, read_script, script),
    'mission_templates.txt': table('mission_templates', 1, read_mission, mission),
    'presentations.txt': table('presentations', 1, read_presentation, presentation),
    'scene_props.txt': table('scene_props', 1, read_prop, prop),
    'menus.txt': table('game_menus', 1, read_menu, menu),
    'conversation.txt': table('dialogs', 2, read_dialog, dialog),
    'item_kinds1.txt': table('items', 3, read_item, item),
    'map_icons.txt': table('map_icons', 1, read_icon, icon),
    'tableau_materials.txt': table('tableaus', 0, read_tableau, tableau),
    'simple_triggers.txt': ('simple_triggers', 1, simple, lambda rows, m: triggers(rows, m['symbols'])),
    'triggers.txt': ('triggers', 1, full, lambda rows, m: triggers(rows, m['symbols'], True)),
    'variables.txt': ('variables', 0, names, lines),
    'dialog_states.txt': ('dialog_states', 0, names, lines),
}

FIELDS = {
    'scripts': 'id, [interval,] operations',
    'mission_templates': 'id, flags, type, description, [(entry, spawn, override, ai, count, items)], triggers[, alias]',
    'presentations': 'id, flags, background_mesh, simple_triggers',
    'scene_props': 'id, flags, hit_points, mesh, collision_mesh, simple_triggers',
    'game_menus': 'id, flags, text, mesh, operations, [(option, conditions, text, consequences, door)]',
    'dialogs': 'id, speaker, state_in, conditions, text, state_out, consequences, voiceover',
    'items': 'id, name, plural, [(mesh, mask)], flags, capabilities, value, modifiers, (weight, abundance, head, body, legs, difficulty, hp, speed, missile_speed, length, ammo, thrust, swing), factions, simple_triggers',
    'map_icons': 'id, flags, mesh, scale, sound, x, y, z, simple_triggers',
    'tableaus': 'id, flags, material, width, height, min_x, min_y, max_x, max_y, operations',
    'simple_triggers': 'interval_or_event, operations',
    'triggers': 'interval_or_event, delay, rearm, conditions, consequences',
    'variables': 'global variable name, in index order',
    'dialog_states': 'dialog state, in index order',
}
