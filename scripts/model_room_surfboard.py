"""Rebuild the leaning surfboard as a Firewire Mashup (Mannkine + Machado, Helium).

blender -b art/room_base.blend -P scripts/model_room_surfboard.py

Everything in the '10 Surfboard' collection is replaced and the open scene is
saved in place, so the script can be run again after changing a number below.
The board is a 5'10": a pulled-in pointed nose, the wide point just forward of
centre and a swallow tail, in white with a black rail band that gives way to
bare paulownia near the tail. Five fin boxes sit under the tail, set up as a
thruster, and the bottom leans on the back wall so the deck faces the room.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

LENGTH, WIDTH, THICK = 1.778, .51, .07  # 5'10" x 20 1/16" x 2 3/4"
LEAN = .15                              # radians away from upright
CENTRE_X, WALL_Y, FLOOR_Z = 2.147, 1.588, .014
NOTCH = .042                            # depth of the swallow, as a share of the length
RAIL_SWAP = .23                         # the black rail band stops here; timber shows below
ACROSS = 10                             # facets from the stringer to the rail

# Share of the full size at each station, measured from the tail (0) to the nose (1).
OUTLINE = [(0, .56), (.03, .63), (.08, .715), (.17, .83), (.3, .945), (.42, .992), (.52, 1), (.62, .975),
           (.72, .905), (.8, .8), (.87, .655), (.93, .46), (.97, .28), (.99, .15), (1, .02)]
FOIL = [(0, .3), (.06, .52), (.2, .85), (.45, 1), (.6, .98), (.8, .72), (.93, .42), (1, .2)]
STATIONS = sorted({0, .006, .014, .024, .034, NOTCH, .055, .075, .1, .13, .16, .19, RAIL_SWAP,
                   *[round(.26 + .04 * i, 2) for i in range(16)], .89, .92, .945, .965, .98, .99, .996, 1})

collection = bpy.data.collections['10 Surfboard']
for old in list(collection.all_objects):
    data = old.data
    bpy.data.objects.remove(old, do_unlink=True)
    if data and not data.users:
        (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.curves).remove(data)
for stale in list(bpy.data.materials):
    if stale.name.startswith('Surfboard ') and not stale.users:
        bpy.data.materials.remove(stale)


def paint(name, colour, roughness):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    shader = mat.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = (*colour, 1)
    shader.inputs['Roughness'].default_value = roughness
    return mat


WHITE = paint('Surfboard white Helium skin', (.84, .84, .8), .3)
BLACK = paint('Surfboard black rail band', (.018, .02, .024), .4)
TIMBER = paint('Surfboard bare paulownia rail', (.56, .39, .21), .5)
INK = paint('Surfboard black deck marks', (.02, .022, .028), .6)
FOAM = paint('Surfboard grey tail pad foam', (.43, .44, .43), .92)
GLASS = paint('Surfboard pale glass fins', (.78, .78, .7), .25)
RUBBER = bpy.data.materials['Desk black rubber']


def through(points, t):
    """Smooth value through (t, value) points."""
    i = next((k for k in range(len(points) - 1) if t <= points[k + 1][0]), len(points) - 2)
    (t0, v0), (t1, v1) = points[i], points[i + 1]
    before, after = points[max(i - 1, 0)], points[min(i + 2, len(points) - 1)]
    m0, m1 = (v1 - before[1]) / (t1 - before[0]), (after[1] - v0) / (after[0] - t0)
    u, span = (t - t0) / (t1 - t0), t1 - t0
    return ((2 * u ** 3 - 3 * u ** 2 + 1) * v0 + (u ** 3 - 2 * u ** 2 + u) * span * m0
            + (3 * u ** 2 - 2 * u ** 3) * v1 + (u ** 3 - u ** 2) * span * m1)


def rail(t):
    return WIDTH / 2 * through(OUTLINE, t)


def notch(t):
    """Inner edge of each tail lobe; zero once the two lobes have joined."""
    return rail(0) * (1 - t / NOTCH) if t < NOTCH else 0


def rocker(t):
    return .1 * max(0, (t - .45) / .55) ** 2.4 + .04 * max(0, (.45 - t) / .45) ** 2.2


def skin(x, t, side=1):
    """Point on the deck (side 1) or bottom (side -1), in the board's own axes."""
    inner, thick = notch(t), THICK * through(FOIL, t)
    a = min(1, max(0, (abs(x) - inner) / max(rail(t) - inner, 1e-6)))
    dome = .62 * thick * (1 - a ** 2.6) ** .5 if side > 0 else -.38 * thick * (1 - a ** 4) ** .5
    return Vector((x, t * LENGTH, rocker(t) + dome))


