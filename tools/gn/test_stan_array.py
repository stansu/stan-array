"""Headless smoke tests for the Stan Array node group.

    blender -b --factory-startup --python tools/gn/test_stan_array.py

Builds the group from source, exercises every mode / spacing / orientation /
variation path on a throwaway scene, checks instance transforms plus the
enum tables shared with the CLI, and exits non-zero on the first mismatch.
"""

import math
import os
import sys
import traceback

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import stan_array as sa  # noqa: E402
import gn  # noqa: E402  (CLI enum table — must stay in sync with sa tables)

TOL = 1e-3
FAILS = []
CHECKS = 0


def check(name, ok, detail=""):
    global CHECKS
    CHECKS += 1
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  " + detail))
    if not ok:
        FAILS.append(name)


def close(a, b, tol=TOL):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def cube(size=0.4, loc=(0, 0, 0), rotz=0.0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    obj = bpy.context.object
    obj.rotation_euler = (0, 0, math.radians(rotz))
    return obj


def host_cube():
    h = cube(0.4)
    h.name = "Host"
    mod = h.modifiers.new("Array", "NODES")
    mod.node_group = ng
    return h, mod


def setv(mod, name, value):
    for item in ng.interface.items_tree:
        if item.item_type == "SOCKET" and item.in_out == "INPUT" and item.name == name:
            mod[item.identifier] = value
            return
    raise KeyError(name)


def reset(mod):
    for key, value in DEFAULT.items():
        setv(mod, key, value)


def samples(host):
    host.update_tag()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for inst in dg.object_instances:
        if not inst.is_instance:
            continue
        if inst.parent and inst.parent.original != host:
            continue
        m = inst.matrix_world
        out.append({
            "pos": tuple(round(m[r][3], 4) for r in range(3)),
            "rot": tuple(round(math.degrees(v), 2) for v in m.to_euler("XYZ")),
            "scale": tuple(round(v, 4) for v in m.to_scale()),
        })
    return out


DEFAULT = {
    "Mode": 0, "Unit From Collection": False, "Collection": None,
    "Collection Count": 1, "Direction": (1, 0, 0), "Count": 5, "Count X": 5,
    "Count Y": 5, "Grid Type": 0, "Cell Size": 0.25, "Flat Top": False,
    "Stagger": 0.5, "Stagger Repeat": 1, "Spacing Mode": 0, "Step": 1.0, "Gap": 0.1, "Length": 5.0,
    "Length Y": 5.0, "Radius": 1.0, "Arc": 360.0, "Angle Mode": 0,
    "Angle Step": 30.0, "Start Angle": 0.0, "Z Step": 0.0,
    "Curve": None, "Surface": None, "Mesh Mode": 0, "Density": 10.0,
    "Point Collection": None, "Align": 0, "Forward Axis": 1, "Up Axis": 2,
    "Random Offset": (0, 0, 0), "Random Rotate": (0, 0, 0), "Unit Scale": 1.0, "Random Scale": 0.0,
    "Seed": 0, "Mirror": False, "Mirror Axis": 0, "Gradient Scale": 1.0,
    "Gradient Rotate": 0.0, "Realize": False,
}


def main():
    global ng
    fresh()
    ng = sa.build()
    host, mod = host_cube()

    reset(mod)
    got = samples(host)
    check("linear step count", len(got) == 5, str(len(got)))
    check("linear step positions",
          [g["pos"] for g in got] == [(0, 0, 0), (1, 0, 0), (2, 0, 0),
                                      (3, 0, 0), (4, 0, 0)],
          str([g["pos"] for g in got]))

    reset(mod)
    setv(mod, "Spacing Mode", 1)
    setv(mod, "Gap", 0.2)
    got = samples(host)
    check("linear gap (size 0.4 + gap 0.2 = 0.6)",
          close(got[-1]["pos"], (2.4, 0, 0)), str(got[-1]["pos"]))

    reset(mod)
    setv(mod, "Spacing Mode", 2)
    got = samples(host)
    check("linear fit: edges 0..5",
          close(got[0]["pos"], (0.2, 0, 0)) and close(got[-1]["pos"], (4.8, 0, 0)),
          str([got[0]["pos"], got[-1]["pos"]]))

    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Count X", 3)
    setv(mod, "Count Y", 2)
    got = samples(host)
    positions = sorted(g["pos"] for g in got)
    check("grid 3x2 starts at origin",
          positions == [(0, 0, 0), (0, 1, 0), (1, 0, 0), (1, 1, 0),
                        (2, 0, 0), (2, 1, 0)], str(positions))

    # grids: hex and triangle share the staggered lattice code
    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Count X", 3)
    setv(mod, "Count Y", 2)
    setv(mod, "Grid Type", 1)
    setv(mod, "Cell Size", 0.25)
    got = samples(host)
    hex_expected = [(0, 0, 0), (0.2165, 0, 0), (0.433, 0, 0),
                    (0.1083, 0.1875, 0), (0.3248, 0.1875, 0), (0.5413, 0.1875, 0)]
    check("hex pointy positions",
          all(close(g["pos"], e) for g, e in zip(got, hex_expected)),
          str([g["pos"] for g in got]))
    setv(mod, "Flat Top", True)
    got = samples(host)
    check("hex flat-top first row",
          close(got[1]["pos"], (0.1875, 0.1083, 0)), str(got[1]["pos"]))
    setv(mod, "Flat Top", False)
    setv(mod, "Grid Type", 2)
    setv(mod, "Step", 0.2)
    setv(mod, "Count X", 2)
    setv(mod, "Count Y", 2)
    got = samples(host)
    tri_expected = [(0.1, 0.0577, 0), (0.2, 0.1155, 0),
                    (0.2, 0.2309, 0), (0.3, 0.2887, 0)]
    check("triangle tiling positions",
          len(got) == 4 and all(close(g["pos"], e) for g, e in zip(got, tri_expected)),
          str([g["pos"] for g in got]))
    check("triangle tiling flips down cells",
          abs(abs(got[1]["rot"][2]) - 180) < 0.1
          and abs(got[0]["rot"][2]) < 0.1,
          str([g["rot"][2] for g in got]))

    # brick: running bond (1/2) and 1/3 offset
    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Grid Type", 3)
    setv(mod, "Count X", 4)
    setv(mod, "Count Y", 4)
    setv(mod, "Step", 1.0)
    got = samples(host)
    brick_expected = {
        (0, 0), (1, 0), (2, 0), (3, 0),
        (0.5, 1), (1.5, 1), (2.5, 1), (3.5, 1),
        (0, 2), (1, 2), (2, 2), (3, 2),
        (0.5, 3), (1.5, 3), (2.5, 3), (3.5, 3),
    }
    got_xy = {(round(g["pos"][0], 4), round(g["pos"][1], 4)) for g in got}
    check("brick 1/2 running bond", got_xy == brick_expected, str(sorted(got_xy)))
    setv(mod, "Stagger", 1.0 / 3.0)
    got = samples(host)
    xs = sorted(round(g["pos"][0], 3) for g in got if abs(g["pos"][1] - 1.0) < 1e-4)
    check("brick 1/3 offset", xs == [0.333, 1.333, 2.333, 3.333], str(xs))

    # herringbone: one 4W cell holds 8 bricks
    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Grid Type", 4)
    setv(mod, "Count X", 1)
    setv(mod, "Count Y", 1)
    got = samples(host)
    hb_xy = {(round(g["pos"][0], 4), round(g["pos"][1], 4)) for g in got}
    hb_expected = {(0.4, 0.2), (1.6, 0.6), (1.2, 1.0), (0.8, 1.4),
                   (1.0, 0.4), (0.6, 0.8), (0.2, 1.2), (1.4, 1.6)}
    check("herringbone 8-brick cell", len(got) == 8 and hb_xy == hb_expected,
          str(sorted(hb_xy)))
    check("herringbone verticals rotated",
          abs(got[4]["rot"][2] - 90) < 0.1, str(got[4]["rot"]))

    # basket weave: one block = 2 bricks, alternate blocks turn 90°
    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Grid Type", 6)
    setv(mod, "Count X", 2)
    setv(mod, "Count Y", 1)
    got = samples(host)
    bw_xy = {(round(g["pos"][0], 4), round(g["pos"][1], 4)) for g in got}
    check("basket weave blocks",
          len(got) == 4 and bw_xy == {(0.4, 0.2), (0.4, 0.6), (1.0, 0.4), (1.4, 0.4)},
          str(sorted(bw_xy)))

    # chevron: one plank per cell, odd columns mirrored
    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Grid Type", 5)
    setv(mod, "Pattern L", 0.4)
    setv(mod, "Pattern W", 0.2)
    setv(mod, "Count X", 2)
    setv(mod, "Count Y", 2)
    got = samples(host)
    ch_xy = [(round(g["pos"][0], 3), round(g["pos"][1], 3)) for g in got]
    ch_sx = [g["scale"][0] for g in got]
    check("chevron 2x2 positions",
          len(got) == 4 and all(close(p, e) for p, e in zip(
              ch_xy, [(0.141, 0.141), (0.424, 0.141), (0.141, 0.424), (0.424, 0.424)])),
          str(ch_xy))
    check("chevron mirrors odd columns", ch_sx[0] > 0 and ch_sx[1] < 0, str(ch_sx))
    check("chevron scale stays mirror-only",
          all(close(g["scale"], (1, 1, 1)) or close(g["scale"], (-1, -1, -1)) for g in got),
          str([g["scale"] for g in got]))

    # Chevron 的實作是「矩形 shear 成平行四邊形」。用 realized mesh 的 bbox
    # 檢查斜切後的板寬 A 與高 H+A，並確認鄰行斜邊完全貼合（gap/overlap=0）。
    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Grid Type", 5)
    setv(mod, "Pattern L", 0.4)
    setv(mod, "Pattern W", 0.2)
    setv(mod, "Count X", 1)
    setv(mod, "Count Y", 1)
    setv(mod, "Realize", True)
    host.update_tag()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ch_me = host.evaluated_get(dg).to_mesh()
    ch_x = [v.co.x for v in ch_me.vertices]
    ch_y = [v.co.y for v in ch_me.vertices]
    sq2 = math.sqrt(2.0)
    check("chevron shear unit size",
          close((max(ch_x) - min(ch_x), max(ch_y) - min(ch_y)),
                (0.4 / sq2, 0.2 * sq2 + 0.4 / sq2), 2e-3),
            "%.4f x %.4f" % (max(ch_x) - min(ch_x), max(ch_y) - min(ch_y)))
    check("chevron shear unit left edge vertical at x=0",
          abs(min(ch_x)) < 2e-3, "%.4f" % min(ch_x))

    # 3x2：總寬 = 3A、總高 = 2H + A（斜邊互相貼合，所以 gap / overlap 都是 0）。
    setv(mod, "Count X", 3)
    setv(mod, "Count Y", 2)
    host.update_tag()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ch_me2 = host.evaluated_get(dg).to_mesh()
    ch_x2 = [v.co.x for v in ch_me2.vertices]
    ch_y2 = [v.co.y for v in ch_me2.vertices]
    check("chevron shear 3x2 tiles flush",
          len(ch_me2.vertices) == 48 and
          close((max(ch_x2) - min(ch_x2), max(ch_y2) - min(ch_y2)),
                (3 * 0.4 / sq2, 2 * 0.2 * sq2 + 0.4 / sq2), 2e-3),
            "%d verts %.4f x %.4f" % (len(ch_me2.vertices),
                                      max(ch_x2) - min(ch_x2), max(ch_y2) - min(ch_y2)))

    # 回歸測試：Chevron 的斜切單元是 realized mesh，若 Pick Instance 還開著
    # （吃 Collection 的「實例」），depsgraph 會吐 0 個實例 → 整片空白。
    # Unit Collection 只放一塊矩形磚，斜切由 node group 完成。
    reset(mod)
    setv(mod, "Mode", 1)
    setv(mod, "Grid Type", 5)
    setv(mod, "Pattern L", 0.4)
    setv(mod, "Pattern W", 0.2)
    setv(mod, "Count X", 3)
    setv(mod, "Count Y", 2)
    ch_coll = bpy.data.collections.new("Chevron Unit")
    bpy.context.scene.collection.children.link(ch_coll)
    brick = cube(1.0)
    brick.scale = (0.4, 0.2, 0.05)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for c in list(brick.users_collection):
        c.objects.unlink(brick)
    ch_coll.objects.link(brick)
    setv(mod, "Unit From Collection", True)
    setv(mod, "Collection", ch_coll)
    setv(mod, "Collection Count", 1)
    got = samples(host)
    check("chevron from collection yields instances", len(got) == 6, str(len(got)))
    # Collection Count = 3 時隨機挑款：斜切後只有 1 份，index 必須固定 0，
    # 不然隨機 index 會超出範圍而拿不到幾何。
    setv(mod, "Collection Count", 3)
    setv(mod, "Seed", 7)
    got3 = samples(host)
    check("chevron random pick clamped to one unit", len(got3) == 6, str(len(got3)))
    check("chevron from collection positions",
          all(close(g["pos"], e) for g, e in zip(
              got3, [(0.141, 0.141, 0), (0.424, 0.141, 0), (0.707, 0.141, 0),
                     (0.141, 0.424, 0), (0.424, 0.424, 0), (0.707, 0.424, 0)])),
          str([g["pos"] for g in got3]))

    reset(mod)
    setv(mod, "Mode", 2)
    setv(mod, "Count", 4)
    got = samples(host)
    check("radial 4 positions",
          [g["pos"] for g in got] == [(1, 0, 0), (0, 1, 0), (-1, 0, 0), (0, -1, 0)],
          str([g["pos"] for g in got]))
    check("radial rotations", [g["rot"][2] for g in got] == [0, 90, -180, -90],
          str([g["rot"][2] for g in got]))

    # radial step mode + Z step (helix): Start Angle + i * Angle Step, z = i * Z Step
    reset(mod)
    setv(mod, "Mode", 2)
    setv(mod, "Count", 3)
    setv(mod, "Angle Mode", 1)
    setv(mod, "Start Angle", 10.0)
    setv(mod, "Angle Step", 30.0)
    setv(mod, "Z Step", 0.2)
    got = samples(host)
    expected = [(math.cos(math.radians(a)), math.sin(math.radians(a)), 0.2 * i)
                for i, a in enumerate((10, 40, 70))]
    check("radial step + z positions",
          len(got) == 3 and all(close(g["pos"], e) for g, e in zip(got, expected)),
          str([g["pos"] for g in got]))
    check("radial step rotations",
          [g["rot"][2] for g in got] == [10, 40, 70],
          str([g["rot"][2] for g in got]))

    # curve
    cu = bpy.data.curves.new("Path", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(1)
    sp.points[0].co = (0, 0, 0, 1)
    sp.points[1].co = (4, 0, 0, 1)
    curve = bpy.data.objects.new("Path", cu)
    bpy.context.scene.collection.objects.link(curve)
    reset(mod)
    setv(mod, "Mode", 3)
    setv(mod, "Curve", curve)
    setv(mod, "Spacing Mode", 2)
    got = samples(host)
    check("curve fit 5 points", len(got) == 5 and close(got[-1]["pos"], (4, 0, 0)),
          str([g["pos"] for g in got]))

    # mesh vertices
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=3, y_subdivisions=3, size=2)
    surf = bpy.context.object
    surf.name = "Surface"
    reset(mod)
    setv(mod, "Mode", 4)
    setv(mod, "Surface", surf)
    got = samples(host)
    check("mesh vertices 4x4", len(got) == 16, str(len(got)))
    check("mesh natural normal = identity",
          all(close(g["rot"], (0, 0, 0)) for g in got), str(got[0]["rot"]))

    # collection locators
    coll = bpy.data.collections.new("Locators")
    bpy.context.scene.collection.children.link(coll)
    for name, loc, rotz in (("A", (1, 0, 0), 90.0), ("B", (-1, 0, 0), 0.0)):
        o = cube(0.2, loc, rotz)
        for c in list(o.users_collection):
            c.objects.unlink(o)
        coll.objects.link(o)
    reset(mod)
    setv(mod, "Mode", 5)
    setv(mod, "Point Collection", coll)
    got = samples(host)
    check("collection locators count", len(got) == 2, str(len(got)))
    check("collection locators transform",
          close(got[0]["pos"], (1, 0, 0)) and abs(got[0]["rot"][2] - 90) < 0.1
          and close(got[1]["pos"], (-1, 0, 0)), str(got))

    # alignment
    reset(mod)
    setv(mod, "Align", 1)
    setv(mod, "Forward Axis", 1)
    got = samples(host)
    check("linear forward Y", abs(got[0]["rot"][2] + 90) < 0.1, str(got[0]["rot"]))

    # mirror
    reset(mod)
    setv(mod, "Mirror", True)
    got = samples(host)
    check("mirror X on odd copies",
          close(got[1]["scale"], (-1, 1, 1)) or close(got[1]["scale"], (-1, -1, -1)),
          str(got[1]["scale"]))

    # gradient
    reset(mod)
    setv(mod, "Gradient Scale", 2.0)
    got = samples(host)
    check("gradient scale 1 -> 2",
          close(got[0]["scale"], (1, 1, 1)) and close(got[-1]["scale"], (2, 2, 2)),
          str([got[0]["scale"], got[-1]["scale"]]))

    # realize
    reset(mod)
    setv(mod, "Realize", True)
    host.update_tag()
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = host.evaluated_get(dg).to_mesh()
    check("realize gives 5 cubes (40 verts / 30 faces)",
          len(me.vertices) == 40 and len(me.polygons) == 30,
          "%d verts %d faces" % (len(me.vertices), len(me.polygons)))

    # Fit with Length smaller than the unit: pitch clamps to 0 and all copies
    # overlap at the centered origin (documented behaviour, must not crash/nan).
    reset(mod)
    setv(mod, "Spacing Mode", 2)
    setv(mod, "Length", 0.1)
    got = samples(host)
    check("fit degenerate length clamps to 0 pitch",
          len(got) == 5 and all(close(g["pos"], (0.2, 0, 0)) for g in got),
          str([g["pos"] for g in got]))

    # enum tables are the single source of truth: socket ranges, socket
    # descriptions and the CLI names must all agree with them.
    by_name = {item.name: item for item in ng.interface.items_tree
               if getattr(item, "in_out", "") == "INPUT"}
    for sock_name, names in (("Mode", sa.MODE_NAMES),
                             ("Grid Type", sa.GRID_NAMES),
                             ("Spacing Mode", sa.SPACING_NAMES),
                             ("Align", sa.ALIGN_NAMES),
                             ("Mesh Mode", sa.MESH_NAMES),
                             ("Angle Mode", sa.ANGLE_NAMES),
                             ("Mirror Axis", sa.AXIS_NAMES),
                             ("Forward Axis", sa.AXIS_NAMES),
                             ("Up Axis", sa.AXIS_NAMES)):
        item = by_name[sock_name]
        desc = item.description or ""
        cli = gn.ENUMS.get(sock_name, {})
        norm = lambda n: n.lower().replace(" ", "").replace("_", "")  # noqa: E731
        ok = (item.max_value == len(names) - 1
              and all(("%d %s" % (i, n)) in desc for i, n in enumerate(names))
              and len(cli) >= len(names)
              and all(cli.get(norm(n)) == i for i, n in enumerate(names)))
        check("enum %s: range, description, CLI names" % sock_name, ok,
              "max=%s desc=%s cli=%s" % (item.max_value, desc[:40], cli))

    print("\n%d checks, %d failed" % (CHECKS, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    # Blender background mode exits 0 even when the script raises, so turn
    # any exception (and any failed check) into a non-zero exit code.
    try:
        rc = main()
    except Exception:
        traceback.print_exc()
        rc = 1
    sys.exit(rc)
