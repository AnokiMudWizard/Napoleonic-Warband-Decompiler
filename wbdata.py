"""Editable Warband records without operation blocks. See FIELDS for tuple layouts."""

from wbcore import number as _number, word as _token


FIELDS = {
    "troops": "id, name, plural, flags, scene, reserved, faction, items [item or (item, modifier)], (str, agi, int, cha, level), proficiencies[7], skills [(index, level)], face1, face2, image, upgrade1, upgrade2",
    "factions": "id, name, flags, coherence, relations [(faction, value)], ranks, color",
    "parties": "id, name, flags, menu, template, faction, personality, behavior, target, (x, y), members [(troop, count, flags[, wounded])], bearing (radians)[, nonstandard header]",
    "party_templates": "id, name, flags, menu, faction, personality, stacks [(troop, min, max, flags) or () for an empty slot]",
    "skills": "id, name, flags, max_level, description",
    "quests": "id, name, flags, description",
    "scenes": "id, flags, mesh, body, min_xy, max_xy, water, terrain_code, passages, chests, outer_terrain[, display_id]",
    "skins": "id, flags, body, calf, hands, head, face_keys, hair_meshes, beard_meshes, hair_textures, beard_textures, face_textures, voices, skeleton, scale, blood1, blood2, constraints",
}


def _line(*tokens):
    return " ".join(map(str, tokens))


def _ints(r, size):
    return tuple(r.i() for _ in range(size))


def _fixed(data, size, name):
    if len(data) != size:
        raise ValueError(f"{name} — expected {size} values, got {len(data)}")
    return data


def _pack(words, bits):
    acc = 0
    for word in words:
        if not 0 <= word < (1 << bits):
            raise ValueError(f"Value {word} does not fit in an unsigned {bits}-bit field")
        acc = (acc << bits) | word
    return acc


def _face_words(key):
    if not 0 <= key < 1 << 256:
        raise ValueError("Expected an unsigned 256-bit face key")
    return [(key >> i) & ((1 << 64) - 1) for i in (192, 128, 64, 0)]


def _read_troops(r):
    rows = []
    for _ in range(r.count()):
        ident, name, plural, image = r.id("trp_"), r.text(), r.text(), r.take()
        flags, scene, reserved, faction, upgrade1, upgrade2 = _ints(r, 6)
        inventory = []
        for _ in range(64):
            item, modifier = r.i(), r.i()
            inventory.append((item, modifier) if modifier else item)
        while inventory and inventory[-1] == -1:
            inventory.pop()
        attrs, profs = _ints(r, 5), _ints(r, 7)
        # Six little-endian 32-bit words encode 48 skills. Face words go high first.
        bits = _pack(reversed(_ints(r, 6)), 32)
        skills = [(i, (bits >> (4 * i)) & 15) for i in range(48) if (bits >> (4 * i)) & 15]
        faces = [_pack(_ints(r, 4), 64) for _ in range(2)]
        rows.append((ident, name, plural, flags, scene, reserved, faction, inventory,
                     attrs, profs, skills, *faces, image, upgrade1, upgrade2))
    return rows


def _write_troops(rows, meta):
    lines = [str(len(rows))]
    for (ident, name, plural, flags, scene, reserved, faction, inventory, attrs,
         profs, skills, face1, face2, image, upgrade1, upgrade2) in rows:
        lines.append(_line("trp_" + ident, _token(name), _token(plural), image, flags,
                           scene, reserved, faction, upgrade1, upgrade2))
        if len(inventory) > 64:
            raise ValueError(f"trp_{ident} — inventory exceeds 64 slots")
        slots = [(item, 0) if isinstance(item, int) else item for item in inventory]
        slots.extend([(-1, 0)] * (64 - len(slots)))
        lines.append(" ".join(f"{item} {mod}" for item, mod in slots))
        lines.append(_line(*_fixed(attrs, 5, "attributes")))
        lines.append(_line(*_fixed(profs, 7, "proficiencies")))
        levels = [0] * 48
        seen = set()
        for index, value in skills:
            if not 0 <= index < 48 or index in seen:
                raise ValueError(f"trp_{ident} — invalid or duplicate skill {index}")
            seen.add(index)
            levels[index] = value
        bits = _pack(reversed(levels), 4)
        lines.append(_line(*[(bits >> shift) & 0xFFFFFFFF for shift in range(0, 192, 32)]))
        lines.append(_line(*_face_words(face1), *_face_words(face2)))
        lines.append("")
    return "\n".join(lines) + "\n"