def welded(name, verts, faces, materials, face_materials=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for mat in materials:
        mesh.materials.append(mat)
    if face_materials:
        mesh.polygons.foreach_set('material_index', face_materials)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    if smooth:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(50))
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


# --- The board: one ring of points per station, for each half ---------------------
verts, faces, face_materials = [], [], []
fractions = [math.sin(math.pi / 2 * j / ACROSS) for j in range(ACROSS + 1)]
ring = 2 * ACROSS + 1
for half in (1, -1):
    start = len(verts)
    for t in STATIONS:
        inner, outer = notch(t), rail(t)
        xs = [half * (inner + (outer - inner) * a) for a in fractions]
        verts += [skin(x, t) for x in xs] + [skin(x, t, -1) for x in reversed(xs[:-1])]
    for i, t in enumerate(STATIONS[:-1]):
        split = t < NOTCH
        for k in range(ring if split else ring - 1):
            a, b = start + i * ring + k, start + i * ring + (k + 1) % ring
            faces.append((a, b, b + ring, a + ring))
            on_rail = ACROSS - 3 <= k < ACROSS + 2
            face_materials.append((2 if STATIONS[i + 1] <= RAIL_SWAP else 1) if on_rail else 0)
    faces.append(tuple(range(start + (len(STATIONS) - 1) * ring, start + len(STATIONS) * ring)))
    face_materials.append(1)
board = welded('Mashup swallow tail surfboard', verts, faces, [WHITE, BLACK, TIMBER], face_materials, smooth=True)

# Stand it up: tail tips on the carpet, bottom resting against the wall. The pose is
# written into each mesh, so the exporter's bounding boxes stay tight around the board.
tilt = Matrix.Rotation(math.pi / 2 - LEAN, 4, 'X')
stood = [tilt @ v for v in verts]
place = Matrix.Translation((CENTRE_X, WALL_Y - max(v.y for v in stood), FLOOR_Z - min(v.z for v in stood))) @ tilt
board.data.transform(place)


def laid(name, shapes, material, lift=.0012, side=1, thick=0):
    """Flat marks following the skin; each shape is a list of (x, t) corners."""
    points, loops = [], []
    for shape in shapes:
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(shape, shape[1:] + shape[:1]))
        shape = shape if area * side > 0 else shape[::-1]
        loops.append(range(len(points), len(points) + len(shape)))
        points += [skin(x, t, side) + Vector((0, 0, lift * side)) for x, t in shape]
    obj = welded(name, points, loops, [material])
    if thick:
        raised = obj.modifiers.new('Thickness', 'SOLIDIFY')
        raised.thickness, raised.offset = thick, side
    obj.data.transform(place)
    return obj


def patch(x0, x1, back, front, columns=4, rows=6):
    """Quads filling a strip whose back and front edges depend on x."""
    xs = [x0 + (x1 - x0) * i / columns for i in range(columns + 1)]
    at = lambda x, r: (x, back(x) + (front(x) - back(x)) * r / rows)  # noqa: E731
    return [[at(xs[c], r), at(xs[c + 1], r), at(xs[c + 1], r + 1), at(xs[c], r + 1)]
            for c in range(columns) for r in range(rows)]


def box(x0, x1, t0, t1):
    return patch(x0, x1, lambda x: t0, lambda x: t1, 1, 1)


# --- Deck marks ---------------------------------------------------------------------
# The maker's mark: a dart with feathers tucked into its notch, forward and off to one side.
dart = [[(0, .652), (.46, 1), (.41, .7)], [(.46, 1), (.6, 0), (.41, .7)]]
feathers = [(.13, .66), (.27, .66), (.07, .545), (.22, .53), (.31, .41), (.37, .27)]
dart += [[(p, q), (p + .1, q), (p + .13, q - .085), (p + .03, q - .085)] for p, q in feathers]
laid('Surfboard dart maker mark', [[(.07 + .19 * p, .64 + .105 * q) for p, q in part] for part in dart], INK)
# Model name as a row of letter blocks over a rule, a finer line, then the Helium shield.
lettering = [box(-.049 + .0175 * i, -.0385 + .0175 * i, .307, .3145) for i in range(6)]
lettering += [box(-.053, .053, .3005, .3025)] + [box(-.064 + .0165 * i, -.052 + .0165 * i, .2935, .2965) for i in range(8)]
shield = [[(-.024, .276), (-.024, .254), (0, .245), (.024, .254), (.024, .276)]]
laid('Surfboard model lettering and Helium shield', [quad for part in lettering for quad in part] + shield, INK)
laid('Surfboard shield letter', box(-.011, -.005, .2535, .2715) + box(.005, .011, .2535, .2715) + box(-.005, .005, .2605, .2645),
     WHITE, lift=.002)
