"""Style the base room as a calm, storybook golden-hour scene.

blender -b art/room_base.blend -P scripts/style_room_golden_hour.py

The base room holds the geometry, props and camera. This script adds only the
look and saves it as art/room_golden_hour.blend with its render beside it.

One low sun lights the room, so every patch of light and every shadow follows
the same direction. It enters through the window in the back wall and through
a tall window in the cut-away left wall, which is never seen but throws its
panes across the floor and up the right wall. The photographic tree is replaced
by flat painted foliage, the plaster and floor are calmed down, and the room is
rendered on a transparent film so the website can run one backdrop gradient
behind it.

Set STUDIO_PREVIEW=<percent> to render a quick test to STUDIO_PREVIEW_OUT
without saving the scene. STUDIO_PREVIEW_CROP=x0,y0,x1,y1 (fractions of the
frame, measured from the top left) limits the test to one area, so a percent
above 100 gives a close-up of a single prop.
"""
import math
import os
import random
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
STYLED = ROOT / 'art/room_golden_hour'
PREVIEW = int(os.environ.get('STUDIO_PREVIEW', '0'))

scene = bpy.context.scene
if scene.get('golden_hour'):
    raise RuntimeError('This scene is already styled; run this on art/room_base.blend')


def srgb(code, alpha=1.0):
    """Linear RGBA from a hex colour as it should appear on screen."""
    channels = [int(code.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return (*[c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels], alpha)


def remove(name):
    obj = bpy.data.objects.get(name)
    if obj:
        bpy.data.objects.remove(obj, do_unlink=True)


def flat_material(name, code, strength=1.0):
    """Unlit paint: the colour on screen is the colour chosen here."""
    mat = bpy.data.materials.new(name)
    nodes = mat.node_tree.nodes
    nodes.clear()
    emission = nodes.new('ShaderNodeEmission')
    emission.inputs['Color'].default_value = srgb(code)
    emission.inputs['Strength'].default_value = strength
    output = nodes.new('ShaderNodeOutputMaterial')
    mat.node_tree.links.new(emission.outputs['Emission'], output.inputs['Surface'])
    return mat


def mesh_object(name, verts, faces, materials, face_materials, collection):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    for mat in materials:
        mesh.materials.append(mat)
    mesh.polygons.foreach_set('material_index', face_materials)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


# --- One sun -----------------------------------------------------------------
# Azimuth is measured from +X towards -Y: the light crosses the room from the
# cut-away left wall to the right wall, drifting gently towards the front.
AZIMUTH = math.radians(float(os.environ.get('STUDIO_SUN_AZ', '8')))
ELEVATION = math.radians(float(os.environ.get('STUDIO_SUN_EL', '18')))
travel = Vector((math.cos(ELEVATION) * math.cos(AZIMUTH),
                 -math.cos(ELEVATION) * math.sin(AZIMUTH),
                 -math.sin(ELEVATION)))
across = Vector((math.sin(AZIMUTH), math.cos(AZIMUTH), 0))
upward = travel.cross(across)

light_collection = bpy.data.collections['Warm window sunlight and foliage']
for name in ['Late afternoon window sun', 'Window floor beam',
             'Exterior foliage casting window shadows',
             'Cutaway left side sunlight blocker', 'Cutaway ceiling sunlight blocker']:
    remove(name)
for index in range(4):
    stale = bpy.data.materials.get(f'Window foliage {index}')
    if stale and not stale.users:
        bpy.data.materials.remove(stale)


def add_sun(name, energy, colour):
    data = bpy.data.lights.new(name, 'SUN')
    data.color = srgb(colour)[:3]
    data.energy = energy
    data.angle = math.radians(float(os.environ.get('STUDIO_SUN_SOFT', '.35')))
    obj = bpy.data.objects.new(name, data)
    obj.location = Vector((-1.6, -.2, 1.5)) - travel * 5
    obj.rotation_euler = travel.to_track_quat('-Z', 'Y').to_euler()
    light_collection.objects.link(obj)
    return obj


def receivers(light, name, objects, state):
    group = bpy.data.collections.new(name)
    for obj in objects:
        group.objects.link(obj)
    for entry in group.collection_objects:
        entry.light_linking.link_state = state
    light.light_linking.receiver_collection = group


# A sun this low only grazes the floor. A second sun with the same direction,
# and so the same shadows, lifts the floor and rug to match the lit wall.
floor = [bpy.data.objects['Larger room carpet'], bpy.data.objects['Desk chair rug']]
sun = add_sun('Golden hour sun', float(os.environ.get('STUDIO_SUN', '2.2')), '#ffb85c')
floor_sun = add_sun('Golden hour sun on the floor', float(os.environ.get('STUDIO_FLOOR_SUN', '3.5')), '#ffae48')
receivers(sun, 'Sun skips the floor', floor, 'EXCLUDE')
receivers(floor_sun, 'Floor sun reaches only the floor', floor, 'INCLUDE')

# Raise the blind so more of the pane is open to the evening.
BLIND_BOTTOM = 1.96
blind = bpy.data.objects['Partially lowered roller blind']
blind_top = max((blind.matrix_world @ Vector(c)).z for c in blind.bound_box)
for vertex in blind.data.vertices:
    world = blind.matrix_world @ vertex.co
    if world.z < blind_top - .01:
        world.z = BLIND_BOTTOM
        vertex.co = blind.matrix_world.inverted() @ world
bpy.data.objects['Blind bottom weight'].location.z = BLIND_BOTTOM

# --- The walls that were cut away ----------------------------------------------
# Hidden from the camera, they keep the sun out except through the unseen
# left-hand window, whose mullion divides the light into two panes.
LEFT, TOP = -1.615, 2.75
WIN_Y = (float(os.environ.get('STUDIO_WIN_Y0', '-.85')), float(os.environ.get('STUDIO_WIN_Y1', '.45')))
WIN_Z = (float(os.environ.get('STUDIO_WIN_Z0', '.4')), 2.6)
MULLION = .04
mid = sum(WIN_Y) / 2
shell_verts, shell_faces = [], []


def quad(a, b, c, d):
    shell_faces.append(list(range(len(shell_verts), len(shell_verts) + 4)))
    shell_verts.extend([a, b, c, d])


def left_wall(y0, y1, z0, z1):
    quad((LEFT, y0, z0), (LEFT, y1, z0), (LEFT, y1, z1), (LEFT, y0, z1))


left_wall(-1.75, 1.75, .02, WIN_Z[0])
left_wall(-1.75, 1.75, WIN_Z[1], TOP)
left_wall(-1.75, WIN_Y[0], WIN_Z[0], WIN_Z[1])
left_wall(WIN_Y[1], 1.75, WIN_Z[0], WIN_Z[1])
left_wall(mid - MULLION, mid + MULLION, WIN_Z[0], WIN_Z[1])
quad((LEFT, -1.75, TOP), (2.65, -1.75, TOP), (2.65, 1.75, TOP), (LEFT, 1.75, TOP))
quad((LEFT, 1.72, 2.2), (2.65, 1.72, 2.2), (2.65, 1.72, TOP), (LEFT, 1.72, TOP))
shell = mesh_object('Unseen walls and window shaping the sunlight', shell_verts, shell_faces,
                    [bpy.data.materials['Invisible sunlight blockers']],
                    [0] * len(shell_faces), light_collection)
shell.visible_camera = False

# --- Leaves that only cast shadows ---------------------------------------------
# Hand-shaped clusters hang outside both windows, facing the sun. They are
# hidden from the camera and from bounce light, so they only dapple the beams.
rng = random.Random(int(os.environ.get('STUDIO_LEAF_SEED', '11')))
LEAF = [(0, 0), (.3, .5), (.68, .4), (1, 0), (.68, -.4), (.3, -.5)]
shadow_verts, shadow_faces = [], []


def leaf_cluster(point, radius):
    centre = point - travel * rng.uniform(.3, 1.0)
    tilt_u = (across + travel * rng.uniform(-.3, .3)).normalized()
    tilt_v = (upward + travel * rng.uniform(-.3, .3)).normalized()
    count = rng.choice([5, 5, 6, 6, 7])
    turn = rng.uniform(0, math.tau)
    for leaf in range(count):
        angle = turn + math.tau * leaf / count + rng.uniform(-.4, .4)
        length = radius * rng.uniform(.7, 1.2)
        width = length * rng.uniform(.36, .5)
        base = len(shadow_verts)
        for along, side in LEAF:
            du = math.cos(angle) * along * length - math.sin(angle) * side * width
            dv = math.sin(angle) * along * length + math.cos(angle) * side * width
            # Flattened, so the low sun stretches them back to leaf shapes on the floor.
            shadow_verts.append(centre + tilt_u * du + tilt_v * dv * .62)
        shadow_faces.append(list(range(base, base + len(LEAF))))


def bough(to_point, start, end, clusters):
    """A leafy branch reaching into a window from its edge, thinning to the tip."""
    for step in range(clusters):
        along = step / max(1, clusters - 1)
        sag = math.sin(along * math.pi) * rng.uniform(-.08, .08)
        a = start[0] + (end[0] - start[0]) * along + rng.uniform(-.09, .09)
        b = start[1] + (end[1] - start[1]) * along + sag + rng.uniform(-.09, .09)
        leaf_cluster(to_point(a, b), rng.uniform(.12, .17) * (1.1 - .4 * along))


def left_pane(y, z):
    return Vector((LEFT, y, z))


def back_pane(x, z):
    return Vector((x, 1.71, z))


# Boughs hang over the top and sides of the unseen window, so foliage frames
# the light and leaves the middle of each pane clear.
for start, end, clusters in [((.7, 2.65), (-.25, 1.95), 10), ((-1.05, 2.7), (-.35, 2.25), 8),
                             ((-1.0, 1.95), (-.5, 1.55), 6), ((.65, 1.6), (.05, 1.15), 7),
                             ((-1.0, .9), (-.3, .75), 6), ((.6, .5), (.25, .7), 4)]:
    bough(left_pane, start, end, clusters)
for stray in [(-.55, 1.1), (.22, 1.8)]:
    leaf_cluster(left_pane(*stray), .13)
for start, end, clusters in [((-1.45, 2.05), (-.8, 1.6), 5), ((-.2, 2.1), (-.6, 1.85), 3)]:
    bough(back_pane, start, end, clusters)

shadow_leaves = mesh_object('Leaf shadows cast through the windows', shadow_verts, shadow_faces,
                            [bpy.data.materials['Invisible sunlight blockers']],
                            [0] * len(shadow_faces), light_collection)
shadow_leaves.visible_camera = False
shadow_leaves.visible_diffuse = False
shadow_leaves.visible_glossy = False
shadow_leaves.visible_transmission = False

# --- Painted view through the window -------------------------------------------
sky = bpy.data.objects['Window exterior pale sky']
SKY_Y = 1.752
for vertex, (x, z) in zip(sky.data.vertices, [(-1.36, .74), (.64, .74), (.64, 2.1), (-1.36, 2.1)]):
    vertex.co = (x, SKY_Y, z)
sky.data.polygons[0].vertices = [0, 1, 2, 3]
sky.data.update()
sky.visible_shadow = False
sky_mat = bpy.data.materials['Window pale warm sky']
sky_mat.name = 'Window painted evening sky'
nodes, links = sky_mat.node_tree.nodes, sky_mat.node_tree.links
nodes.clear()
position = nodes.new('ShaderNodeNewGeometry')
split = nodes.new('ShaderNodeSeparateXYZ')
height = nodes.new('ShaderNodeMapRange')
height.inputs['From Min'].default_value = 1.0
height.inputs['From Max'].default_value = 2.0
wash = nodes.new('ShaderNodeValToRGB')
wash.color_ramp.elements[0].color = srgb('#fbeec3')
wash.color_ramp.elements[1].color = srgb('#a9d6ea')
wash.color_ramp.elements.new(.45).color = srgb('#d6ecdf')
emission = nodes.new('ShaderNodeEmission')
output = nodes.new('ShaderNodeOutputMaterial')
links.new(position.outputs['Position'], split.inputs['Vector'])
links.new(split.outputs['Z'], height.inputs['Value'])
links.new(height.outputs['Result'], wash.inputs['Factor'])
links.new(wash.outputs['Color'], emission.inputs['Color'])
links.new(emission.outputs['Emission'], output.inputs['Surface'])

paint = [flat_material(name, code) for name, code in [
    ('Painted leaves deep shade', '#3d6a4e'),
    ('Painted leaves mid green', '#66934c'),
    ('Painted leaves sunlit green', '#a2bb58'),
    ('Painted leaves golden edge', '#d8d074'),
    ('Painted leaves highlight', '#f4ecb4'),
    ('Painted cloud', '#fffaf0'),
    ('Painted cloud underside', '#f3e6cf'),
]]
dabs = []


def dab(x, z, radius, slot, stretch=1.0, turn=0.0):
    """Queue one flat brush mark; later marks sit in front of earlier ones."""
    dabs.append((x, z, radius, slot, stretch, turn))


rng = random.Random(4)
for cx, cz, size in [(-.95, 1.6, .15), (-.5, 1.72, .12), (.15, 1.78, .1)]:
    for _ in range(7):
        dab(cx + rng.uniform(-size, size) * 1.5, cz + rng.uniform(-.2, .15) * size, size * rng.uniform(.4, .7), 6, 1.5)
    for _ in range(7):
        dab(cx + rng.uniform(-size, size) * 1.3, cz + size * rng.uniform(.1, .45), size * rng.uniform(.4, .7), 5, 1.3)


def canopy_top(x):
    return 1.2 + .42 * (max(0, x + 1.3) / 1.9) ** .8 + .06 * math.sin(x * 7.3) + .04 * math.sin(x * 15.1 + 1)


clumps = []
for row in range(11):
    for column in range(13):
        x = -1.24 + column * .155 + rng.uniform(-.05, .05) + (.07 if row % 2 else 0)
        z = .72 + row * .12 + rng.uniform(-.04, .04)
        if z < canopy_top(x):
            clumps.append((x, z, rng.uniform(.085, .13)))
# Loose sprays reach across the sky so the canopy has an uneven edge.
clumps += [(-.55, 1.62, .08), (-.36, 1.7, .09), (.02, 1.78, .08), (.4, 1.86, .09), (-1.2, 1.36, .07)]
clumps.sort(key=lambda clump: -clump[1])
for x, z, radius in clumps:
    # Shade first, then lighter marks stepping towards the sun at upper left.
    for slot, count, shift, size in [(0, 7, 0, .55), (1, 7, .14, .44), (2, 6, .32, .34),
                                     (3, 4, .5, .23), (4, 2, .64, .13)]:
        for _ in range(count):
            spread = radius * (1 - shift * .6)
            mark = radius * size * rng.uniform(.75, 1.15)
            # Keep every mark behind the wall when seen from the camera.
            dab(max(-1.38 + mark * 1.5, x - radius * shift * .8 + rng.uniform(-spread, spread)),
                z + radius * shift * .7 + rng.uniform(-spread, spread) * .8,
                mark, slot, rng.uniform(1.0, 1.5), rng.uniform(0, math.pi))

# The marks share a thin slab between the glass and the sky.
paint_verts, paint_faces, paint_slots = [], [], []
for order, (x, z, radius, slot, stretch, turn) in enumerate(dabs):
    y = SKY_Y - .004 - .034 * order / len(dabs)
    base = len(paint_verts)
    for i in range(12):
        a = math.tau * i / 12
        px, pz = math.cos(a) * radius * stretch, math.sin(a) * radius
        paint_verts.append((x + px * math.cos(turn) - pz * math.sin(turn), y,
                            z + px * math.sin(turn) + pz * math.cos(turn)))
    paint_faces.append(list(range(base, base + 12)))
    paint_slots.append(slot)

painted = mesh_object('Painted foliage and clouds beyond the window', paint_verts, paint_faces,
                      paint, paint_slots, light_collection)
painted.visible_shadow = False
painted.visible_diffuse = False

# --- Calmer room surfaces -------------------------------------------------------
def repaint(material, colours, bump):
    tree = bpy.data.materials[material].node_tree
    for element, code in zip(tree.nodes['Color Ramp'].color_ramp.elements, colours):
        element.color = srgb(code)
    tree.nodes['Bump'].inputs['Strength'].default_value = bump


repaint('Organic sage limewashed plaster', ['#a5b6ad', '#aabaaf', '#afbeb2', '#b5c3b5'], .04)
repaint('Organic warm limestone floor', ['#d0c0a2', '#d4c4a6', '#d9c9aa', '#decdae'], .04)
repaint('Organic woven blue charcoal rug', ['#5c6779', '#626d80', '#687387', '#6e798d'], .1)
# The foundation is a warm taupe so the blue skylight on its open sides settles
# to slate rather than cobalt.
for material, code in [('Room warm ivory trim', '#efe6cf'), ('Room foundation edge', '#8a7b69'),
                       ('Charcoal roller blind', '#67788a')]:
    shader = bpy.data.materials[material].node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = srgb(code)

# The cut edges of the walls read as pale card, as in a paper model, rather
# than falling into the shade of the walls that were removed.
card = bpy.data.materials.new('Cut wall edge warm card')
card_shader = card.node_tree.nodes['Principled BSDF']
card_shader.inputs['Base Color'].default_value = srgb('#f1e7d0')
card_shader.inputs['Roughness'].default_value = .8
card_shader.inputs['Emission Color'].default_value = srgb('#f1e7d0')
card_shader.inputs['Emission Strength'].default_value = float(os.environ.get('STUDIO_CARD', '.4'))
room = bpy.data.collections['06 Cutaway room']
mesh_object('Cut wall edges', [
    (-1.6, 1.59, 2.2415), (2.61, 1.59, 2.2415), (2.61, 1.71, 2.2415), (-1.6, 1.71, 2.2415),
    (2.49, -1.7, 2.2415), (2.61, -1.7, 2.2415), (2.61, 1.59, 2.2415), (2.49, 1.59, 2.2415),
    (-1.6015, 1.71, 0), (-1.6015, 1.59, 0), (-1.6015, 1.59, 2.2415), (-1.6015, 1.71, 2.2415),
    (2.49, -1.7015, 0), (2.61, -1.7015, 0), (2.61, -1.7015, 2.2415), (2.49, -1.7015, 2.2415),
], [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11], [12, 13, 14, 15]], [card], [0] * 4, room)

# --- Soft fill, warm from the window and cool from the open side ----------------
world_bg = scene.world.node_tree.nodes['Background']
world_bg.inputs['Color'].default_value = srgb('#9db7d6')
world_bg.inputs['Strength'].default_value = float(os.environ.get('STUDIO_WORLD', '.6'))
for name, code, energy in [('Soft front fill', '#c4d4f2', 72), ('Large warm key', '#fff0dc', 38),
                           ('Cool window light', '#ffc98a', 115)]:
    lamp = bpy.data.objects[name].data
    lamp.color = srgb(code)[:3]
    lamp.energy = energy * float(os.environ.get('STUDIO_FILL', '1'))
bpy.data.objects['Cool window light'].name = 'Warm window glow'

# --- Transparent film: only the room and its contact shadow ---------------------
# Nothing but the room is rendered; the website draws the backdrop and the
# soft shadow beneath it.
scene.render.film_transparent = True
bpy.data.objects['Studio ground'].hide_render = True

# --- Colour and a light painterly pass ------------------------------------------
scene.view_settings.view_transform = os.environ.get('STUDIO_VIEW', 'Khronos PBR Neutral')
scene.view_settings.look = 'None'
scene.view_settings.exposure = float(os.environ.get('STUDIO_EXPOSURE', '.32'))
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'

tree = bpy.data.node_groups.new('Storybook paint', 'CompositorNodeTree')
tree.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor')
layers = tree.nodes.new('CompositorNodeRLayers')
brush = tree.nodes.new('CompositorNodeKuwahara')
brush.inputs['Type'].default_value = 'Anisotropic'
brush.inputs['Size'].default_value = float(os.environ.get('STUDIO_BRUSH', '4')) * (PREVIEW or 100) / 100
brush.inputs['Uniformity'].default_value = 4
brush.inputs['Sharpness'].default_value = .6
brush.inputs['Eccentricity'].default_value = 1.2
glow = tree.nodes.new('CompositorNodeGlare')
glow.inputs['Type'].default_value = 'Bloom'
glow.inputs['Threshold'].default_value = .8
glow.inputs['Strength'].default_value = float(os.environ.get('STUDIO_GLOW', '.4'))
glow.inputs['Size'].default_value = .5
richer = tree.nodes.new('CompositorNodeHueSat')
richer.inputs['Saturation'].default_value = float(os.environ.get('STUDIO_SATURATION', '1.14'))
# The glow must not haze the transparent backdrop: keep the painted room's own edge.
edge = tree.nodes.new('CompositorNodeSeparateColor')
cutout = tree.nodes.new('CompositorNodeSetAlpha')
cutout.inputs['Type'].default_value = 'Replace Alpha'
result = tree.nodes.new('NodeGroupOutput')
tree.links.new(layers.outputs['Image'], brush.inputs['Image'])
tree.links.new(brush.outputs['Image'], glow.inputs['Image'])
tree.links.new(glow.outputs['Image'], richer.inputs['Image'])
tree.links.new(brush.outputs['Image'], edge.inputs['Image'])
tree.links.new(richer.outputs['Image'], cutout.inputs['Image'])
tree.links.new(edge.outputs['Alpha'], cutout.inputs['Alpha'])
tree.links.new(cutout.outputs['Image'], result.inputs['Image'])
scene.compositing_node_group = tree
scene.render.use_compositing = os.environ.get('STUDIO_PAINT', '1') == '1'

# --- Render ---------------------------------------------------------------------
cycles = bpy.context.preferences.addons['cycles'].preferences
for backend in ('OPTIX', 'CUDA'):
    try:
        cycles.compute_device_type = backend
        cycles.get_devices()
        if any(device.type == backend for device in cycles.devices):
            for device in cycles.devices:
                device.use = device.type == backend
            scene.cycles.device = 'GPU'
            break
    except TypeError:
        continue
scene.cycles.samples = 48 if PREVIEW else 384
scene.cycles.use_denoising = True
scene['golden_hour'] = True

if PREVIEW:
    scene.render.resolution_percentage = PREVIEW
    crop = os.environ.get('STUDIO_PREVIEW_CROP')
    if crop:
        x0, y0, x1, y1 = (float(v) for v in crop.split(','))
        scene.render.use_border = scene.render.use_crop_to_border = True
        scene.render.border_min_x, scene.render.border_max_x = x0, x1
        scene.render.border_min_y, scene.render.border_max_y = 1 - y1, 1 - y0
    scene.render.filepath = os.environ['STUDIO_PREVIEW_OUT']
    bpy.ops.render.render(write_still=True)
    print('Rendered preview', flush=True)
else:
    scene.render.resolution_percentage = 100
    scene.render.filepath = str(STYLED.with_suffix('.png'))
    bpy.ops.wm.save_as_mainfile(filepath=str(STYLED.with_suffix('.blend')))
    bpy.ops.render.render(write_still=True)
    print('Saved golden-hour room', flush=True)
