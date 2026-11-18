"""Add the inside of a centrifugal pump to the pump 3D model, so "See inside" shows how it works.

The Sketchfab pump is an outer shell (one material, no rotor, no impeller as separate parts). This script
builds simple, schematic internals on the pump's shaft axis and adds them as their own nodes:
    moving (spin while the pump runs):  PumpShaft, PumpRotor, PumpImpeller, PumpFan
    still:                               PumpStator (laminations + copper windings), PumpSeal
They are a drawn model of a typical close-coupled pump (like a cutaway in a manual), not a scan of this
pump. The app labels them that way.

Run in the VS Code terminal from the project folder:
    python ml/add_pump_internals.py         (writes Frontend/public/models/pump001_parts.glb)
"""
import json
import os
import struct

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "Frontend", "public", "models", "pump001.glb")
OUT = os.path.join(ROOT, "Frontend", "public", "models", "pump001_parts.glb")

AX = (0.029, 0.0525)            # shaft axis (x, y) in the viewer's coordinates; the shaft runs along z
Z = {"fan": -0.095, "rotor": 0.035, "seal": 0.258, "impeller": 0.302}   # back (fan cover) to front (volute)


# ---------- tiny mesh builders (all along +z, centred on the origin) ----------
def cylinder(r, length, seg=40, r_in=None):
    """solid (or hollow if r_in) cylinder along z, centred on 0"""
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    z0, z1 = -length / 2, length / 2
    v, f = [], []
    ring = lambda rr, zz: [(rr * np.cos(t), rr * np.sin(t), zz) for t in a]
    if r_in is None:
        v += ring(r, z0) + ring(r, z1) + [(0, 0, z0), (0, 0, z1)]
        c0, c1 = 2 * seg, 2 * seg + 1
        for i in range(seg):
            j = (i + 1) % seg
            f += [(i, j, seg + j), (i, seg + j, seg + i), (c0, j, i), (c1, seg + i, seg + j)]
    else:
        v += ring(r, z0) + ring(r, z1) + ring(r_in, z0) + ring(r_in, z1)
        for i in range(seg):
            j = (i + 1) % seg
            o, oi, I, Ii = 0, seg, 2 * seg, 3 * seg
            f += [(o + i, o + j, oi + j), (o + i, oi + j, oi + i),           # outside
                  (I + j, I + i, Ii + i), (I + j, Ii + i, Ii + j),           # inside
                  (o + j, o + i, I + i), (o + j, I + i, I + j),              # back face
                  (oi + i, oi + j, Ii + j), (oi + i, Ii + j, Ii + i)]        # front face
    return np.array(v, float), np.array(f, int)


def box(sx, sy, sz):
    x, y, z = sx / 2, sy / 2, sz / 2
    v = np.array([(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)], float)
    f = np.array([(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (2, 3, 7), (2, 7, 6), (1, 2, 6), (1, 6, 5), (3, 0, 4), (3, 4, 7)], int)
    return v, f


def rot_z(v, ang):
    c, s = np.cos(ang), np.sin(ang)
    return v @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])


def rot_x(v, ang):
    c, s = np.cos(ang), np.sin(ang)
    return v @ np.array([[1, 0, 0], [0, c, s], [0, -s, c]])


def merge(parts):
    vs, fs, n = [], [], 0
    for v, f in parts:
        vs.append(v); fs.append(f + n); n += len(v)
    return np.concatenate(vs), np.concatenate(fs)


def moved(mesh, dx=0, dy=0, dz=0, rz=0, rx=0):
    v, f = mesh
    v = rot_x(v, rx) if rx else v
    v = rot_z(v, rz) if rz else v
    return v + np.array([dx, dy, dz]), f


# ---------- the parts ----------
def shaft():
    s = cylinder(0.011, 0.41, 28)
    key = moved(box(0.006, 0.004, 0.06), dy=0.011, dz=0.17)          # keyway: makes the turning visible
    return merge([moved(s, dz=0.1), key])


def rotor():
    core = cylinder(0.050, 0.14, 48)
    bars = [moved(box(0.008, 0.006, 0.142), dx=0.051 * np.cos(t), dy=0.051 * np.sin(t), rz=t) for t in np.linspace(0, 2 * np.pi, 18, endpoint=False)]
    rings = [moved(cylinder(0.054, 0.008, 48, r_in=0.040), dz=dz) for dz in (-0.074, 0.074)]
    return merge([core]), merge(bars + rings)        # (steel core, copper bars + end rings)


def stator():
    lam = cylinder(0.085, 0.13, 56, r_in=0.058)
    windings = []
    for end in (-0.075, 0.075):
        for t in np.linspace(0, 2 * np.pi, 12, endpoint=False):
            windings.append(moved(box(0.022, 0.012, 0.022), dx=0.068 * np.cos(t), dy=0.068 * np.sin(t), dz=end, rz=t))
    return lam, merge(windings)


def impeller():
    back = cylinder(0.072, 0.006, 56)
    hub = moved(cylinder(0.022, 0.03, 32), dz=0.01)
    eye = moved(cylinder(0.072, 0.004, 56, r_in=0.032), dz=0.026)          # front shroud with the inlet eye
    vanes = []
    for k in range(6):                       # backward-curved vanes, the classic centrifugal shape
        base = 2 * np.pi * k / 6
        for i in range(9):
            r0 = 0.024 + i * 0.0053
            ang = base + 0.9 * (r0 - 0.024) / 0.048
            vanes.append(moved(box(0.0065, 0.0028, 0.024), dx=r0 * np.cos(ang), dy=r0 * np.sin(ang), dz=0.013, rz=ang + 0.55))
    return merge([back, hub, eye] + vanes)


