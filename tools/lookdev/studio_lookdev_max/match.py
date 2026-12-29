"""Which published material goes on an object, from its name. Pure Python: names in, names out.

Another build of the same car (another person's, another cache) names its parts almost the same way:
AMB_crossPanel_GEO for the part that got AMB_crossPanel_MAP. The first tiers are sure; the last one only proposes."""

import re
from collections import Counter, defaultdict

NOISE = {"geo", "geom", "mesh", "msh", "mtl", "mat", "map", "shd", "shader", "obj", "grp", "low", "high", "proxy", "copy"}
SIDES = {"l", "r", "f", "b", "fl", "fr", "rl", "rr", "bl", "br", "lf", "rf", "lr", "left", "right", "in", "out"}


def words(name):
    name = str(name).rsplit(":", 1)[-1]
    parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)
    return [p.lower() for p in parts]


def _key(name):
    return tuple(w for w in words(name) if w not in NOISE)


def _part(name):
    """Without sides and numbers: door_L_02 and door_R are the same part."""
    return tuple(w for w in _key(name) if w not in SIDES and not w.isdigit())


def _index(pairs, how):
    out = defaultdict(Counter)
    for name, material in pairs:
        k = how(name)
        if k and material:
            out[k][material] += 1
    return out


def plan(objects, materials, names):
    """objects: [(name, material)] of the asset · materials: its material names · names: the objects to match.
    [(material or None, why, sure)], one per name."""
    pairs = [(n, m) for n, m in objects if m in materials]
    exact = _index(pairs, lambda n: str(n).casefold())
    by_key, by_part = _index(pairs, _key), _index(pairs, _part)
    mats = [(m, m) for m in materials]
    mat_key, mat_part = _index(mats, _key), _index(mats, _part)
    # words nearly every part has (AMB) say nothing about which part it is
    seen = Counter(w for n, _ in pairs for w in set(_part(n)))
    common = {w for w, c in seen.items() if len(pairs) > 4 and c > 0.6 * len(pairs)}
    parts = [(set(_part(n)) - common, n, m) for n, m in pairs] + [(set(_part(m)) - common, m, m) for m in materials]
    parts = [p for p in parts if p[0]]
    out = []
    for name in names:
        found = None
        for index, k, why in ((exact, str(name).casefold(), "same name"), (by_key, _key(name), "same name"),
                              (mat_key, _key(name), "material of that name"),
                              (by_part, _part(name), "same part"), (mat_part, _part(name), "material of that part")):
            hits = index.get(k)
            if hits:
                best, n = hits.most_common(1)[0]
                alone = len(hits) == 1
                found = (best, why if alone else "%s, %d materials to choose from" % (why, len(hits)), alone)
                break
        if found is None:
            mine = set(_part(name)) - common
            best, score = None, 0.0
            for w, other, material in parts if mine else ():
                s = len(mine & w) / len(mine | w)
                if s > score:
                    best, score = (material, other), s
            found = (best[0], "like " + best[1], False) if best and score >= 0.3 else (None, "nothing like it", False)
        out.append(found)
    return out
