"""Rebuild the desk chair in the base room as a Herman Miller Aeron.

blender -b art/room_base.blend -P scripts/model_room_chair.py

Everything in the chair collection is replaced and the open file is saved in
place, so the script can be run again after any change here. The chair is
seen from behind, so the shape that matters is the back: broad rounded
shoulders tapering through a waist, held by two yokes that sweep up from the
tilt, with the arms hung off its sides. The Pellicle is woven from real
strands; the website's chair mask needs those openings.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

COLLECTION = '05 Aeron style chair'
# Gas lift axis on the rug, turned a little so the back shows its outline.
PLACE = Matrix.Translation((-.67, .34, .026)) @ Matrix.Rotation(math.radians(-20), 4, 'Z')
UP, REAR, SIDE = Vector((0, 0, 1)), Vector((0, -1, 0)), Vector((1, 0, 0))

room = bpy.data.collections[COLLECTION]
for old in list(room.all_objects):
    data = old.data
    bpy.data.objects.remove(old, do_unlink=True)
    if isinstance(data, bpy.types.Mesh) and not data.users:
        bpy.data.meshes.remove(data)
FRAME = bpy.data.materials['Aeron graphite frame']
PELLICLE = bpy.data.materials['Aeron woven charcoal mesh']
random.seed(5)


# --- Shapes -------------------------------------------------------------------
def curve(points, closed=False, steps=6):
    """Smooth line through the points (Catmull-Rom)."""
    pts = [Vector(p) for p in points]
    last = len(pts) - 1
    out = []
    for i in range(len(pts) if closed else last):
        a, b, c, d = (pts[(i + k) % len(pts)] if closed else pts[min(max(i + k, 0), last)] for k in (-1, 0, 1, 2))
        for step in range(steps):
            t = step / steps
            out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
    return out if closed else out + [pts[-1]]


def mirrored(half):
    """Closed outline from its right half, listed from bottom centre to top centre."""
    return half + [(-x, y) for x, y in reversed(half[1:-1])]


def oval(a, b, power=2.6, count=20):
    """Superellipse: a rectangle with generously rounded corners."""
    out = []
    for i in range(count):
        c, s = math.cos(math.tau * i / count), math.sin(math.tau * i / count)
        out.append((a * math.copysign(abs(c) ** (2 / power), c), b * math.copysign(abs(s) ** (2 / power), s)))
    return out


def loft(rings, closed=False, caps=True):
    """Skin a list of equal-length rings; returns (verts, faces)."""
    n = len(rings[0])
    verts = [p for ring in rings for p in ring]
    faces = []
    for i in range(len(rings) if closed else len(rings) - 1):
        a, b = i * n, (i + 1) % len(rings) * n
        faces += [(a + j, a + (j + 1) % n, b + (j + 1) % n, b + j) for j in range(n)]
    if caps and not closed:
        faces += [tuple(range(n)), tuple(range(len(verts) - n, len(verts)))]
    return verts, faces


def sweep(path, radii, ref=UP, closed=False, sides=10, caps=True):
    """Tube along a path. radii is (across, along ref) or a function of 0..1."""
    last = len(path) - 1
    rings = []
    for i, p in enumerate(path):
        before = path[i - 1] if closed or i else p
        after = path[(i + 1) % len(path)] if closed or i < last else p
        tangent = (after - before).normalized()
        across = tangent.cross(ref).normalized()
        along = across.cross(tangent)
        a, b = radii(i / last) if callable(radii) else radii
        rings.append([p + across * a * math.cos(math.tau * k / sides) + along * b * math.sin(math.tau * k / sides)
                      for k in range(sides)])
    return loft(rings, closed, caps)


def taper(start, end):
    return lambda t: tuple(a + (b - a) * t for a, b in zip(start, end))


def weave(outline, surface, ref, spacing=.0095, gauge=.0021):
    """Strands both ways across an outline, each stopping at the frame."""
    pieces = []
    for axis in (0, 1):
        low, high = (f(p[axis] for p in outline) for f in (min, max))
        count = int((high - low) / spacing)
        for k in range(count + 1):
            fixed = low + (high - low - count * spacing) / 2 + k * spacing
            hits = sorted(p[1 - axis] + (fixed - p[axis]) / (q[axis] - p[axis]) * (q[1 - axis] - p[1 - axis])
                          for p, q in zip(outline, outline[1:] + outline[:1]) if (p[axis] - fixed) * (q[axis] - fixed) < 0)
            if len(hits) < 2:
                continue
            count = max(2, round((hits[-1] - hits[0]) / .025))
            run = [hits[0] + (hits[-1] - hits[0]) * i / count for i in range(count + 1)]
            path = [surface(*((fixed, v) if axis == 0 else (v, fixed))) for v in run]
            pieces.append(sweep(path, (gauge, gauge), ref, sides=4, caps=False))
    return pieces


def part(name, material, *pieces):
    """One object from many (verts, faces) pieces, in chair space."""
    verts, faces = [], []
    for piece_verts, piece_faces in pieces:
        faces += [tuple(i + len(verts) for i in face) for face in piece_faces]
        verts += piece_verts
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    build = bmesh.new()
    build.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(build, faces=build.faces)
    build.to_mesh(mesh)
    build.free()
    mesh.materials.append(material)
    mesh.polygons.foreach_set('use_smooth', [True] * len(mesh.polygons))
    obj = bpy.data.objects.new(name, mesh)
    obj.matrix_world = PLACE
    room.objects.link(obj)
    return obj


def both(piece):
    """A piece and its mirror image on the other side of the chair."""
    verts, faces = piece
    return piece, ([Vector((-v.x, v.y, v.z)) for v in verts], faces)


# --- Back ---------------------------------------------------------------------
# Across (u) and up (v) the back: wide shoulders, a waist, a narrow foot.
BACK = curve(mirrored([(0, 0), (.085, .002), (.14, .02), (.164, .075), (.166, .16), (.178, .26), (.212, .36),
                       (.245, .445), (.25, .515), (.215, .575), (.11, .598), (0, .6)]), closed=True)


def back(u, v, behind=0.0):
    """A point on the back: it leans, bulges at the lumbar and wraps the sitter."""
    def at(u, v):
        return Vector((u, -.24 - .12 * v + .035 * math.exp(-((v - .16) / .13) ** 2) + u * u, .455 + .993 * v))
    here = at(u, v)
    if behind:
        here += (at(u + .001, v) - here).cross(at(u, v + .001) - here).normalized() * behind
    return here


part('Aeron back frame', FRAME, sweep([back(u, v) for u, v in BACK], (.024, .014), REAR, closed=True))
part('Aeron Pellicle back', PELLICLE, *weave([tuple(p) for p in BACK], back, REAR))

# PostureFit SL: a spine up the middle carrying the sacral and lumbar pads.
posture = [sweep([Vector((0, -.19, .385))] + [back(0, v, .03) for v in (-.04, .03, .12, .2, .255)], (.022, .012), REAR)]
for centre, half_width, half_height in ((.07, .08, .04), (.18, .092, .045)):
    pad = [(x, y * (.72 + .28 * (x / half_width) ** 2)) for x, y in oval(half_width, half_height, 3, 24)]
    posture.append(loft([[back(x * scale, centre + y * scale, behind) for x, y in pad]
                         for scale, behind in ((.86, .003), (1, .008), (1, .017), (.8, .022))]))
part('Aeron PostureFit SL spine and pads', FRAME, *posture)

# The yokes: two arms from the tilt, out and up to the waist of the back.
yoke = curve([(.05, -.08, .37), (.08, -.2, .372), (.135, -.272, .425), (.168, -.268, .51), back(.172, .16, .016)], steps=5)
cross = sweep(curve([(-.085, -.2, .372), (0, -.215, .378), (.085, -.2, .372)], steps=4), (.02, .02), UP)
part('Aeron back yokes', FRAME, *both(sweep(yoke, taper((.02, .028), (.014, .02)), SIDE)), cross)

# --- Arms ---------------------------------------------------------------------
# Each arm is a stalk from the waist of the back, out and up to a slim pad.
stalk = sweep(curve([(.172, -.27, .52), (.215, -.262, .585), (.262, -.228, .64), (.29, -.16, .668)], steps=5),
              taper((.02, .022), (.02, .012)), UP)
pad_shape = [(x * (1 - .14 * y / .13), y) for x, y in oval(.048, .13)]
pad = loft([[Vector((.298 + x * scale + .05 * y, -.07 + y * scale, .683 + lift)) for x, y in pad_shape]
            for scale, lift in ((.8, -.012), (1, -.005), (1, .008), (.9, .015), (.55, .018))])
part('Aeron height adjustable arms', FRAME, *both(stalk))
part('Aeron arm pads', FRAME, *both(pad))

# --- Seat ---------------------------------------------------------------------
# Side to side (x) and rear to front (y): squared, wider ahead, falling away
# at the front edge.
SEAT = curve(mirrored([(0, -.215), (.11, -.213), (.2, -.185), (.238, -.1), (.25, .02), (.248, .13), (.215, .205),
                       (.12, .235), (0, .24)]), closed=True)


def seat(x, y, lift=0.0):
    return Vector((x, .03 + y, .445 + lift + .3 * x * x - 2.4 * max(0, y - .1) ** 2 + .9 * max(0, -y - .08) ** 2))


part('Aeron waterfall seat frame', FRAME, sweep([seat(x, y, -.006) for x, y in SEAT], (.019, .017), UP, closed=True))
part('Aeron Pellicle seat', PELLICLE, *weave([tuple(p) for p in SEAT], seat, UP))

# --- Tilt, gas lift and base ----------------------------------------------------
housing = loft([[Vector((x * scale, y, .372 + z * scale)) for x, z in oval(.1, .04, 3, 16)]
                for y, scale in ((-.15, .6), (-.13, 1), (.09, 1), (.12, .7))])
wing = sweep([Vector((.07, .03, .392)), Vector((.17, .04, .41)), seat(.238, .0, -.014)], (.03, .012), UP)
knob = sweep([Vector((.09, .05, .368)), Vector((.175, .05, .368))], (.024, .024), UP, sides=14)
lever = sweep([Vector((-.09, .02, .365)), Vector((-.19, .035, .372))], (.012, .006), UP)
part('Aeron tilt housing and tension knob', FRAME, housing, *both(wing), knob, lever)

part('Aeron gas lift', FRAME,
     sweep([Vector((0, 0, .1)), Vector((0, 0, .345))], (.024, .024), SIDE, sides=16),
     sweep([Vector((0, 0, .09)), Vector((0, 0, .15)), Vector((0, 0, .235))], taper((.043, .043), (.032, .032)), SIDE, sides=16))

legs, casters = [], []
for i in range(5):
    turn = Matrix.Rotation(math.radians(72 * i + 18), 3, 'Z')
    leg = curve([(0, 0, .128), (0, .12, .122), (0, .24, .1), (0, .322, .083)], steps=4)
    legs.append(sweep([turn @ p for p in leg], taper((.032, .03), (.018, .016)), UP))
    tip = turn @ Vector((0, .318, 0))
    trail = Matrix.Rotation(random.uniform(0, math.tau), 3, 'Z')
    axle = trail @ Vector((1, 0, 0))
    hub = tip + trail @ Vector((0, .018, .029))
    casters.append(sweep([tip + Vector((0, 0, .04)), tip + Vector((0, 0, .08))], (.011, .011), SIDE, sides=8))
    casters.append(sweep([hub - axle * .006, hub + axle * .006], (.02, .02), UP, sides=12))
    for side in (-1, 1):
        rim = [hub + axle * side * offset for offset in (.008, .011, .024, .027)]
        casters.append(sweep(rim, lambda t: (.022, .022) if t in (0, 1) else (.029, .029), UP, sides=14))
part('Aeron five star base', FRAME, *legs,
     sweep([Vector((0, 0, .085)), Vector((0, 0, .165))], (.05, .05), SIDE, sides=16))
part('Aeron twin wheel casters', FRAME, *casters)

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_mainfile()
print(f'Rebuilt the Aeron: {len(room.all_objects)} objects', flush=True)
