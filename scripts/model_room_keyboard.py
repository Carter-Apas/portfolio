"""Rebuild the desk keyboard as a ZSA Moonlander Mark I in Moonlit white.

blender -b art/room_base.blend -P scripts/model_room_keyboard.py

The two halves lie flat, parallel, and square to the front of the desk. Each
has its columnar key block, the angled thumb module with three piano keys and
the red key, and a wrist rest. Safe to run again: the previous keyboard is
removed first, and the open file is saved in place.
"""
import math

import bmesh
import bpy
from mathutils import Vector

COLLECTION = '04 Split keyboard and mouse'
REPLACED = ('Split keyboard', 'Thumb cluster purple key', 'Ergonomic palm support',
            'Keyboard USB cable', 'Moonlander')
RETIRED_MATERIALS = ('Ivory keyboard keys', 'Keyboard purple accents')

MAT_TOP = .792            # top of the desk mat the keyboard rests on
CENTRE = (-.62, .945)     # midpoint between the two key blocks
GAP = .118                # clear desk between the key blocks
P = .0245                 # key pitch; every size below is in pitches. Life size is .019,
                          # but the rows need the extra to read in a 1600 px frame.
HALF_W, HALF_D = 3.77 * P, 2.94 * P
# Columns run from the outer edge inward; the middle finger's sits highest.
COLUMN_KEYS = (5, 5, 5, 5, 5, 4, 3)
COLUMN_RISE = (0, 0, .2 * P, .35 * P, .2 * P, .09 * P, .09 * P)
THUMB_AT = (2.85 * P, -3.6 * P)   # centre of the piano keys, from the block's centre
THUMB_TURN = math.radians(33)

collection = bpy.data.collections[COLLECTION]