def _read_factions(r):
    n = r.count()
    rows, matrix = [], []
    for i in range(n):
        ident, name, flags, color = r.id("fac_"), r.text(), r.i(), r.i()
        matrix.append([r.f() for _ in range(n)])
        ranks = [r.text() for _ in range(r.count())]
        rows.append((ident, name, flags, matrix[i][i], [], ranks, color))
    # The standard compiler mirrors each relation. Retain both directions for
    # a custom compiler and numeric references if identifiers are ambiguous.
    directed = any(matrix[i][j] != matrix[j][i] for i in range(n) for j in range(i))
    if directed:
        r.meta["directed"] = True
    unique = len({row[0] for row in rows}) == n
    for i, row in enumerate(rows):
        for j in range(n if directed else i):
            if i != j and matrix[i][j]:
                row[4].append((rows[j][0] if unique else j, matrix[i][j]))
    return rows


def _write_factions(rows, meta):
    n = len(rows)
    ids = {row[0]: i for i, row in enumerate(rows)}
    matrix = [{} for _ in rows]
    for i, row in enumerate(rows):
        matrix[i][i] = row[3]
        for target, relation in row[4]:
            j = ids.get(target, target)
            if not isinstance(j, int) or not 0 <= j < n or j in matrix[i]:
                raise ValueError(f"fac_{row[0]} — unknown or duplicate relation with {target}")
            matrix[i][j] = relation
            if not meta.get("directed"):
                matrix[j][i] = relation
    lines = [str(n)]
    for i, (ident, name, flags, _, _, ranks, color) in enumerate(rows):
        lines.append(_line("fac_" + ident, _token(name), flags, color))
        lines.append(" ".join(_number(matrix[i].get(j, 0)) for j in range(n)))
        lines.append(_line(len(ranks), *map(_token, ranks)))
    return "\n".join(lines) + "\n"


def _read_parties(r):
    count = r.count()
    if r.count() != count:
        raise ValueError("Inconsistent counts in parties.txt")
    rows = []
    for i in range(count):
        marker = _ints(r, 3)
        ident, name = r.id("p_"), r.text()
        flags, menu, template, faction, personality, alt, behavior, target, other = _ints(r, 9)
        locations = tuple(r.f() for _ in range(4))
        xy, z = (r.f(), r.f()), r.f()
        stacks = []
        for _ in range(r.count()):
            troop, size, wounded, stack_flags = _ints(r, 4)
            stack = (troop, size, stack_flags)
            stacks.append(stack + (wounded,) if wounded else stack)
        row = (ident, name, flags, menu, template, faction, personality, behavior,
               target, xy, stacks, r.f())
        extra = (marker, alt, other, locations, z)
        if extra != ((1, i, i), personality, target, xy * 2, 0.0):
            row += (extra,)
        rows.append(row)
    return rows


def _write_parties(rows, meta):
    lines = [_line(len(rows), len(rows))]
    for i, row in enumerate(rows):
        (ident, name, flags, menu, template, faction, personality, behavior,
         target, xy, stacks, bearing, *extra) = row
        _fixed(xy, 2, "position")
        marker, alt, other, locations, z = (1, i, i), personality, target, xy * 2, 0.0
        if extra:
            ((marker, alt, other, locations, z),) = extra
        parts = [*_fixed(marker, 3, "party index"), "p_" + ident, _token(name),
                 flags, menu, template, faction, personality, alt, behavior, target, other,
                 *map(_number, _fixed(locations, 4, "party locations")), *map(_number, xy),
                 "0.0" if z == 0 else _number(z), len(stacks)]
        for troop, size, stack_flags, *extra in stacks:
            wounded, = extra or [0]
            parts.extend((troop, size, wounded, stack_flags))
        lines.extend((_line(*parts), _number(bearing)))
    return "\n".join(lines) + "\n"


def _read_party_templates(r):
    rows = []
    for _ in range(r.count()):
        ident, name, stats = r.id("pt_"), r.text(), _ints(r, 4)
        stacks = []
        for _ in range(6):
            troop = r.i()
            stacks.append(() if troop == -1 else (troop, *_ints(r, 3)))
        while stacks and stacks[-1] == ():
            stacks.pop()
        rows.append((ident, name, *stats, stacks))
    return rows


def _write_party_templates(rows, meta):
    lines = [str(len(rows))]
    for ident, name, flags, menu, faction, personality, stacks in rows:
        if len(stacks) > 6:
            raise ValueError(f"pt_{ident} — more than six troop stacks")
        parts = ["pt_" + ident, _token(name), flags, menu, faction, personality]
        for stack in stacks:
            parts.extend((-1,) if stack is None or stack == () else _fixed(stack, 4, "stack"))
        parts.extend([-1] * (6 - len(stacks)))
        lines.append(_line(*parts))
    return "\n".join(lines) + "\n"


def _read_skills(r):
    return [(r.id("skl_"), r.text(), r.i(), r.i(), r.text()) for _ in range(r.count())]


