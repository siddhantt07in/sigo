"""A tiny Cycles scene for a headless Blender render."""
import math
import bpy

scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 3
scene.cycles.use_denoising = False
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = 320, 180
scene.frame_start, scene.frame_end, scene.render.fps = 1, 24, 24
scene.world.node_tree.nodes['Background'].inputs[0].default_value = (0.035, 0.07, 0.15, 1)
bpy.data.objects.remove(bpy.data.objects['Cube'], do_unlink=True)
scene.camera.data.lens = 65
for i in range(3):
    bpy.ops.mesh.primitive_torus_add(major_radius=1.4 - 0.36*i, minor_radius=0.095)
    ring = bpy.context.object
    mat = bpy.data.materials.new(f'Enamel {i}')
    mat.diffuse_color = [(0.04, 0.85, 0.69, 1), (1, 0.6, 0.2, 1), (0.6, 0.8, 1, 1)][i]
    ring.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    for frame in (1, 25):
        ring.rotation_euler = (0.3 + i, (frame-1) * math.pi / 12 * (-1)**i, 0.2*i)
        ring.keyframe_insert(data_path='rotation_euler', frame=frame)