def srgb(code):
    """Linear RGBA from a hex colour as it should appear on screen."""
    channels = [int(code.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return (*[c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels], 1)


def material(name, code, roughness=.45, glow=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = srgb(code)
    shader = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value = srgb(code)
    shader.inputs['Roughness'].default_value = roughness
    shader.inputs['Emission Color'].default_value = srgb(code)
    shader.inputs['Emission Strength'].default_value = glow
    return mat


def rounded(corners, steps=5):
    """Outline whose (x, y, radius) corners are eased into curves."""
    outline = []
    for i, (x, y, radius) in enumerate(corners):
        here = Vector((x, y))
        before = Vector(corners[i - 1][:2]) - here
        after = Vector(corners[(i + 1) % len(corners)][:2]) - here
        start = here + before.normalized() * min(radius, before.length / 2)
        end = here + after.normalized() * min(radius, after.length / 2)
        for k in range(steps + 1 if radius else 1):
            t = k / steps
            outline.append(start.lerp(here, t).lerp(here.lerp(end, t), t))
    return outline


def box(x, y, half_w, half_d, radius=0.0):
    return rounded([(x - half_w, y - half_d, radius), (x + half_w, y - half_d, radius),
                    (x + half_w, y + half_d, radius), (x - half_w, y + half_d, radius)], 3)


def solid(name, shapes, mat, bevel=0.0):
    """One mesh of upright prisms; each shape is (outline, bottom, top, taper), heights in pitches."""
    bm = bmesh.new()
    for outline, bottom, top, taper in shapes:
        middle = sum(outline, Vector((0, 0))) / len(outline)
        low = [bm.verts.new((p.x, p.y, MAT_TOP + bottom * P)) for p in outline]
        high = [bm.verts.new((*(middle + (p - middle) * taper), MAT_TOP + top * P)) for p in outline]
        bm.faces.new(low)
        bm.faces.new(high)
        for i in range(len(outline)):
            bm.faces.new((low[i - 1], low[i], high[i], high[i - 1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if bevel:
        soften = obj.modifiers.new('Soft edges', 'BEVEL')
        soften.width, soften.segments = bevel, 2
    return obj


def cable(name, points, mat, radius=.0026):
    """A thin tube through the points, smoothed as a Catmull-Rom spline."""
    knots = [Vector(points[0])] + [Vector(p) for p in points] + [Vector(points[-1])]
    path = []
    for i in range(1, len(knots) - 2):
        a, b, c, d = knots[i - 1:i + 3]
        for k in range(8):
            t = k / 8
            path.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                              + (3 * b - a - 3 * c + d) * t ** 3))
    path.append(knots[-1])
    bm = bmesh.new()
    rings = []
    for i, point in enumerate(path):
        along = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        side = along.cross(Vector((0, 0, 1))).normalized()
        up = side.cross(along)
        rings.append([bm.verts.new(point + radius * (math.cos(a) * side + math.sin(a) * up))
                      for a in (math.tau * k / 6 for k in range(6))])
    for ring, following in zip(rings, rings[1:]):
        for k in range(6):
            bm.faces.new((ring[k - 1], ring[k], following[k], following[k - 1]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    collection.objects.link(bpy.data.objects.new(name, mesh))


# --- Clear the previous keyboard ------------------------------------------------
for obj in [o for o in collection.objects if o.name.startswith(REPLACED)]:
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)
for name in RETIRED_MATERIALS:
    stale = bpy.data.materials.get(name)
    if stale and stale.users == 0:
        bpy.data.materials.remove(stale)

case_white = material('Moonlander Moonlit white case', '#d9d8d2', .5)
cap_white = material('Moonlander white keycaps', '#f1f0ea', .4)
backlight = material('Moonlander backlit key skirts', '#7f9bd0', .5, .5)
launch_red = material('Moonlander red launch key', '#dc4a3f', .4, .15)
cable_white = material('Moonlander white cable', '#e9e7e0', .5)


# --- Two mirrored halves --------------------------------------------------------
def build_half(label, centre_x, inward):
    """One half, drawn with +x toward the other half and +y away from the chair."""
    def place(outline):
        return [Vector((centre_x + inward * p.x, CENTRE[1] + p.y)) for p in outline]

    def thumb(outline):
        """From the thumb module's own axes: u along the piano keys, v toward the red key."""
        c, s = math.cos(THUMB_TURN), math.sin(THUMB_TURN)
        return place([Vector((THUMB_AT[0] + p.x * c + p.y * s, THUMB_AT[1] - p.x * s + p.y * c))
                      for p in outline])

    name = f'Moonlander {label}'
    solid(f'{name} key block', [(place(box(0, 0, HALF_W, HALF_D, .4 * P)), 0, .66, 1)], case_white, .003)
    solid(f'{name} wrist rest', [(place(rounded([
        (-HALF_W, -HALF_D - .09 * P, .18 * P), (1.05 * P, -HALF_D - .09 * P, .35 * P),
        (.48 * P, -5.5 * P, 1.75 * P), (.26 * P, -8.4 * P, 1.97 * P), (-HALF_W, -8.4 * P, 1.97 * P)], 6)),
        0, .42, 1)], case_white, .004)
    solid(f'{name} thumb module', [(thumb(box(0, .52 * P, 1.62 * P, 1.5 * P, .4 * P)), 0, .69, 1)],
          case_white, .003)
    # Each key stands on a short lit skirt, the glow that leaks out under the caps.
    top_row = HALF_D - .24 * P - max(COLUMN_RISE) - P / 2
    keys = [((column - 3) * P, top_row - row * P + COLUMN_RISE[column])
            for column, count in enumerate(COLUMN_KEYS) for row in range(count)]
    solid(f'{name} key backlight',
          [(place(box(x, y, .44 * P, .44 * P)), .66, 1.0, .94) for x, y in keys]
          + [(thumb(box(u * P, 0, .44 * P, .82 * P)), .69, 1.03, .94) for u in (-1, 0, 1)], backlight)
    solid(f'{name} keycaps',
          [(place(box(x, y, .4 * P, .4 * P)), 1.0, 1.2, .84) for x, y in keys]
          + [(thumb(box(u * P, 0, .4 * P, .78 * P)), 1.03, 1.23, .86) for u in (-1, 0, 1)], cap_white)
    solid(f'{name} red launch key', [(thumb(rounded([
        (-.62 * P, .95 * P, .13 * P), (.72 * P, .95 * P, .13 * P), (.95 * P, 1.45 * P, .18 * P),
        (.35 * P, 1.88 * P, .18 * P), (-.62 * P, 1.78 * P, .13 * P)], 3)), .69, 1.28, .82)], launch_red)


left_x = CENTRE[0] - GAP / 2 - HALF_W
right_x = CENTRE[0] + GAP / 2 + HALF_W
build_half('left', left_x, 1)
build_half('right', right_x, -1)

# --- Cables: USB back to the monitor arm clamp, and the link between halves ------
back = CENTRE[1] + HALF_D
port = MAT_TOP + .4 * P
lying = MAT_TOP + .003
cable('Moonlander USB cable', [
    (left_x - 2 * P, back - .004, port), (left_x - 2.05 * P, back + .03, lying),
    (left_x - .062, back + .12, lying), (left_x - .05, back + .18, lying - .004),
    (-.8, 1.285, lying - .004)], cable_white)
cable('Moonlander TRRS link cable', [
    (left_x + 2.7 * P, back - .004, port), (left_x + 2.9 * P, back + .03, lying),
    (CENTRE[0] - .035, back + .066, lying), (CENTRE[0] + .035, back + .066, lying),
    (right_x - 2.9 * P, back + .03, lying), (right_x - 2.7 * P, back - .004, port)], cable_white)

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_mainfile()
print(f'Rebuilt the Moonlander: {len(collection.objects)} objects in {COLLECTION}', flush=True)
