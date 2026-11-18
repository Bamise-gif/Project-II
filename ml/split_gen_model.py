"""Cut the engine set and the radiator fan out of the generator 3D model into their own moving parts.

The Sketchfab/SketchUp model stores everything of one colour as one mesh, so the engine is not a separate
object. This script moves the triangles inside a box (in the viewer's coordinates) into new nodes:
    "EngineSet"  engine + alternator on their mounts  -> vibrates with the real GEN-001 recording
    "Fan"        radiator fan                          -> spins about its own axis (pivot = fan centre)
Each new node's vertices are re-centred on its pivot, so rotating the node spins the part in place.

Run in the VS Code terminal from the project folder:
    python ml/split_gen_model.py                      (writes Frontend/public/models/gen001_parts.glb)
    python ml/split_gen_model.py --debug              (same, but colours the cut parts magenta / green)
"""
import json
import os
import struct
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "Frontend", "public", "models", "gen001.glb")
OUT = os.path.join(ROOT, "Frontend", "public", "models", "gen001_parts.glb")
DEBUG = "--debug" in sys.argv

# boxes in viewer coordinates (x across, y up, z along the trailer); the scene root turns the file's
# local (x, y, z) into viewer (x, z, -y)
GROUPS = {
    "EngineSet": {"box": [(20, 78), (31, 90), (-160, -55)], "debug": [1, 0, 1, 1]},
    # the fan: silver blades in a thin disc just in front of the radiator core (found by scanning the model)
    "Fan": {"box": [(25, 70), (38, 85), (-170, -166.5)], "materials": ["0131_Silver"], "debug": [0, 1, 0, 1]},
}
for a in sys.argv[1:]:   # override a box: --Fan=x0,x1,y0,y1,z0,z1
    if a.startswith("--") and "=" in a:
        k, v = a[2:].split("=", 1)
        n = [float(t) for t in v.split(",")]
        GROUPS[k]["box"] = [(n[0], n[1]), (n[2], n[3]), (n[4], n[5])]


def to_view(p):          # file local -> viewer
    return np.stack([p[:, 0], p[:, 2], -p[:, 1]], axis=1)


def to_local(v):         # viewer -> file local
    return np.array([v[0], -v[2], v[1]])


blob = open(SRC, "rb").read()
jlen = struct.unpack("<I", blob[12:16])[0]
j = json.loads(blob[20:20 + jlen])
bin_start = 20 + jlen + 8
SRCBIN = blob[bin_start:bin_start + struct.unpack("<I", blob[20 + jlen:24 + jlen])[0]]   # read-only copy for reading
binbuf = bytearray(SRCBIN)                                                                  # grows as parts are added

COMP = {5126: ("<f4", 4), 5125: ("<u4", 4), 5123: ("<u2", 2)}
NCOMP = {"SCALAR": 1, "VEC3": 3, "VEC2": 2, "VEC4": 4}


def read(ai):
    a = j["accessors"][ai]
    bv = j["bufferViews"][a["bufferView"]]
    dt, size = COMP[a["componentType"]]
    n = NCOMP[a["type"]]
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride", size * n)
    if stride == size * n:
        arr = np.frombuffer(SRCBIN, dtype=dt, count=a["count"] * n, offset=off)
    else:
        arr = np.stack([np.frombuffer(SRCBIN, dtype=dt, count=n, offset=off + i * stride) for i in range(a["count"])])
    return arr.reshape(a["count"], n) if n > 1 else arr.copy()


def add(arr, kind, target=None):
    """append data to the binary chunk, return a new accessor index"""
    global binbuf
    while len(binbuf) % 4:
        binbuf.append(0)
    raw = arr.astype("<f4" if kind != "SCALAR" else "<u4").tobytes()
    bv = {"buffer": 0, "byteOffset": len(binbuf), "byteLength": len(raw)}
    if target:
        bv["target"] = target
    binbuf += raw
    j["bufferViews"].append(bv)
    acc = {"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126 if kind != "SCALAR" else 5125,
           "count": int(arr.shape[0]), "type": kind}
    if kind == "VEC3":
        acc["min"] = arr.min(0).tolist(); acc["max"] = arr.max(0).tolist()
    j["accessors"].append(acc)
    return len(j["accessors"]) - 1