def _read_quests(r):
    return [(r.id("qst_"), r.text(), r.i(), r.text()) for _ in range(r.count())]


def _descriptions(rows, prefix, width):
    lines = [str(len(rows))]
    for ident, name, *stats, description in rows:
        lines.append(_line(prefix + ident, _token(name), *_fixed(stats, width, prefix),
                           _token(description)))
    return "\n".join(lines) + "\n"


def _write_skills(rows, meta):
    return _descriptions(rows, "skl_", 2)


def _write_quests(rows, meta):
    return _descriptions(rows, "qst_", 1)


def _read_scenes(r):
    rows = []
    for _ in range(r.count()):
        ident, display = r.id("scn_"), r.take()
        flags, mesh, body = r.i(), r.take(), r.take()
        low, high = (r.f(), r.f()), (r.f(), r.f())
        water, terrain = r.f(), r.take()
        passages = [r.i() for _ in range(r.count())]
        chests = [r.i() for _ in range(r.count())]
        row = (ident, flags, mesh, body, low, high, water, terrain, passages, chests, r.take())
        rows.append(row if display == ident else row + (display,))
    return rows


def _write_scenes(rows, meta):
    lines = [str(len(rows))]
    for ident, flags, mesh, body, low, high, water, terrain, passages, chests, outer, *label in rows:
        display, = label or [ident]
        bounds = (*_fixed(low, 2, "min_xy"), *_fixed(high, 2, "max_xy"), water)
        lines.extend((_line("scn_" + ident, display, flags, mesh, body, *map(_number, bounds), terrain),
                      _line(len(passages), *passages), _line(len(chests), *chests), str(outer)))
    return "\n".join(lines) + "\n"


def _read_skins(r):
    rows = []
    for _ in range(r.count()):
        ident, flags = r.take(), r.i()
        meshes = [r.take() for _ in range(4)]
        keys = [(r.id("skinkey_"), r.i(), r.i(), r.f(), r.f(), r.text())
                for _ in range(r.count())]
        hair = [[r.take() for _ in range(r.count())] for _ in range(4)]
        textures = []
        for _ in range(r.count()):
            texture, color, mats, colors = r.take(), r.i(), r.count(), r.count()
            textures.append((texture, color, [r.take() for _ in range(mats)],
                             [r.i() for _ in range(colors)]))
        voices = [(r.i(), r.take()) for _ in range(r.count())]
        skeleton, scale, blood1, blood2 = r.take(), r.f(), r.i(), r.i()
        constraints = [(r.f(), r.i(), *[(r.f(), r.i()) for _ in range(r.count())])
                       for _ in range(r.count())]
        rows.append((ident, flags, *meshes, keys, *hair, textures, voices, skeleton,
                     scale, blood1, blood2, constraints))
    return rows


def _write_skins(rows, meta):
    lines = [str(len(rows))]
    for (ident, flags, body, calf, hands, head, keys, hair, beards, hair_tex, beard_tex,
         textures, voices, skeleton, scale, blood1, blood2, constraints) in rows:
        parts = [head, len(keys)]
        for key, index, mode, start, end, label in keys:
            parts.extend(("skinkey_" + key, index, mode, _number(start), _number(end), _token(label)))
        lines.extend((_line(ident, flags), _line(body, calf, hands), _line(*parts),
                      str(len(hair)), _line(*hair), str(len(beards)), *beards,
                      _line(len(hair_tex), *hair_tex), _line(len(beard_tex), *beard_tex)))
        parts = [len(textures)]
        for texture, color, mats, colors in textures:
            parts.extend((texture, color, len(mats), len(colors), *mats, *colors))
        lines.extend((_line(*parts), _line(len(voices), *[_line(i, sound) for i, sound in voices]),
                      _line(skeleton, _number(scale)), _line(blood1, blood2), str(len(constraints))))
        for value, comparison, *pairs in constraints:
            lines.append(_line(_number(value), comparison, len(pairs),
                               *[_line(_number(weight), key) for weight, key in pairs]))
    return "\n".join(lines) + "\n"


FORMATS = {
    "troops.txt": ("troops", 2, _read_troops, _write_troops),
    "factions.txt": ("factions", 1, _read_factions, _write_factions),
    "parties.txt": ("parties", 1, _read_parties, _write_parties),
    "party_templates.txt": ("party_templates", 1, _read_party_templates, _write_party_templates),
    "skills.txt": ("skills", 0, _read_skills, _write_skills),
    "quests.txt": ("quests", 1, _read_quests, _write_quests),
    "scenes.txt": ("scenes", 1, _read_scenes, _write_scenes),
    "skins.txt": ("skins", 1, _read_skins, _write_skins),
}
