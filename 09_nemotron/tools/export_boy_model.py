"""Export Boy's Tanuki (../Boy/Suraj_Tanuki.blend) to model/boy/ as glTF.

Run with Blender (tested with 5.1), from 09_nemotron:

    blender -b ../Boy/Suraj_Tanuki.blend --python tools/export_boy_model.py

The .blend is opened read-only: this script never saves it. It exports the
`Tanuki` mesh with its ten mouth shape keys as morph targets (sparse, so only
the moved vertices are stored) and without morph normals (as the existing
model; they would add 40 MB), without the example "Hello" action, lights or
camera, and writes model/boy/export.json with the source and output digests.
model/ is excluded from Git. The script replaces the model/boy/ entries in
asset-provenance.json with the new digests (`derived_by` this script, with the
.blend's digest as `source_sha256`); tools/verify_snapshot.py checks them.

Boy's shape keys are English-style mouth shapes (A,E,I / O / U / BMP / ...).
The page maps the Japanese vowel channels onto them (src/experiment/avatar.js).
The file has no blink shape key; if one named "Blink" is added later, this
export carries it and the page uses it.
"""
import hashlib
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT_DIR = os.path.join(ROOT, "model", "boy")
OUT = os.path.join(OUT_DIR, "tanuki_boy.gltf")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    src = bpy.data.filepath
    ob = bpy.data.objects.get("Tanuki")
    if ob is None or ob.type != "MESH" or not ob.data.shape_keys:
        sys.exit("no 'Tanuki' mesh with shape keys in this file")
    keys = [k.name for k in ob.data.shape_keys.key_blocks][1:]

    # In memory only: export the rest pose, not the "Hello" example frame.
    ob.animation_data_clear()
    ob.data.shape_keys.animation_data_clear()
    for k in ob.data.shape_keys.key_blocks[1:]:
        k.value = 0.0

    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    os.makedirs(OUT_DIR, exist_ok=True)
    for name in os.listdir(OUT_DIR):            # stale outputs would be unverified files
        os.remove(os.path.join(OUT_DIR, name))

    bpy.ops.export_scene.gltf(
        filepath=OUT, export_format="GLTF_SEPARATE", use_selection=True,
        export_morph=True, export_morph_normal=False, export_try_sparse_sk=True,
        export_animations=False, export_cameras=False, export_lights=False,
        export_image_format="WEBP", export_apply=False, export_yup=True)

    outputs = {n: {"sha256": sha256(os.path.join(OUT_DIR, n)),
                   "bytes": os.path.getsize(os.path.join(OUT_DIR, n))}
               for n in sorted(os.listdir(OUT_DIR))}
    record = {
        "source": os.path.relpath(src, ROOT).replace("\\", "/"),
        "source_sha256": sha256(src),
        "blender": bpy.app.version_string,
        "object": ob.name, "vertices": len(ob.data.vertices), "shape_keys": keys,
        "outputs": outputs,
    }
    with open(os.path.join(OUT_DIR, "export.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=1)

    prov_path = os.path.join(ROOT, "asset-provenance.json")
    with open(prov_path, encoding="utf-8") as f:
        prov = json.load(f)
    prov["assets"] = [a for a in prov["assets"] if not a["path"].startswith("model/boy/")]
    for n in sorted(os.listdir(OUT_DIR)):
        full = os.path.join(OUT_DIR, n)
        prov["assets"].append({
            "path": f"model/boy/{n}", "source": record["source"], "source_sha256": record["source_sha256"],
            "derived_by": "tools/export_boy_model.py", "sha256": sha256(full),
            "bytes": os.path.getsize(full), "tracked_in_git": False})
    with open(prov_path, "w", encoding="utf-8") as f:   # platform newlines, as the file has
        json.dump(prov, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("EXPORTED", json.dumps(record))


main()
