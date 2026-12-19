"""Build the Orbit practice rig for the Planeptune Studio guide.

Run with Blender 4.5 in background mode. The script creates a fresh scene
in memory and writes one new .blend. It never needs a game directory.
"""
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector


def destination():
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError("Run on a fresh background session, without a scene file.")
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) != 1:
        raise ValueError("Pass one new output path after --, e.g. Orbit.blend")
    out = Path(args[0]).resolve()
    if out.suffix.lower() != ".blend" or not out.parent.is_dir():
        raise ValueError("Choose a .blend file inside an existing folder.")
    if out.exists():
        raise FileExistsError(out)
    return out


def make_rig():
    arm = bpy.data.armatures.new("Orbit")
    rig = bpy.data.objects.new("Orbit", arm)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    def joint(name, parent, start, end):
        bone = arm.edit_bones.new(name)
        bone.head, bone.tail = start, end
        if parent:
            bone.parent = arm.edit_bones[parent]

    joint("Hips", None, (0, 0, .86), (0, 0, .98))
    joint("Spine2", "Hips", (0, 0, .98), (0, 0, 1.33))
    joint("Neck", "Spine2", (0, 0, 1.33), (0, 0, 1.42))
    joint("Head", "Neck", (0, 0, 1.42), (0, 0, 1.70))
    for side, sign in SIDES:
        def limb(suffix, parent, a, b):
            joint(side + suffix, parent, (sign * a[0], a[1], a[2]),
                  (sign * b[0], b[1], b[2]))
        limb("Arm", "Spine2", (.18, 0, 1.27), (.47, 0, 1.27))
        limb("ForeArm", side + "Arm", (.47, 0, 1.27), (.73, 0, 1.27))
        limb("Hand", side + "ForeArm", (.73, 0, 1.27), (.86, 0, 1.27))
        limb("UpLeg", "Hips", (.105, 0, .86), (.105, 0, .49))
        limb("Leg", side + "UpLeg", (.105, 0, .49), (.105, 0, .13))
        limb("Foot", side + "Leg", (.105, 0, .13), (.105, -.17, .06))

    bpy.ops.object.mode_set(mode="OBJECT")
    rig.select_set(False)
    rig.data.display_type = "STICK"
    return rig


def make_shell(rig):
    paints = {}
    for name, rgb in {
        "Porcelain": (.86, .91, 1.0),
        "Midnight": (.028, .042, .11),
        "Cobalt": (.14, .12, .70),
        "Jade": (.035, .88, .68),
        "Amber": (1.0, .38, .08),
    }.items():
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*rgb, 1)
        paints[name] = mat

    def piece(bone, paint, centre, size, bevel=0):
        shape = bmesh.new()
        # A rounded panel is a sphere with a flatter cross section.
        bmesh.ops.create_uvsphere(shape, u_segments=24, v_segments=16, radius=1)
        power = min(.62, .2 + bevel / min(size)) if bevel else 1.0

        def scaled(value, length):
            if abs(value) < .00001:
                return 0
            return (.5 if value > 0 else -.5) * length * (abs(value) ** power)

        for vertex in shape.verts:
            vertex.co = Vector(tuple(scaled(v, d) for v, d in zip(vertex.co, size)))
        bmesh.ops.translate(shape, verts=list(shape.verts), vec=Vector(centre))
        for face in shape.faces:
            face.smooth = True
        shape.normal_update()
        mesh = bpy.data.meshes.new(bone + "." + paint)
        shape.to_mesh(mesh)
        shape.free()
        obj = bpy.data.objects.new(mesh.name, mesh)
        bpy.context.collection.objects.link(obj)
        mesh.materials.append(paints[paint])
        group = obj.vertex_groups.new(name=bone)
        group.add(list(range(len(mesh.vertices))), 1.0, "REPLACE")
        obj.modifiers.new("Orbit", "ARMATURE").object = rig
        obj.parent = rig

    piece("Hips", "Cobalt", (0, 0, .88), (.34, .235, .18), .07)
    piece("Hips", "Midnight", (0, 0, .99), (.22, .17, .18), .05)
    piece("Spine2", "Jade", (0, 0, 1.02), (.245, .185, .038), .014)
    piece("Spine2", "Porcelain", (0, 0, 1.18), (.365, .25, .285), .08)
    piece("Spine2", "Cobalt", (0, -.125, 1.19), (.18, .026, .118), .012)
    piece("Spine2", "Jade", (0, -.142, 1.19), (.106, .012, .032), .005)
    piece("Neck", "Midnight", (0, 0, 1.36), (.15, .15, .17))
    piece("Neck", "Amber", (0, 0, 1.345), (.25, .23, .052), .022)
    piece("Head", "Porcelain", (0, 0, 1.55), (.405, .34, .32), .091)
    piece("Head", "Midnight", (0, -.148, 1.55), (.346, .10, .183), .049)
    for side, s in SIDES:
        def part(bone, paint, x, y, z, size, edge=0):
            piece(side + bone, paint, (x * s, y, z), size, edge)

        piece("Head", "Jade", (s * .073, -.20, 1.55), (.044, .017, .093), .008)
        piece("Head", "Cobalt", (s * .202, 0, 1.55), (.062, .16, .183), .03)
        piece("Head", "Amber", (s * .23, 0, 1.55), (.029, .095, .108), .012)
        part("Arm", "Cobalt", .213, 0, 1.27, (.18, .18, .185))
        part("Arm", "Porcelain", .35, 0, 1.27, (.203, .125, .13), .036)
        part("ForeArm", "Midnight", .47, 0, 1.27, (.122, .12, .12))
        part("ForeArm", "Porcelain", .60, 0, 1.27, (.19, .145, .15), .04)
        part("ForeArm", "Jade", .672, 0, 1.27, (.026, .15, .155), .012)
        part("Hand", "Cobalt", .77, 0, 1.27, (.147, .125, .118), .045)
        part("Hand", "Midnight", .76, -.05, 1.232, (.073, .08, .066))
        part("UpLeg", "Midnight", .105, 0, .78, (.155, .152, .18))
        part("UpLeg", "Porcelain", .105, 0, .659, (.156, .158, .27), .05)
        part("Leg", "Cobalt", .105, 0, .49, (.15, .172, .165))
        part("Leg", "Porcelain", .105, 0, .315, (.162, .178, .313), .046)
        part("Leg", "Jade", .105, 0, .217, (.17, .184, .032), .015)
        part("Foot", "Midnight", .105, -.04, .053, (.182, .315, .106), .04)
        part("Foot", "Cobalt", .105, -.04, .114, (.18, .312, .123), .049)
        part("Foot", "Amber", .105, -.16, .13, (.11, .069, .067), .02)


SIDES = (("Left", 1), ("Right", -1))
if __name__ == "__main__":
    output = destination()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    rig = make_rig()
    make_shell(rig)
    assert len(rig.data.bones) == 16
    if output.exists():
        raise FileExistsError(output)
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True)
    print("Created", output)
