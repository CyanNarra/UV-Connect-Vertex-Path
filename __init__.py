# SPDX-License-Identifier: GPL-3.0-or-later
"""UV Connect Vertex Path.

Press J in the UV Editor (Edit Mode) to run Blender's Connect Vertex Path
(mesh.vert_connect_path) on the vertices selected in the UV Editor.
The new edges cut through the faces in 3D, and their UVs are interpolated
inside each face, so the cut shows up in the UV Editor exactly where you
connected the UV vertices.
"""

bl_info = {
    "name": "UV Connect Vertex Path",
    "author": "CyanNarra",
    "version": (1, 0, 2),
    "blender": (4, 2, 0),
    "location": "UV Editor > Edit Mode > J  (also UV menu)",
    "description": "Connect Vertex Path (J) from the UV Editor",
    "category": "UV",
}

import bpy
import bmesh

LAYER = "_uvcvp_sel"


# Blender 5.0+ stores UV selection on BMLoop.uv_select_vert / uv_select_edge.
NEW_UV_SELECT = hasattr(bmesh.types.BMLoop, "uv_select_vert")


def _uv_selected_loops(bm, uv_layer, face_ok):
    """Loops whose UV vertex is selected in the UV Editor (non-sync mode)."""
    out = []
    for f in bm.faces:
        if f.hide or not face_ok(f):
            continue
        for l in f.loops:
            sel = l.uv_select_vert if NEW_UV_SELECT else l[uv_layer].select
            if sel:
                out.append(l)
    return out


def _chain_order(verts, uv_of):
    """Order verts as a path: start at an end, then step to the nearest unvisited."""
    if len(verts) <= 2:
        return list(verts)
    pts = {v: uv_of[v] for v in verts}

    def d2(a, b):
        pa, pb = pts[a], pts[b]
        return (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2

    # The farthest vertex from an arbitrary one is a good end point of a line of verts.
    start = max(verts, key=lambda v: d2(v, verts[0]))
    order, rest = [start], set(verts) - {start}
    while rest:
        nxt = min(rest, key=lambda v: d2(v, order[-1]))
        order.append(nxt)
        rest.remove(nxt)
    return order


def _set_uv_vert(l, uv_layer, state):
    if NEW_UV_SELECT:
        l.uv_select_vert_set(state)
    else:
        l[uv_layer].select = state


def _set_uv_edge(l, uv_layer, state):
    if NEW_UV_SELECT:
        l.uv_select_edge_set(state)
    else:
        l[uv_layer].select_edge = state
        l[uv_layer].select = state
        l.link_loop_next[uv_layer].select = state


class UV_OT_connect_vert_path(bpy.types.Operator):
    """Connect the vertices selected in the UV Editor with edges that split the faces between them (like J in the 3D Viewport)"""

    bl_idname = "uv.connect_vert_path"
    bl_label = "Connect Vertex Path"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    def execute(self, context):
        ts = context.scene.tool_settings
        if ts.use_uv_select_sync:
            # UV and mesh selection are the same thing: run the 3D operator as is.
            return self._run_connect()

        objs = [o for o in context.objects_in_mode_unique_data if o.type == "MESH"]
        prepared = []
        for ob in objs:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv_layer = bm.loops.layers.uv.active
            if uv_layer is None:
                continue

            # Remember the original mesh selection in int layers: they survive the
            # face splits (new faces copy them from the face they were cut from).
            for seq in (bm.verts, bm.edges, bm.faces):
                lay = seq.layers.int.get(LAYER) or seq.layers.int.new(LAYER)
                for e in seq:
                    e[lay] = 1 if e.select else 0

            loops = _uv_selected_loops(bm, uv_layer, lambda f: f.select)
            verts, uv_of = [], {}
            for l in loops:
                if l.vert not in uv_of:
                    uv_of[l.vert] = tuple(l[uv_layer].uv)
                    verts.append(l.vert)

            # Keep the 3D click order when those verts are in the selection history.
            hist = [e for e in bm.select_history if isinstance(e, bmesh.types.BMVert) and e in uv_of]
            if len(hist) == len(verts):
                order = hist
            else:
                order = _chain_order(verts, uv_of)

            for f in bm.faces:
                f.select = False
            for e in bm.edges:
                e.select = False
            for v in bm.verts:
                v.select = False
            bm.select_history.clear()
            for v in order:
                v.select = True
                bm.select_history.add(v)
            bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
            prepared.append((ob, len(order)))

        if not any(n >= 2 for _, n in prepared):
            self._restore(objs, set())
            self.report({"WARNING"}, "Select at least two UV vertices")
            return {"CANCELLED"}

        result = self._run_connect()
        self._restore(objs, set(ob for ob, n in prepared if n >= 2) if result == {"FINISHED"} else set())
        return result

    def _run_connect(self):
        try:
            return bpy.ops.mesh.vert_connect_path()
        except RuntimeError as ex:
            self.report({"WARNING"}, str(ex).replace("Error: ", "").strip())
            return {"CANCELLED"}

    def _restore(self, objs, connected):
        """Put the mesh selection back and select the new path in the UV Editor."""
        for ob in objs:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv_layer = bm.loops.layers.uv.active
            lays = [seq.layers.int.get(LAYER) for seq in (bm.verts, bm.edges, bm.faces)]
            if uv_layer is None or None in lays:
                continue
            vl, el, fl = lays

            path_verts = [v for v in bm.verts if v.select] if ob in connected else []
            path_edges = [e for e in bm.edges if e.select] if ob in connected else []

            for v in bm.verts:
                v.select = bool(v[vl])
            for e in bm.edges:
                e.select = bool(e[el])
            for f in bm.faces:
                f.select = bool(f[fl])
            bm.select_history.clear()

            if ob in connected:
                # UV selection = the connected path, like the 3D operator leaves it.
                for f in bm.faces:
                    for l in f.loops:
                        _set_uv_vert(l, uv_layer, False)
                        _set_uv_edge(l, uv_layer, False)
                pe = set(path_edges)
                pv = set(path_verts)
                for f in bm.faces:
                    if not f.select or f.hide:
                        continue
                    for l in f.loops:
                        if l.edge in pe:
                            _set_uv_edge(l, uv_layer, True)
                # Lone end verts that touch no new edge (e.g. two verts already joined by an edge).
                for f in bm.faces:
                    if not f.select or f.hide:
                        continue
                    for l in f.loops:
                        if l.vert in pv and not any(e in pe for e in l.vert.link_edges):
                            _set_uv_vert(l, uv_layer, True)
                if NEW_UV_SELECT:
                    bm.uv_select_flush_mode()

            bm.verts.layers.int.remove(vl)
            bm.edges.layers.int.remove(el)
            bm.faces.layers.int.remove(fl)
            bmesh.update_edit_mesh(me, loop_triangles=True, destructive=True)


def menu_func(self, context):
    self.layout.separator()
    self.layout.operator(UV_OT_connect_vert_path.bl_idname, text="Connect Vertex Path")


addon_keymaps = []


def register():
    bpy.utils.register_class(UV_OT_connect_vert_path)
    bpy.types.IMAGE_MT_uvs.append(menu_func)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="UV Editor", space_type="EMPTY")
        kmi = km.keymap_items.new(UV_OT_connect_vert_path.bl_idname, "J", "PRESS")
        addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    bpy.types.IMAGE_MT_uvs.remove(menu_func)
    bpy.utils.unregister_class(UV_OT_connect_vert_path)