laid('Surfboard stringer line', patch(-.002, .002, lambda x: .05, lambda x: .246, 1, 12), INK)
laid('Surfboard leash plug', [[(.092 + .012 * math.cos(i * math.pi / 8), .027 + .012 / LENGTH * math.sin(i * math.pi / 8))
                               for i in range(16)]], INK, thick=.003)

# --- Tail pad: three grey strips fanning forward, with a dark kick at the back ---------
pad = []
for x0, x1, reach in ((-.044, .044, .236), (.052, .148, .218), (-.148, -.052, .218)):
    pad += patch(x0, x1, lambda x: .08, lambda x, reach=reach: reach - .3 * abs(x))
laid('Surfboard grey tail pad', pad, FOAM, thick=.005)
laid('Surfboard tail pad kick', patch(-.148, .148, lambda x: .062, lambda x: .08, 8, 1), RUBBER, thick=.022)

# --- Fins: five boxes, with a thruster set fitted ------------------------------------
FIN = [(.112, 0), (.098, .03), (.072, .066), (.036, .096), (-.004, .113), (-.03, .116), (-.021, .1),
       (-.004, .07), (.006, .035), (0, 0)]
slots = [(0, .048)] + [(side * (rail(t + .03) - inset), t) for t, inset in ((.165, .034), (.1, .075)) for side in (1, -1)]
laid('Surfboard five fin boxes', [quad for x, t in slots for quad in box(x - .006, x + .006, t, t + .112 / LENGTH)],
     RUBBER, lift=.0008, side=-1)
for x, t in slots[:3]:
    side = (x > 0) - (x < 0)
    turn = Matrix.Rotation(side * .05, 4, 'Z') @ Matrix.Rotation(-side * .1, 4, 'Y')
    base = skin(x, t, -1) + Vector((0, 0, .004))
    sides = [[base + turn @ Vector((w, along, -deep)) for along, deep in FIN] for w in (-.003, .003)]
    count = len(FIN)
    fin_faces = [tuple(range(count)), tuple(range(count, 2 * count))]
    fin_faces += [(i, (i + 1) % count, count + (i + 1) % count, count + i) for i in range(count)]
    fin = welded('Surfboard thruster fin', sides[0] + sides[1], fin_faces, [GLASS])
    fin.data.transform(place)


# --- Leash: from the plug, over the tail and coiled loosely on the carpet -------------
def cord(name, points, radius, closed=False):
    curve = bpy.data.curves.new(name, 'CURVE')
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.resolution_u = '3D', radius, 2, 8
    spline = curve.splines.new('NURBS')
    spline.points.add(len(points) - 1)
    for point, position in zip(spline.points, points):
        point.co = (*position, 1)
    spline.order_u, spline.use_endpoint_u, spline.use_cyclic_u = 3, not closed, closed
    shape = bpy.data.objects.new(name, curve)
    mesh = bpy.data.meshes.new_from_object(shape)
    bpy.data.objects.remove(shape)
    bpy.data.curves.remove(curve)
    mesh.materials.append(RUBBER)
    mesh.shade_smooth()
    shape = bpy.data.objects.new(name, mesh)
    # Visitors walk over the leash, so the exporter keeps it out of the surfboard mask.
    shape['lies_on_floor'] = True
    collection.objects.link(shape)


plug = place @ (skin(.092, .027) + Vector((0, 0, .004)))
floor = FLOOR_Z + .006
cord('Surfboard leash', [plug, plug + Vector((.005, -.03, .0)), (plug.x + .03, plug.y - .07, floor + .01),
                         (2.32, 1.24, floor), (2.41, 1.19, floor), (2.42, 1.1, floor), (2.34, 1.05, floor),
                         (2.24, 1.08, floor), (2.21, 1.16, floor)], .0045)
cord('Surfboard leash ankle cuff', [(2.21 + .034 * math.cos(i * math.pi / 4), 1.19 + .034 * math.sin(i * math.pi / 4), floor + .012)
                                    for i in range(8)], .011, closed=True)

bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_mainfile()
print(f'Rebuilt the Mashup surfboard: {len(collection.all_objects)} objects', flush=True)
