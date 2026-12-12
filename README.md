# UV Connect Vertex Path

Brings the Edit Mode's Connect Vertex Path shortcut (J) to the UV Editor.

Blender's UV Editor has no Connect Vertex Path of its own. This add-on runs the 3D Viewport's tool (`mesh.vert_connect_path`) on the vertices you select in the UV Editor. New edges cut through the faces between them, and their UVs are interpolated inside each face, so the cut lands where you see it in the UV Editor.

## Usage

1. In Edit Mode, open the UV Editor.
2. Select two or more UV vertices.
3. Press **J** (also under **UV > Connect Vertex Path**).

- **UV Sync Selection off:** vertices are joined in the order you clicked them in the 3D Viewport if you did, otherwise as a chain ordered by their position in UV space. Your face selection is kept, and the new path is selected in the UV Editor.
- **UV Sync Selection on:** runs the regular Connect Vertex Path.

## Install

Blender 4.2 or newer (tested on 5.3).

1. Download the zip from Releases (or zip `__init__.py` and `blender_manifest.toml`).
2. **Edit > Preferences > Get Extensions**, open the **⌄** menu at the top right, then **Install from Disk…** and pick the zip.

The hotkey can be changed under **Preferences > Keymap > UV Editor > Connect Vertex Path**.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
