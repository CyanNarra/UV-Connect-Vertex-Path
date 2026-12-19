# SPDX-License-Identifier: GPL-3.0-or-later
"""UV Connect Vertex Path.

Press J in the UV Editor (Edit Mode) to connect the selected UV vertices,
like Connect Vertex Path (J) in the 3D Viewport, but with the path traced
in UV space: the new edges follow the straight line you see in the UV Editor,
however the surface bends in 3D.

How: the UV island(s) holding the selection are flattened onto their UVs
for a moment, Blender's own mesh.vert_connect_path runs on them, and every
vertex is put back in 3D. New vertices get their 3D position interpolated
along the edge they were cut from, and their UVs are interpolated in the face.

Press X (or Delete) in the UV Editor for the Edit Mode Delete menu: delete or
dissolve the vertices, edges or faces selected in the UV Editor.
"""

bl_info = {
    "name": "UV Connect Vertex Path",
    "author": "CyanNarra",
    "version": (1, 2, 0),
    "blender": (4, 2, 0),
    "location": "UV Editor > Edit Mode > J, X / Delete  (also UV menu)",
    "description": "Connect Vertex Path (J) from the UV Editor",
    "category": "UV",
}

import bpy
import bmesh

TAG = "_uvcvp_"
UV_EPS = 1e-5

# Blender 5.0+ stores UV selection on BMLoop.uv_select_vert / uv_select_edge.
NEW_UV_SELECT = hasattr(bmesh.types.BMLoop, "uv_select_vert")


def _uv_vert_selected(l, uv_layer):
    return l.uv_select_vert if NEW_UV_SELECT else l[uv_layer].select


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


def _same_uv(a, b):
    return abs(a.x - b.x) < UV_EPS and abs(a.y - b.y) < UV_EPS


def _uv_islands(faces, uv_layer):
    """Map each face to an island id. Faces are joined across an edge only when
    the UVs match on both sides (so UV seams split islands)."""
    faces = set(faces)
    island = {}
    n = 0
    for start in faces:
        if start in island:
            continue
        island[start] = n
        stack = [start]
        while stack:
            f = stack.pop()
            for l in f.loops:
                for l2 in l.edge.link_loops:
                    g = l2.face
                    if g is f or g in island or g not in faces:
                        continue
                    # l2 runs along the same edge, possibly reversed.
                    if l2.vert is l.vert:
                        a, b = l2, l2.link_loop_next
                    else:
                        a, b = l2.link_loop_next, l2
                    if _same_uv(l[uv_layer].uv, a[uv_layer].uv) and _same_uv(
                        l.link_loop_next[uv_layer].uv, b[uv_layer].uv
                    ):
                        island[g] = n
                        stack.append(g)
        n += 1
    return island


