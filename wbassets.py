"""Editable Warband resource tables. Only TXT references are read, never media."""

import re
from wbcore import number as _number, word as _word


FIELDS = {
    "animations": "id, flags, master_flags, *(duration, resource, first, last, sequence_flags, packed, offset_xyz, progress). Keep engine slot order.",
    "meshes": "id, flags, resource, x, y, z, rot_x, rot_y, rot_z, scale_x, scale_y, scale_z",
    "sounds": "id, flags, samples [filename or [filename, variation[, explicit_index]]]",
    "tracks": "generated_id, filename, start_flags, combined_continue_flags",
    "particle_systems": "id, flags, mesh, rate, lifetime, damping, gravity, turbulence_size, turbulence_strength, two (time, value) keys each for alpha/red/green/blue/size, box_xyz, velocity_xyz, randomness, angular_speed, angular_damping",
    "postfx_params": "id, flags, tonemap, hdr_params[4], bloom_params[4], lighting_params[4]",
    "strings": "id, text",
    "quick_strings": "id, text",
    "info_pages": "id, title, body",
}


def _vector(r, size):
    return tuple(r.f() for _ in range(size))


def _floats(values, size):
    if len(values) != size:
        raise ValueError(f"{size} composantes attendues, reçu {len(values)}")
    return " ".join(map(_number, values))


def _table(rows, lines):
    return "\n".join([str(len(rows)), *lines]) + "\n"


def _strings(prefix):
    def read(r):
        return [(r.id(prefix), r.text()) for _ in range(r.count())]

    def write(rows, meta):
        return _table(rows, (f"{prefix}{name} {_word(text)}" for name, text in rows))

    return read, write


def read_pages(r):
    return [(r.id("ip_"), r.text(), r.text()) for _ in range(r.count())]


def write_pages(rows, meta):
    return _table(rows, (f"ip_{name} {_word(title)} {_word(body)}" for name, title, body in rows))


def read_meshes(r):
    return [(r.id("mesh_"), r.i(), r.take(), *_vector(r, 9)) for _ in range(r.count())]


def write_meshes(rows, meta):
    return _table(rows, (f"mesh_{name} {flags} {_word(mesh)} {_floats(transform, 9)}"
                         for name, flags, mesh, *transform in rows))


def read_actions(r):
    rows = []
    for _ in range(r.count()):
        name, flags, master = r.take(), r.i(), r.i()
        sequences = [(r.f(), r.take(), r.i(), r.i(), r.i(), r.i(), _vector(r, 3), r.f())
                     for _ in range(r.count())]
        rows.append((name, flags, master, *sequences))
    return rows


def write_actions(rows, meta):
    lines = []
    for name, flags, master, *sequences in rows:
        lines.append(f" {name} {flags} {master}  {len(sequences)}")
        for duration, resource, first, last, bits, packed, offset, progress in sequences:
            lines.append(f"  {_number(duration)} {resource} {first} {last} {bits} {packed} "
                         f"{_floats(offset, 3)}  {_number(progress)}")
    return _table(rows, lines)


def read_music(r):
    # TXT keeps the filename and two masks, but no track ID. Keep the second
    # mask verbatim: the original OR operands cannot be recovered in general.
    rows = []
    for index in range(r.count()):
        filename = r.take()
        stem = filename.rsplit(".", 1)[0].lower()
        slug = re.sub("[^a-z0-9]+", "_", stem).strip("_")
        rows.append((f"{index:03d}_{slug}", filename, r.i(), r.i()))
    return rows


def write_music(rows, meta):
    return _table(rows, (f"{filename} {start} {combined}"
                         for _, filename, start, combined in rows))