def fan():
    hub = cylinder(0.025, 0.03, 32)
    blades = [moved(box(0.075, 0.022, 0.004), dx=0.06 * np.cos(t), dy=0.06 * np.sin(t), rz=t, rx=0.0) for t in np.linspace(0, 2 * np.pi, 9, endpoint=False)]
    blades = [(rot_z(rot_x(v - np.array([0.06 * np.cos(t), 0.06 * np.sin(t), 0]), 0.0), 0) + np.array([0.06 * np.cos(t), 0.06 * np.sin(t), 0]), f)
              for (v, f), t in zip(blades, np.linspace(0, 2 * np.pi, 9, endpoint=False))]
    return merge([hub] + blades)


def seal():
    face = cylinder(0.024, 0.008, 40, r_in=0.012)
    spring = [moved(cylinder(0.019, 0.0025, 32, r_in=0.015), dz=-0.008 - 0.005 * i) for i in range(4)]
    return merge([face] + spring)


# ---------- write into the glb ----------
blob = open(SRC, "rb").read()
jlen = struct.unpack("<I", blob[12:16])[0]
j = json.loads(blob[20:20 + jlen])
bstart = 20 + jlen + 8
binbuf = bytearray(blob[bstart:bstart + struct.unpack("<I", blob[20 + jlen:24 + jlen])[0]])


def add_acc(arr, kind, target):
    while len(binbuf) % 4:
        binbuf.append(0)
    raw = arr.astype("<f4" if kind == "VEC3" else "<u4").tobytes()
    j["bufferViews"].append({"buffer": 0, "byteOffset": len(binbuf), "byteLength": len(raw), "target": target})
    binbuf.extend(raw)
    acc = {"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126 if kind == "VEC3" else 5125, "count": int(arr.shape[0]), "type": kind}
    if kind == "VEC3":
        acc["min"] = arr.min(0).tolist(); acc["max"] = arr.max(0).tolist()
    j["accessors"].append(acc)
    return len(j["accessors"]) - 1


def normals(v, f):
    """flat-ish shading: split vertices per face so edges stay crisp"""
    vv = v[f.reshape(-1)]
    tri = vv.reshape(-1, 3, 3)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return vv, np.repeat(n, 3, axis=0), np.arange(len(vv))


def material(name, rgb, metal, rough):
    j["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": list(rgb) + [1], "metallicFactor": metal, "roughnessFactor": rough}})
    return len(j["materials"]) - 1


M = {"steel": material("int_steel", (0.62, 0.64, 0.67), 0.8, 0.35), "copper": material("int_copper", (0.78, 0.42, 0.18), 0.85, 0.35),
     "lam": material("int_laminations", (0.35, 0.37, 0.40), 0.6, 0.5), "bronze": material("int_bronze", (0.70, 0.55, 0.22), 0.8, 0.3),
     "fan": material("int_fan", (0.15, 0.15, 0.16), 0.2, 0.6), "seal": material("int_seal", (0.85, 0.85, 0.82), 0.5, 0.4)}


def node(name, pieces, z):
    prims = []
    for (v, f), mat in pieces:
        pv, pn, ix = normals(v, f)
        prims.append({"attributes": {"POSITION": add_acc(pv, "VEC3", 34962), "NORMAL": add_acc(pn, "VEC3", 34962)},
                      "indices": add_acc(ix, "SCALAR", 34963), "material": M[mat], "mode": 4})
    j["meshes"].append({"name": name, "primitives": prims})
    j["nodes"].append({"name": name, "mesh": len(j["meshes"]) - 1, "translation": [AX[0], AX[1], z]})
    j["scenes"][j.get("scene", 0)]["nodes"].append(len(j["nodes"]) - 1)


rot_core, rot_cu = rotor()
lam, wind = stator()
node("PumpShaft", [(shaft(), "steel")], 0.0)
node("PumpRotor", [(rot_core, "lam"), (rot_cu, "copper")], Z["rotor"])
node("PumpStator", [(lam, "lam"), (wind, "copper")], Z["rotor"])
node("PumpSeal", [(seal(), "seal")], Z["seal"])
node("PumpImpeller", [(impeller(), "bronze")], Z["impeller"])
node("PumpFan", [(fan(), "fan")], Z["fan"])

j["buffers"][0]["byteLength"] = len(binbuf)
js = json.dumps(j, separators=(",", ":")).encode()
js += b" " * ((4 - len(js) % 4) % 4)
while len(binbuf) % 4:
    binbuf.append(0)
out = b"glTF" + struct.pack("<II", 2, 12 + 8 + len(js) + 8 + len(binbuf)) + struct.pack("<I", len(js)) + b"JSON" + js + struct.pack("<I", len(binbuf)) + b"BIN\x00" + bytes(binbuf)
open(OUT, "wb").write(out)
print(f"saved {os.path.relpath(OUT, ROOT)} ({len(out) / 1e6:.1f} MB): shaft, rotor, stator + windings, seal, impeller, fan")