def _chain_order(verts, uv_of):
    """Order verts as a path: start at an end, then step to the nearest unvisited."""
    if len(verts) <= 2:
        return list(verts)

    def d2(a, b):
        pa, pb = uv_of[a], uv_of[b]
        return (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2

    start = max(verts, key=lambda v: d2(v, verts[0]))
    order, rest = [start], set(verts) - {start}
    while rest:
        nxt = min(rest, key=lambda v: d2(v, order[-1]))
        order.append(nxt)
        rest.remove(nxt)
    return order


def _layer(seq, kind, name):
    group = getattr(seq.layers, kind)
    return group.get(name) or group.new(name)


class UV_OT_connect_vert_path(bpy.types.Operator):
    """Connect the selected UV vertices with new edges that follow the straight line between them in the UV Editor (like J in the 3D Viewport)"""

    bl_idname = "uv.connect_vert_path"
    bl_label = "Connect Vertex Path"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    def execute(self, context):
        sync = context.scene.tool_settings.use_uv_select_sync
        objs = [o for o in context.objects_in_mode_unique_data if o.type == "MESH"]

        prepared = []
        for ob in objs:
            n = self._prepare(ob, sync)
            if n is not None:
                prepared.append((ob, n))

        if any(n == -1 for _, n in prepared) or not any(n >= 2 for _, n in prepared):
            for ob, _ in prepared:
                self._restore(ob, sync, connected=False)
            if any(n == -1 for _, n in prepared):
                self.report({"WARNING"}, "Selected UV vertices must be on the same UV island")
            else:
                self.report({"WARNING"}, "Select at least two UV vertices")
            return {"CANCELLED"}

        try:
            result = bpy.ops.mesh.vert_connect_path()
        except RuntimeError as ex:
            self.report({"WARNING"}, str(ex).replace("Error: ", "").strip())
            result = {"CANCELLED"}

        for ob, n in prepared:
            self._restore(ob, sync, connected=(result == {"FINISHED"} and n >= 2))
        return result

    # ------------------------------------------------------------------

    def _prepare(self, ob, sync):
        """Flatten the selected UV island(s) onto their UVs and select the path verts.
        Returns how many verts will be connected, or None if the object is skipped."""
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.active
        if uv_layer is None:
            return None

        # Save state in layers. Ints and the 3D position are copied/interpolated
        # onto the faces and verts that the cut creates.
        sel_l = [_layer(s, "int", TAG + "sel") for s in (bm.verts, bm.edges, bm.faces)]
        hid_l = [_layer(s, "int", TAG + "hide") for s in (bm.verts, bm.edges, bm.faces)]
        co_l = _layer(bm.verts, "float_vector", TAG + "co")
        for seq, sl, hl in zip((bm.verts, bm.edges, bm.faces), sel_l, hid_l):
            for e in seq:
                e[sl] = int(e.select)
                e[hl] = int(e.hide)
        for v in bm.verts:
            v[co_l] = v.co
        # Adding layers can re-create the BMesh wrapper's data: fetch it again.
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.active

        # Faces shown in the UV Editor, and the UV-selected loops on them.
        shown = [f for f in bm.faces if not f.hide and (sync or f.select)]
        if sync:
            sel_loops = [l for f in shown for l in f.loops if l.vert.select]
        else:
            sel_loops = [l for f in shown for l in f.loops if _uv_vert_selected(l, uv_layer)]

        # Work only inside the island(s) that hold the selection.
        island = _uv_islands(shown, uv_layer)
        active_ids = {island[l.face] for l in sel_loops}
        if len(active_ids) > 1:
            return -1  # the path can't cross a UV seam
        active = [f for f in shown if island[f] in active_ids]

        uv_of = {}
        for l in sel_loops:
            uv_of.setdefault(l.vert, tuple(l[uv_layer].uv))
        flat = {}
        for f in active:
            for l in f.loops:
                flat.setdefault(l.vert, l[uv_layer].uv.copy())
        # Selected verts keep the UV the user clicked.
        for v, uv in uv_of.items():
            flat[v] = uv

        # Path order: 3D click order when available, otherwise a chain in UV space.
        verts = list(uv_of)
        hist = [e for e in bm.select_history if isinstance(e, bmesh.types.BMVert) and e in uv_of]
        order = hist if len(hist) == len(verts) else _chain_order(verts, uv_of)

        # Hide everything else, so the path can't leave the island.
        # Deselect before hiding: Blender ignores selection changes on hidden elements.
        for seq in (bm.faces, bm.edges, bm.verts):
            for e in seq:
                e.select = False
        for seq in (bm.verts, bm.edges, bm.faces):
            for e in seq:
                e.hide = True
        for f in active:
            f.hide = False
            for e in f.edges:
                e.hide = False
            for v in f.verts:
                v.hide = False

        for v, uv in flat.items():
            v.co = (uv[0], uv[1], 0.0)

        bm.select_history.clear()
        for v in order:
            v.select = True
            bm.select_history.add(v)
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
        return len(order)

    def _restore(self, ob, sync, connected):
        """Put back 3D positions, visibility and selection; select the new path in UVs."""
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.active
        seqs = (bm.verts, bm.edges, bm.faces)
        sel_l = [s.layers.int.get(TAG + "sel") for s in seqs]
        hid_l = [s.layers.int.get(TAG + "hide") for s in seqs]
        co_l = bm.verts.layers.float_vector.get(TAG + "co")

        path_verts = {v for v in bm.verts if v.select} if connected else set()
        path_edges = {e for e in bm.edges if e.select} if connected else set()

        for v in bm.verts:
            v.co = v[co_l]
        # New edges/verts never had state saved (their ints read 0): visible, unselected.
        for seq in seqs:
            for e in seq:
                e.hide = False
        for seq, sl in zip(seqs, sel_l):
            for e in seq:
                e.select = bool(e[sl])
        for seq, hl in zip(seqs, hid_l):
            for e in seq:
                e.hide = bool(e[hl])
        bm.select_history.clear()

        if connected:
            if sync:
                # In sync mode the UV selection is the mesh selection: select the path.
                for f in bm.faces:
                    f.select = False
                for e in bm.edges:
                    e.select = e in path_edges
                for v in bm.verts:
                    v.select = v in path_verts
                if hasattr(bm, "uv_select_sync_valid"):
                    bm.uv_select_sync_valid = False
            else:
                for f in bm.faces:
                    for l in f.loops:
                        _set_uv_vert(l, uv_layer, False)
                        _set_uv_edge(l, uv_layer, False)
                for f in bm.faces:
                    if not f.select or f.hide:
                        continue
                    for l in f.loops:
                        if l.edge in path_edges:
                            _set_uv_edge(l, uv_layer, True)
                        elif l.vert in path_verts and not any(e in path_edges for e in l.vert.link_edges):
                            _set_uv_vert(l, uv_layer, True)
                if NEW_UV_SELECT:
                    bm.uv_select_flush_mode()

        for seq in seqs:
            for name in (TAG + "sel", TAG + "hide"):
                lay = seq.layers.int.get(name)
                if lay is not None:
                    seq.layers.int.remove(lay)
        lay = bm.verts.layers.float_vector.get(TAG + "co")
        if lay is not None:
            bm.verts.layers.float_vector.remove(lay)
        bm.normal_update()
        bmesh.update_edit_mesh(me, loop_triangles=True, destructive=True)


# ----------------------------------------------------------------------
# Delete menu (X / Delete in the UV Editor)

DELETE_ACTIONS = [
    ("VERT", "Vertices", "Delete the selected vertices"),
    ("EDGE", "Edges", "Delete the selected edges"),
    ("FACE", "Faces", "Delete the selected faces"),
    ("EDGE_FACE", "Only Edges & Faces", "Delete the selected edges and faces, keep the vertices"),
    ("ONLY_FACE", "Only Faces", "Delete the selected faces, keep their edges and vertices"),
    ("DISSOLVE_VERTS", "Dissolve Vertices", "Dissolve the selected vertices"),
    ("DISSOLVE_EDGES", "Dissolve Edges", "Dissolve the selected edges"),
    ("DISSOLVE_FACES", "Dissolve Faces", "Dissolve the selected faces"),
    ("DISSOLVE_LIMITED", "Limited Dissolve", "Dissolve the selected edges and vertices, limited by the angle of the surrounding geometry"),
    ("COLLAPSE", "Collapse Edges & Faces", "Collapse the selected edges and faces, each region to one vertex"),
    ("EDGE_LOOPS", "Edge Loops", "Delete the selected edge loops"),
]


def _uv_edge_selected(l, uv_layer):
    return l.uv_select_edge if NEW_UV_SELECT else l[uv_layer].select_edge


class UV_OT_delete_geometry(bpy.types.Operator):
    """Delete or dissolve what is selected in the UV Editor, like X in the 3D Viewport"""

    bl_idname = "uv.delete_geometry"
    bl_label = "Delete"
    bl_options = {"REGISTER", "UNDO"}

    action: bpy.props.EnumProperty(name="Action", items=DELETE_ACTIONS, default="VERT")
    # Options of the dissolve tools, shown in the Adjust Last Operation panel.
    use_face_split: bpy.props.BoolProperty(
        name="Face Split", default=False,
        description="Split off face corners to maintain surrounding geometry")
    use_boundary_tear: bpy.props.BoolProperty(
        name="Tear Boundary", default=False,
        description="Split off face corners instead of merging faces")
    use_verts: bpy.props.BoolProperty(
        name="Dissolve Vertices", default=False,
        description="Dissolve remaining vertices which connect to only two edges")
    angle_limit: bpy.props.FloatProperty(
        name="Max Angle", subtype="ANGLE", default=0.0872665, min=0.0, max=3.14159265,
        description="Angle limit")
    use_dissolve_boundaries: bpy.props.BoolProperty(
        name="All Boundaries", default=False,
        description="Dissolve all vertices in between face boundaries")

    @classmethod
    def poll(cls, context):
        return context.mode == "EDIT_MESH"

    @classmethod
    def description(cls, context, props):
        for ident, _name, desc in DELETE_ACTIONS:
            if ident == props.action:
                return desc
        return cls.__doc__

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        a = self.action
        if a == "DISSOLVE_VERTS":
            layout.prop(self, "use_face_split")
            layout.prop(self, "use_boundary_tear")
        elif a == "DISSOLVE_EDGES":
            layout.prop(self, "use_verts")
            layout.prop(self, "use_face_split")
        elif a == "DISSOLVE_FACES":
            layout.prop(self, "use_verts")
        elif a == "DISSOLVE_LIMITED":
            layout.prop(self, "angle_limit")
            layout.prop(self, "use_dissolve_boundaries")

    def _run(self):
        a = self.action
        m = bpy.ops.mesh
        if a in {"VERT", "EDGE", "FACE", "EDGE_FACE", "ONLY_FACE"}:
            return m.delete(type=a)
        if a == "DISSOLVE_VERTS":
            return m.dissolve_verts(use_face_split=self.use_face_split, use_boundary_tear=self.use_boundary_tear)
        if a == "DISSOLVE_EDGES":
            return m.dissolve_edges(use_verts=self.use_verts, use_face_split=self.use_face_split)
        if a == "DISSOLVE_FACES":
            return m.dissolve_faces(use_verts=self.use_verts)
        if a == "DISSOLVE_LIMITED":
            return m.dissolve_limited(angle_limit=self.angle_limit, use_dissolve_boundaries=self.use_dissolve_boundaries)
        if a == "COLLAPSE":
            return m.edge_collapse()
        if a == "EDGE_LOOPS":
            return m.delete_edgeloop()
        return {"CANCELLED"}

    def execute(self, context):
        sync = context.scene.tool_settings.use_uv_select_sync
        if sync:
            # UV selection is the mesh selection: the mesh tools act on it directly.
            return self._call()

        # Without sync, the UV Editor has its own selection. Make the mesh selection
        # match it for the length of the tool, then give back the face selection
        # that decides what the UV Editor shows.
        objs = [o for o in context.objects_in_mode_unique_data if o.type == "MESH"]
        prepared = []
        for ob in objs:
            n = self._prepare(ob)
            if n is not None:
                prepared.append((ob, n))
        if not any(n for _, n in prepared):
            for ob, _ in prepared:
                self._restore(ob)
            self.report({"WARNING"}, "Nothing selected in the UV Editor")
            return {"CANCELLED"}
        result = self._call()
        for ob, _ in prepared:
            self._restore(ob)
        return result

    def _call(self):
        try:
            return self._run()
        except RuntimeError as ex:
            self.report({"WARNING"}, str(ex).replace("Error: ", "").strip())
            return {"CANCELLED"}

    def _prepare(self, ob):
        """Save the mesh selection and select in the mesh what is UV-selected.
        Returns how many vertices are UV-selected, or None if the object is skipped."""
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        if bm.loops.layers.uv.active is None:
            return None
        seqs = (bm.verts, bm.edges, bm.faces)
        sel_l = [_layer(s, "int", TAG + "sel") for s in seqs]
        for seq, sl in zip(seqs, sel_l):
            for e in seq:
                e[sl] = int(e.select)
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.active

        sel_v, sel_e, sel_f = set(), set(), []
        for f in bm.faces:
            if f.hide or not f.select:
                continue  # not shown in the UV Editor
            all_sel = True
            for l in f.loops:
                if _uv_vert_selected(l, uv_layer):
                    sel_v.add(l.vert)
                else:
                    all_sel = False
                if _uv_edge_selected(l, uv_layer):
                    sel_e.add(l.edge)
            if all_sel:
                sel_f.append(f)

        for seq in (bm.faces, bm.edges, bm.verts):
            for e in seq:
                e.select = False
        for v in sel_v:
            v.select = True
        for e in sel_e:
            e.select = True
        for f in sel_f:
            f.select = True
        bm.select_history.clear()
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
        return len(sel_v)

    def _restore(self, ob):
        """Give back the mesh selection on what is left, and clear the UV selection."""
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.active
        seqs = (bm.verts, bm.edges, bm.faces)
        for seq in seqs:
            sl = seq.layers.int.get(TAG + "sel")
            if sl is None:
                continue
            for e in seq:
                e.select = bool(e[sl])
            seq.layers.int.remove(sl)
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.active
        for f in bm.faces:
            if NEW_UV_SELECT and hasattr(f, "uv_select_set"):
                f.uv_select_set(False)
            for l in f.loops:
                _set_uv_vert(l, uv_layer, False)
                _set_uv_edge(l, uv_layer, False)
        bm.select_history.clear()
        bmesh.update_edit_mesh(me, loop_triangles=True, destructive=True)


class IMAGE_MT_uvcvp_delete(bpy.types.Menu):
    bl_label = "Delete"
    bl_idname = "IMAGE_MT_uvcvp_delete"

    def draw(self, context):
        layout = self.layout
        op_id = UV_OT_delete_geometry.bl_idname

        def item(action, text, **props):
            op = layout.operator(op_id, text=text)
            op.action = action
            for k, v in props.items():
                setattr(op, k, v)

        item("VERT", "Vertices")
        item("EDGE", "Edges")
        item("FACE", "Faces")
        item("EDGE_FACE", "Only Edges & Faces")
        item("ONLY_FACE", "Only Faces")
        layout.separator()
        item("DISSOLVE_VERTS", "Dissolve Vertices", use_face_split=False, use_boundary_tear=False)
        item("DISSOLVE_EDGES", "Dissolve Edges", use_verts=True, use_face_split=False)
        item("DISSOLVE_FACES", "Dissolve Faces", use_verts=False)
        layout.separator()
        item("DISSOLVE_LIMITED", "Limited Dissolve")
        layout.separator()
        item("COLLAPSE", "Collapse Edges & Faces")
        item("EDGE_LOOPS", "Edge Loops")


def menu_func(self, context):
    self.layout.separator()
    self.layout.operator(UV_OT_connect_vert_path.bl_idname, text="Connect Vertex Path")
    self.layout.menu(IMAGE_MT_uvcvp_delete.bl_idname)


addon_keymaps = []


CLASSES = (UV_OT_connect_vert_path, UV_OT_delete_geometry, IMAGE_MT_uvcvp_delete)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.IMAGE_MT_uvs.append(menu_func)
    kc = bpy.context.window_manager.keyconfigs.addon
    if kc:
        km = kc.keymaps.new(name="UV Editor", space_type="EMPTY")
        kmi = km.keymap_items.new(UV_OT_connect_vert_path.bl_idname, "J", "PRESS")
        addon_keymaps.append((km, kmi))
        for key in ("X", "DEL"):
            kmi = km.keymap_items.new("wm.call_menu", key, "PRESS")
            kmi.properties.name = IMAGE_MT_uvcvp_delete.bl_idname
            addon_keymaps.append((km, kmi))


def unregister():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    bpy.types.IMAGE_MT_uvs.remove(menu_func)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