def read_sounds(r):
    samples = [(r.take(), r.i()) for _ in range(r.count())]
    filenames = {name for name, _ in samples}
    duplicates = len(filenames) != len(samples)
    first_use = {}
    rows = []
    for _ in range(r.count()):
        name, flags, files = r.id("snd_"), r.i(), []
        for _ in range(r.count()):
            index, variation = r.i(), r.i()
            if not 0 <= index < len(samples):
                raise ValueError(f"snd_{name} : échantillon {index} hors table")
            filename = samples[index][0]
            first_use.setdefault(filename, flags)
            if duplicates:
                files.append([filename, variation, index])
            else:
                files.append([filename, variation] if variation else filename)
        rows.append((name, flags, files))
    # Normal compiler order is first use, with the flags of that first group.
    # A hand-edited file may have duplicates, unused samples or custom flags.
    if list(first_use.items()) != samples:
        r.meta["sample_table"] = samples
    return rows


def write_sounds(rows, meta):
    samples = list(meta.get("sample_table", []))
    index = {name: i for i, (name, _) in enumerate(samples)}
    groups = []
    for name, flags, files in rows:
        fields = [f"snd_{name}", str(flags), str(len(files))]
        for sample in files:
            if isinstance(sample, str):
                filename, variation = sample, 0
            elif len(sample) == 3:
                filename, variation, pos = sample
                if not 0 <= pos < len(samples) or samples[pos][0] != filename:
                    raise ValueError(f"snd_{name} : référence audio incohérente à l'indice {pos}")
                fields.extend((str(pos), str(variation)))
                continue
            else:
                filename, variation = sample
            if filename not in index:
                index[filename] = len(samples)
                samples.append((filename, flags))
            fields.extend((str(index[filename]), str(variation)))
        groups.append(" ".join(fields))
    return (_table(samples, (f" {name} {flags}" for name, flags in samples))
            + _table(rows, groups))


def read_particles(r):
    rows = []
    for _ in range(r.count()):
        header = (r.id("psys_"), r.i(), r.take(), r.i(), *_vector(r, 5))
        # Two keyframes per channel (alpha, red, green, blue and size).
        keys = [_vector(r, 2) for _ in range(10)]
        rows.append((*header, *keys, _vector(r, 3), _vector(r, 3), *_vector(r, 3)))
    return rows


def write_particles(rows, meta):
    lines = []
    for row in rows:
        name, flags, mesh, rate = row[:4]
        lines.append(f"psys_{name} {flags} {mesh}  {rate} {_floats(row[4:9], 5)}")
        for i in range(9, 19, 2):
            lines.append(f"{_floats(row[i], 2)}   {_floats(row[i + 1], 2)}")
        box, velocity, random, speed, damping = row[19:]
        lines.append(f"{_floats(box, 3)}   {_floats(velocity, 3)}   {_number(random)}")
        lines.append(f"{_number(speed)} {_number(damping)}")
    return _table(rows, lines)


def read_postfx(r):
    return [(r.id("pfx_"), r.i(), r.i(), _vector(r, 4), _vector(r, 4), _vector(r, 4))
            for _ in range(r.count())]


def write_postfx(rows, meta):
    return _table(rows, (f"pfx_{name} {flags} {mode}  {_floats(a, 4)}  "
                         f"{_floats(b, 4)}  {_floats(c, 4)}"
                         for name, flags, mode, a, b, c in rows))


FORMATS = {
    "actions.txt": ("animations", 0, read_actions, write_actions),
    "meshes.txt": ("meshes", 0, read_meshes, write_meshes),
    "sounds.txt": ("sounds", 3, read_sounds, write_sounds),
    "music.txt": ("tracks", 0, read_music, write_music),
    "particle_systems.txt": ("particle_systems", 1, read_particles, write_particles),
    "postfx.txt": ("postfx_params", 1, read_postfx, write_postfx),
    "strings.txt": ("strings", 1, *_strings("str_")),
    "quick_strings.txt": ("quick_strings", 0, *_strings("qstr_")),
    "info_pages.txt": ("info_pages", 1, read_pages, write_pages),
}
