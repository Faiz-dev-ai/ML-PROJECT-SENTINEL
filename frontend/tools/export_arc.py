"""Run from frontend with Blender -b --factory-startup --disable-autoexec -P tools/export_arc.py."""
from pathlib import Path
import json
import bpy
from mathutils import Matrix

root = Path(__file__).resolve().parents[1]
source = root.parents[1] / "SENTINEL-MERIDIAN-LOOKDEV/phase2b"
bpy.ops.wm.open_mainfile(filepath=str(source / "blend/meridian_arc_p2b.blend"), use_scripts=False)
graph = bpy.context.evaluated_depsgraph_get()
pivot = Matrix.Translation((0, 0, 1.18))
rotors = ("Shaft_", "Coupling_", "Motor_Output", "Motor_Fan", "Motor_RearSpinner",
          "Encoder_Rim", "Encoder_Slotted", "BearingRear_InnerRace", "Toolholder_", "Cutter_")
groups = {}
for obj in list(bpy.context.scene.objects):
    if obj.type not in {"MESH", "CURVE"} or obj.hide_render:
        continue
    name = obj.name
    part = name.split("_")[0] if name.startswith(("Motor", "Coupling", "Shaft", "Encoder", "Bearing", "Spindle", "Toolholder", "Cutter", "Workpiece", "Fixture")) else ("Hall" if name.startswith("Arch_") else "Frame")
    key = part + ("_rotor" if name.startswith(rotors) else "_fixed")
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph))
    mesh.transform(pivot.inverted() @ obj.matrix_world)
    copy = bpy.data.objects.new("batch", mesh)
    copy.matrix_world = pivot
    groups.setdefault(key, []).append((copy, name))

inventory = {}
for key, entries in groups.items():
    bpy.ops.object.select_all(action="DESELECT")
    for copy, name in entries:
        bpy.context.scene.collection.objects.link(copy)
        copy.select_set(True)
    main = entries[0][0]
    bpy.context.view_layer.objects.active = main
    if len(entries)>1:
        bpy.ops.object.join()
    main.name = key
    inventory[key] = dict(parts=[n for _, n in entries], triangles=len(main.data.loop_triangles),
                          materials=[m.name for m in main.data.materials if m])
bpy.ops.object.select_all(action="DESELECT")
for key in groups:
    bpy.data.objects[key].select_set(True)
out = root / "public/arc.glb"
bpy.ops.export_scene.gltf(filepath=str(out), use_selection=True, export_materials="EXPORT", export_image_format="NONE",
                          export_texcoords=False, export_tangents=False, export_animations=False,
                          export_attributes=False, export_cameras=False, export_lights=False)
(root / "tools/arc.json").write_text(json.dumps(inventory, indent=2)+"\n")
print(out.stat().st_size)
