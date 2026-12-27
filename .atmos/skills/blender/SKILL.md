---
name: blender
description: Create, modify, inspect, render, animate, and export Blender scenes using Blender 5-compatible bpy scripts. Use for bpy scripting, .blend files, renders, animations, and glTF/FBX/OBJ export.
---

# Blender

Use this skill when the user asks to create or edit a 3D scene, render an image
or animation, export a model, inspect a `.blend` file, or automate Blender.

## File locations

- Scripts and supporting files you write go in `.atmos/blender-artifacts/`,
  relative to the repository root.
- Scenes, renders, and exports go only to the destination the user names for
  the request. It may be inside or outside `.atmos/blender-artifacts/`.
  Never assume a default output path. If none was given, ask.

Shared files:

- `.atmos/blender-artifacts/create_scene.py`: reusable entry point
- `.atmos/blender-artifacts/README.md`: how to run and extend it

Read the README before running or extending the entry point. Give each new scene
its own script in the same directory, and change `create_scene.py` only for
behavior that should apply to every scene. If either shared file is missing, say
so and continue with a task-specific script.

## Workflow

1. Run `blender --version` to confirm the installed release. Use the
   repository's Blender installation; do not install packages or switch Python
   environments unless the task requires it.
2. Work locally and headless. Keep scene logic in Python.
3. Decide whether the task is **read-only** (inspection) or **writes files**.
4. For writing tasks, resolve the scene, output format, resolution, and
   destination.
5. Build scenes with clear object names, valid transforms, an active camera,
   and appropriate lighting.
6. Run, then verify the result (see Verification).

## Inspecting a .blend file

Inspection needs no `--output`. The script must not save, render, or export.

```sh
blender --background --factory-startup --disable-autoexec <file.blend> \
  --python-exit-code 1 --python <inspect_script.py>
```

Keep `--disable-autoexec` before the file path so scripts embedded in the file
do not run.

## Scripts that write files

- Parse arguments after Blender's `--` separator.
- Require `--output` and stop before building anything if it is omitted or empty.
  It is a file path for a single file and a directory for multiple files.
  For `create_scene.py`, follow the interface in the README.
- Before writing, check every target path, including each animation frame.
  Stop if any exists, unless the user authorized replacement and `--overwrite`
  was passed. This applies to `.blend` files, renders, and exports.
- Resolve paths to absolute paths. Do not rely on `bpy.path.abspath("//")` in an
  unsaved file.

## Implementing scenes

- Use `bpy.ops.wm.read_factory_settings(use_empty=True)` only when building a
  standalone scene from scratch. When editing an existing file, remove only
  objects the script itself generated.
- Separate scene construction, camera, lighting, materials, render
  configuration, and export into named functions.
- Prefer data-based object creation and explicit material nodes over operators
  that depend on UI state.
- Default to metres (1 Blender unit = 1 m) unless the user says otherwise.
- Apply transforms before modifiers or constraints where geometry requires it.
- Keep external assets explicit. Never fabricate paths, and check that each
  import produced the expected objects and materials.

## Rendering and export

- Set the active camera, resolution, frame range, FPS, engine, and output format
  explicitly before rendering.
- The EEVEE engine identifier in Blender 5 is `BLENDER_EEVEE`. Only Blender
  4.2 to 4.5 uses `BLENDER_EEVEE_NEXT`:

  ```python
  v = bpy.app.version
  eevee = "BLENDER_EEVEE_NEXT" if (4, 2, 0) <= v < (5, 0, 0) else "BLENDER_EEVEE"
  scene.render.engine = eevee
  ```

- If EEVEE fails for lack of a usable GPU, report it and ask before switching to
  Cycles, since the look and render time will change.
- For animation in Blender 5, do not use the removed `action.fcurves`; use the
  slotted Actions API. Render the full frame range with a frame-number pattern.
- Save `.blend` files with `bpy.ops.wm.save_as_mainfile(filepath=...)`, only
  when the request includes a saved scene.
- For glTF, FBX, or OBJ, confirm the exporter exists in the installed build and
  use that build's API.

## Verification

Always pass `--python-exit-code 1` **before** `--python`. Without it, Blender can
exit successfully after a script raises an exception.

A file left by an earlier run must not count as success, so check that each
output is non-empty and newer than a marker created just before the run:

```sh
out="<user-destination>"
marker="$(mktemp)"

blender --background --factory-startup \
  --python-exit-code 1 \
  --python .atmos/blender-artifacts/create_scene.py -- \
  --output "$out" --render \
&& test -s "$out/render.png" \
&& test "$out/render.png" -nt "$marker" \
&& file "$out/render.png" \
&& echo "VERIFIED"

rm -f "$marker"
```

Here `--render` asks the script to render after building the scene. Adjust the
checked filenames to the actual outputs.

Do not claim success unless Blender exits successfully and every requested file
passes its checks. On failure, report the exact Blender error and which
artifacts are missing or partial.

On success, report output paths and format. For renders, also report dimensions,
frame count, engine, and whether a `.blend` was saved.