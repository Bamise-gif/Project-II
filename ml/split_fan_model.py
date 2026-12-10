"""Make the ceiling fan 3D model's blades a separate part that can turn about the fan's axis.

Source: Sketchfab "Low-Poly Crompton Aura Ceiling Fan" by Ronstu (CC BY 4.0), ml/models/fan/.
The blades (material "ssivet") and their holders (material "Material.003") are moved into one new node,
"FanRotor", with its vertices re-centred on the fan's vertical axis, so rotating that node about y turns
the blades in place. The motor body, down-rod and ceiling canopy stay where they are.

Run in the VS Code terminal from the project folder:
    python ml/split_fan_model.py        (writes Frontend/public/models/fan001.glb)
"""
import json
import os
import struct

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "ml", "models", "fan", "low-poly_crompton_aura_ceiling_fan.glb")
OUT = os.path.join(ROOT, "Frontend", "public", "models", "fan001.glb")
ROTOR_MATERIALS = {"ssivet", "Material.003"}

blob = open(SRC, "rb").read()
jlen = struct.unpack("<I", blob[12:16])[0]
j = json.loads(blob[20:20 + jlen])
SRCBIN = blob[20 + jlen + 8:20 + jlen + 8 + struct.unpack("<I", blob[20 + jlen:24 + jlen])[0]]
binbuf = bytearray(SRCBIN)


def local_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], float).reshape(4, 4).T
    m = np.eye(4)
    x, y, z, w = n.get("rotation", [0, 0, 0, 1])
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m[:3, :3] = R * np.array(n.get("scale", [1, 1, 1]))
    m[:3, 3] = n.get("translation", [0, 0, 0])
    return m


def read(ai):
    a = j["accessors"][ai]
    bv = j["bufferViews"][a["bufferView"]]
    dt = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    size = np.dtype(dt).itemsize
    off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = bv.get("byteStride", size * n)
    if stride == size * n:
        arr = np.frombuffer(SRCBIN, dtype=dt, count=a["count"] * n, offset=off).astype(np.float64 if dt == "<f4" else np.int64)
    else:
        arr = np.stack([np.frombuffer(SRCBIN, dtype=dt, count=n, offset=off + i * stride) for i in range(a["count"])]).astype(np.float64 if dt == "<f4" else np.int64)
    return arr.reshape(a["count"], n) if n > 1 else arr.reshape(-1)


def add(arr, kind, target):
    while len(binbuf) % 4:
        binbuf.append(0)
    raw = arr.astype("<f4" if kind == "VEC3" else "<u4").tobytes()
    j["bufferViews"].append({"buffer": 0, "byteOffset": len(binbuf), "byteLength": len(raw), "target": target})
    binbuf.extend(raw)
    acc = {"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126 if kind == "VEC3" else 5125, "count": int(len(arr)), "type": kind}
    if kind == "VEC3":
        acc["min"] = arr.min(0).tolist(); acc["max"] = arr.max(0).tolist()
    j["accessors"].append(acc)
    return len(j["accessors"]) - 1


# world matrix of every mesh node
world = {}
def walk(i, P):
    M = P @ local_matrix(j["nodes"][i])
    world[i] = M
    for c in j["nodes"][i].get("children", []):
        walk(c, M)
scene = j["scenes"][j.get("scene", 0)]
for r in scene["nodes"]:
    walk(r, np.eye(4))

pieces = []
for i, node in enumerate(j["nodes"]):
    if "mesh" not in node:
        continue
    mesh = j["meshes"][node["mesh"]]
    keep = []
    for prim in mesh["primitives"]:
        name = j["materials"][prim["material"]]["name"] if "material" in prim else ""
        if name not in ROTOR_MATERIALS:
            keep.append(prim); continue
        M = world[i]
        pos = read(prim["attributes"]["POSITION"])
        pw = (np.c_[pos, np.ones(len(pos))] @ M.T)[:, :3]
        nrm = read(prim["attributes"]["NORMAL"]) if "NORMAL" in prim["attributes"] else None
        if nrm is not None:
            nrm = nrm @ np.linalg.inv(M[:3, :3])
            nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
        pieces.append((prim, pw, nrm, read(prim["indices"])))
    mesh["primitives"] = keep
    if not keep:
        del node["mesh"]

allpts = np.concatenate([p[1] for p in pieces])
pivot = np.array([0.0, float(np.median(allpts[:, 1])), 0.0])    # the fan hangs on the vertical axis x = z = 0
prims = []
for prim, pw, nrm, idx in pieces:
    p = {"attributes": {"POSITION": add(pw - pivot, "VEC3", 34962)}, "indices": add(idx, "SCALAR", 34963), "mode": 4, "material": prim["material"]}
    if nrm is not None:
        p["attributes"]["NORMAL"] = add(nrm, "VEC3", 34962)
    prims.append(p)
j["meshes"].append({"name": "FanRotor", "primitives": prims})
j["nodes"].append({"name": "FanRotor", "mesh": len(j["meshes"]) - 1, "translation": pivot.tolist()})
scene["nodes"].append(len(j["nodes"]) - 1)

j["buffers"][0]["byteLength"] = len(binbuf)
js = json.dumps(j, separators=(",", ":")).encode()
js += b" " * ((4 - len(js) % 4) % 4)
while len(binbuf) % 4:
    binbuf.append(0)
out = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(binbuf)) + struct.pack("<I", len(js)) + b"JSON" + js + struct.pack("<I", len(binbuf)) + b"BIN\x00" + bytes(binbuf)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "wb").write(out)
span = allpts.max(0) - allpts.min(0)
print(f"FanRotor: {sum(len(p[3]) // 3 for p in pieces)} triangles, pivot {np.round(pivot, 3).tolist()}, span {np.round(span, 2).tolist()} m")
print(f"saved {os.path.relpath(OUT, ROOT)} ({len(out) / 1e3:.0f} kB)")
