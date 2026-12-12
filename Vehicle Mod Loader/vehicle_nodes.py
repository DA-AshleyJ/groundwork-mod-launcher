"""Review and apply one-to-one GLB node matches without rewriting mesh buffers."""
import json
import re
import struct
from collections import defaultdict
from difflib import get_close_matches
from hashlib import sha256
from pathlib import Path

from stock_rigs import STOCK
from vehicle_uv import validate_texture_uvs
from vehicle_package import MAX_MODEL_JSON, WL19_PARTS, _json

AXLES = {'f': ('front',), 'm': ('middle', 'mid', 'centre', 'center'), 'r': ('rear', 'back')}
SIDES = {'l': 'left', 'r': 'right'}


def compact(name):
    return re.sub('[^a-z0-9]', '', name.casefold())


def spellings(target):
    yield compact(target)
    match = re.fullmatch(r'wheel_([fmr])([lr])', target)
    if match:
        a, s = match.groups()
        for axle in AXLES[a]:
            for side in (SIDES[s], s):
                for pair in (axle + side, side + axle):
                    yield 'wheel' + pair
                    yield pair + 'wheel'
        yield a + s + 'wheel'
        yield s + a + 'wheel'
        yield 'wheel' + s + a
    if target == 'blade':
        yield 'mouldboard'
        yield 'moldboard'
    if target == 'circle':
        yield 'bladecircle'
    if target == 'cabin':
        yield 'cab'


def parts(runtime):
    if runtime == 'wl19':
        return WL19_PARTS, ()
    if runtime not in STOCK:
        raise ValueError('Choose a stock vehicle type for node matching.')
    return STOCK[runtime][1:]


def header(stream, size):
    raw = stream.read(20)
    if len(raw) != 20 or struct.unpack_from('<4sII', raw) != (b'glTF', 2, size):
        raise ValueError('Choose a binary glTF 2.0 model.')
    length, kind = struct.unpack_from('<I4s', raw, 12)
    if kind != b'JSON' or not 0 < length <= MAX_MODEL_JSON or length % 4 or length + 28 > size:
        raise ValueError('Invalid GLB metadata size.')
    meta = stream.read(length)
    doc = _json(meta)
    if not isinstance(doc, dict) or not isinstance(doc.get('nodes'), list) or not doc['nodes']:
        raise ValueError('The GLB has no nodes.')
    if len(doc['nodes']) > 20000:
        raise ValueError('Group the model into fewer than 20,001 nodes before matching.')
    validate_texture_uvs(doc)
    return doc, sha256(raw + meta).hexdigest()


def grader_tyres(doc):
    """Hint only for six clusters of axis-aligned rubber shells on a common frame."""
    candidates = []
    parents = {i: p for p, node in enumerate(doc['nodes']) for i in node.get('children', [])}
    for i, node in enumerate(doc['nodes']):
        if 'mesh' not in node or any(k in node for k in ('translation', 'rotation', 'scale', 'matrix')):
            continue
        prim = doc['meshes'][node['mesh']]['primitives'][0]
        if 'material' not in prim:
            continue
        material = doc['materials'][prim['material']].get('name', '').casefold()
        if not any(k in material for k in ('rubber', 'tyre', 'tire')):
            continue
        acc = doc['accessors'][prim['attributes']['POSITION']]
        if 'min' not in acc or 'max' not in acc:
            continue
        bounds = list(zip(acc['min'], acc['max']))
        width, height, depth = [hi-lo for lo, hi in bounds]
        if height > 0 and .15 < width / height < .7 and abs(depth-height) < height*.035:
            candidates.append((height, i, [(lo+hi)/2 for lo, hi in bounds]))
    if not 6 <= len(candidates) <= 120:
        return {}
    diameter = max(c[0] for c in candidates)
    groups = []
    for height, i, centre in candidates:
        if height < .94 * diameter:
            continue
        for anchor, indices in groups:
            if max(abs(a-b) for a, b in zip(anchor, centre)) < diameter*.08:
                indices.append(i)
                break
        else:
            groups.append((centre, [i]))
    if len(groups) != 6 or len({parents.get(i) for _, ids in groups for i in ids}) != 1:
        return {}
    # The wider axle gap identifies the front. The stock frame has +X left.
    spans = [max(c[k] for c, _ in groups)-min(c[k] for c, _ in groups) for k in (1, 2)]
    if min(spans) > .15*diameter:
        return {}
    axis = 1 if spans[0] > spans[1] else 2
    groups.sort(key=lambda group: group[0][axis])
    a, b, c = [groups[i][0][axis] for i in (0, 2, 4)]
    if min(b-a, c-b) < .7*diameter or max(b-a, c-b) < 1.6*min(b-a, c-b):
        return {}
    if b-a < c-b:
        groups.reverse()
    result = {}
    for k, axle in enumerate('fmr'):
        left, right = sorted(groups[2*k:2*k+2], key=lambda group: -group[0][0])
        if abs(left[0][axis]-right[0][axis]) > diameter*.1 or left[0][0]-right[0][0] < diameter:
            return {}
        for side, (_, ids) in zip('lr', (left, right)):
            result['wheel_' + axle + side] = ids
    return result


