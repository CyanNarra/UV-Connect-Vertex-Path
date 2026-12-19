# UV Connect Vertex Path

Brings the Edit Mode's Connect Vertex Path shortcut (J) and Delete menu (X) to the UV Editor.

Blender's UV Editor has no Connect Vertex Path of its own. This add-on connects the vertices you select in the UV Editor with new edges that follow the straight line between them **in UV space**, however the surface bends in 3D. Under the hood, the UV island is flattened onto its UVs for a moment, Blender's own Connect Vertex Path (`mesh.vert_connect_path`) cuts it, and every vertex is put back in 3D. New vertices sit exactly on the original 3D edges, and their UVs are interpolated inside each face.

## Usage

1. In Edit Mode, open the UV Editor.
2. Select two or more UV vertices.
3. Press **J** (also under **UV > Connect Vertex Path**).

- **UV Sync Selection off:** vertices are joined in the order you clicked them in the 3D Viewport if you did, otherwise as a chain ordered by their position in UV space. Your face selection is kept, and the new path is selected in the UV Editor.
- **UV Sync Selection on:** the selected mesh vertices are joined the same way, along their UV line.
- The vertices must be on the same UV island (a path can't cross a UV seam).

## Delete menu (X)

Press **X** or **Delete** in the UV Editor (also under **UV > Delete**) for the same Delete menu as in the 3D Viewport: Vertices, Edges, Faces, Only Edges & Faces, Only Faces, Dissolve Vertices / Edges / Faces, Limited Dissolve, Collapse Edges & Faces and Edge Loops.

- **UV Sync Selection off:** the tool acts on what is selected in the UV Editor, not on every face the UV Editor shows. Your face selection is kept for what is left.
- **UV Sync Selection on:** the tool acts on the mesh selection, exactly like in the 3D Viewport.
- This deletes real mesh geometry. A vertex on a UV seam is one mesh vertex, so deleting it from one island removes it from the other island too.
- The dissolve options (Face Split, Max Angle, and so on) are in the Adjust Last Operation panel.

## Install

Blender 4.2 or newer (tested on 5.3).

1. Download the zip from Releases (or zip `__init__.py` and `blender_manifest.toml`).
2. **Edit > Preferences > Get Extensions**, open the **⌄** menu at the top right, then **Install from Disk…** and pick the zip.

The hotkeys can be changed under **Preferences > Keymap > UV Editor** (Connect Vertex Path, and Call Menu for Delete).

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