picked = {g: [] for g in GROUPS}     # (material, positions_local, normals, indices)
group_world_pts = {g: [] for g in GROUPS}
scene_parent = j["nodes"][1]
for ni in list(scene_parent["children"]):
    node = j["nodes"][ni]
    if "mesh" not in node:
        continue
    mesh = j["meshes"][node["mesh"]]
    for prim in mesh["primitives"]:
        if prim.get("mode", 4) != 4 or "indices" not in prim:   # outline edges are lines, not triangles
            continue
        pos = read(prim["attributes"]["POSITION"]).astype(np.float64)
        nor = read(prim["attributes"]["NORMAL"]) if "NORMAL" in prim["attributes"] else None
        idx = read(prim["indices"]).reshape(-1, 3)
        cen = to_view(pos[idx].mean(axis=1))
        keep = np.ones(len(idx), bool)
        mat_name = j["materials"][prim["material"]]["name"] if "material" in prim else ""
        for g, spec in GROUPS.items():
            if spec.get("materials") and mat_name not in spec["materials"]:
                continue
            (x0, x1), (y0, y1), (z0, z1) = spec["box"]
            inside = keep & (cen[:, 0] >= x0) & (cen[:, 0] <= x1) & (cen[:, 1] >= y0) & (cen[:, 1] <= y1) & (cen[:, 2] >= z0) & (cen[:, 2] <= z1)
            # leave out big panels that only pass through the box (walls, floor, doors)
            ext = to_view(pos[idx[inside].reshape(-1)]).reshape(-1, 3, 3)
            span = ext.max(axis=1) - ext.min(axis=1)
            small = (span.max(axis=1) < 45)
            sel = np.where(inside)[0][small]
            if len(sel) == 0:
                continue
            keep[sel] = False
            tri = idx[sel]
            used, inv = np.unique(tri.reshape(-1), return_inverse=True)
            picked[g].append((prim.get("material"), pos[used], nor[used] if nor is not None else None, inv.reshape(-1, 3)))
            group_world_pts[g].append(to_view(pos[used]))
        if not keep.all():
            prim["indices"] = add(idx[keep].reshape(-1), "SCALAR", 34963)

new_nodes = []
for g, parts in picked.items():
    if not parts:
        print(f"{g}: nothing in the box")
        continue
    pts = np.concatenate(group_world_pts[g])
    lo, hi = pts.min(0), pts.max(0)
    pivot_view = (lo + hi) / 2
    pivot_local = to_local(pivot_view)
    prims = []
    for mat, p, n, ix in parts:
        prim = {"attributes": {"POSITION": add((p - pivot_local).astype(np.float32), "VEC3", 34962)}, "indices": add(ix.reshape(-1), "SCALAR", 34963), "mode": 4}
        if n is not None:
            prim["attributes"]["NORMAL"] = add(n.astype(np.float32), "VEC3", 34962)
        if DEBUG:
            j["materials"].append({"name": f"debug_{g}", "pbrMetallicRoughness": {"baseColorFactor": GROUPS[g]["debug"], "metallicFactor": 0, "roughnessFactor": 0.6}})
            prim["material"] = len(j["materials"]) - 1
        elif mat is not None:
            prim["material"] = mat
        prims.append(prim)
    j["meshes"].append({"name": g, "primitives": prims})
    j["nodes"].append({"name": g, "mesh": len(j["meshes"]) - 1, "translation": pivot_local.tolist()})
    new_nodes.append(len(j["nodes"]) - 1)
    tris = sum(len(x[3]) for x in parts)
    print(f"{g}: {tris:,} triangles from {len(parts)} colour meshes; centre (viewer) {np.round(pivot_view, 1).tolist()}, size {np.round(hi - lo, 1).tolist()}")
scene_parent["children"] += new_nodes

j["buffers"][0]["byteLength"] = len(binbuf)
js = json.dumps(j, separators=(",", ":")).encode()
js += b" " * ((4 - len(js) % 4) % 4)
while len(binbuf) % 4:
    binbuf.append(0)
out = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(binbuf)) + struct.pack("<I", len(js)) + b"JSON" + js + struct.pack("<I", len(binbuf)) + b"BIN\x00" + bytes(binbuf)
open(OUT, "wb").write(out)
print(f"saved {os.path.relpath(OUT, ROOT)} ({len(out) / 1e6:.1f} MB)" + (" [debug colours]" if DEBUG else ""))