def inspect_nodes(path, runtime):
    required, optional = parts(runtime)
    with Path(path).open('rb') as stream:
        size = stream.seek(0, 2)
        stream.seek(0)
        doc, identity = header(stream, size)
    names, keys = [], defaultdict(set)
    for i, node in enumerate(doc['nodes']):
        if not isinstance(node, dict) or not isinstance(node.get('name', ''), str):
            raise ValueError('Invalid GLB node name.')
        name = node.get('name', '')
        names.append(name[:120])
        if not name:
            continue
        # Standard exporter suffixes and namespaces. Never strip wheel numbers.
        base = re.sub(r'\.\d{3}$', '', re.split(r'[:|]', name)[-1], flags=re.ASCII)
        for value in (name, base, re.sub(r'(?i)(?:[ ._-]mesh)$', '', base)):
            if compact(value):
                keys[compact(value)].add(i)
    try:
        tyres = grader_tyres(doc) if runtime == 'stock-motor-grader' else {}
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, OverflowError):
        tyres = {}
    rows, used = [], set()
    all_parts = required + optional
    exact = defaultdict(list)
    for i, node in enumerate(doc['nodes']):
        exact[node.get('name')].append(i)
    for target in all_parts:
        options = set().union(*(keys[k] for k in spellings(target)))
        if len(exact[target]) == 1:
            index, status = exact[target][0], 'Exact'
        elif len(options) == 1:
            index, status = next(iter(options)), 'Rename'
        else:
            index, status = -1, 'Choose' if options else 'Missing'
            if not options and len(compact(target)) >= 5:
                nearby = get_close_matches(compact(target), [k for k in keys if 3 <= len(k) <= 80],
                                           n=3, cutoff=.80)
                for k in nearby:
                    options.update(keys[k])
                options = {i for i in options if names[i] not in all_parts}
                if options:
                    status = 'Review'
        if index < 0 and not options and target in tyres:
            options, status = set(tyres[target]), 'Tyre hint'
        if index >= 0:
            if index in used:
                index, status = -1, 'Review'
            else:
                used.add(index)
        rows.append(dict(target=target, required=target in required, index=index,
                         status=status, suggestions=sorted(options)[:12]))
    return dict(identity=identity, runtime=runtime, names=names, rows=rows, size=size)


def apply_nodes(data, runtime, mapping):
    from io import BytesIO
    stream = BytesIO(data)
    doc, identity = header(stream, len(data))
    if not isinstance(mapping, dict) or mapping.get('runtime') != runtime or mapping.get('identity') != identity:
        raise ValueError('The GLB or vehicle type changed. Review the nodes again.')
    required, optional = parts(runtime)
    choices = mapping.get('choices')
    if not isinstance(choices, dict) or set(choices) - set(required + optional):
        raise ValueError('Unknown vehicle part in node mapping.')
    missing = [name for name in required if name not in choices]
    if missing:
        raise ValueError('Match the required nodes: ' + ', '.join(missing))
    used = set()
    nodes = doc['nodes']
    original_count = len(nodes)
    owners = {}
    try:
        roots = doc['scenes'][doc.get('scene', 0)]['nodes']
        for children in [roots, *(node.get('children', []) for node in nodes)]:
            for child in children:
                if child in owners:
                    raise ValueError('Repeated child in vehicle scene.')
                owners[child] = children
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        raise ValueError('Invalid vehicle scene hierarchy.') from error
    for target, indices in choices.items():
        if type(indices) is int:
            indices = [indices]
        if not isinstance(indices, list) or not indices:
            raise ValueError('Choose at least one source node for ' + target)
        for index in indices:
            if type(index) is not int or not 0 <= index < original_count or index in used:
                raise ValueError('Choose different source nodes for each part.')
            used.add(index)
        if len(indices) == 1:
            nodes[indices[0]]['name'] = target
        else:
            siblings = owners.get(indices[0])
            if runtime == 'wl19' or siblings is None or any(owners.get(i) is not siblings for i in indices):
                raise ValueError('Group only siblings under the same parent in a stock rig.')
            group = set(indices)
            if any(nodes[i].get('name') in required + optional for i in indices):
                raise ValueError('A group cannot contain another named rig part.')
            # Identity parent preserves all local transforms, vertices and existing node indices.
            position = min(k for k, i in enumerate(siblings) if i in group)
            siblings[:] = [i for i in siblings if i not in group]
            siblings.insert(position, len(nodes))
            nodes.append({'name': target, 'children': indices})
    meta = json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
    meta += b' ' * (-len(meta) % 4)
    tail = memoryview(data)[stream.tell():]
    return b''.join((struct.pack('<4sIII4s', b'glTF', 2, 20 + len(meta) + len(tail), len(meta), b'JSON'),
                     meta, tail))
