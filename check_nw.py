"""Independent script audit against the unexecuted NW 1.210 source archive."""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile

from make_catalog import ARCHIVE
from wbsymbols import read_python


def compare(archive, project):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVE:
        raise ValueError('The NW archive does not match the 1.210 reference archive')
    with zipfile.ZipFile(archive) as z:
        def get(name):
            path, = [p for p in z.namelist() if p.endswith('/mm dev - MS/' + name + '.py')]
            return z.read(path).decode('latin1').replace('\r', '')
        header = get('header_operations')
        code = get('module_scripts')
    ops = {k: int(x, 0) for k, x in re.findall(r'^(\w+)\s*=\s*(0x[\da-fA-F]+|\d+)\b', header, re.M)}
    for key, base in re.findall(r'^(\w+)\s*=\s*neg\s*\|\s*(\w+)', header, re.M):
        ops[key] = ops['neg'] | ops[base]

    def opcode(node):
        if isinstance(node, ast.Name):
            return ops[node.id]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return opcode(node.left) | opcode(node.right)
        raise ValueError(f'Unrecognized expression in the official source at line {node.lineno}')

    expected, = [node.value.elts for node in ast.parse(code).body
                 if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'scripts']
    generated = read_python(project / 'module_scripts.py', 'scripts')
    matched_ops = calls = 0
    for i, (src, dst) in enumerate(zip(expected, generated, strict=True)):
        if src.elts[0].value.lower() != dst[0]:
            raise ValueError(f'Script ID mismatch at index {i}')
        for j, (expr, statement) in enumerate(zip(src.elts[-1].elts, dst[-1], strict=True)):
            fields = expr.elts if isinstance(expr, ast.Tuple) else [expr]
            op = opcode(fields[0])
            if op != statement[0] or len(fields) != len(statement):
                raise ValueError(f'Opcode or argument count mismatch in script {i}, operation {j}')
            matched_ops += 1
            if op & 0x3fffffff == 1:
                if fields[1].value.lower() != statement[1]:
                    raise ValueError(f'Target mismatch in script {i}, operation {j}')
                calls += 1
    return dict(script_ids=len(generated), opcodes_and_arity=matched_ops, call_targets=calls)


if __name__ == '__main__':
    print(json.dumps(compare(*map(Path, sys.argv[1:])), indent=2))
