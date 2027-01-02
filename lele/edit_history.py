"""Exchange compact edit snapshots between undo and redo histories."""

from copy import deepcopy


HISTORY_LIMIT = 50


def record_edit(window, item):
    window.undo_stack.append(item)
    del window.undo_stack[:-HISTORY_LIMIT]
    window.redo_stack = []


def history_document(item):
    return item[1] if isinstance(item[0], str) else item[0]


def frame_snapshot(document_index, frame_index, frame, document, selection, vibration):
    volume = document.volume
    geometry = None if volume is None else (volume.origin.copy(), volume.voxel_vectors.copy())
    return (document_index, frame_index, frame.clone(), geometry, list(selection),
            volume, vibration, document.modified)


class EditHistoryActions:
    def _step_edit_history(self, *, redo=False, surfaces_only=False):
        source, destination = ((self.redo_stack, self.undo_stack) if redo else
                               (self.undo_stack, self.redo_stack))
        if surfaces_only:
            if self.doc is None:
                return
            key = ('surface_hide', self.current_doc)
            index = next((i for i in reversed(range(len(source))) if source[i][:2] == key), None)
            if index is None:
                # A saved project can contain hidden regions without any session history.
                regions = self.render_options.volume_hidden_regions
                if not redo and regions:
                    destination.append(self._exchange_edit((*key, regions[:-1])))
                    del destination[:-HISTORY_LIMIT]
                return
        else:
            if not source:
                return
            index = -1
        inverse = self._exchange_edit(source[index])
        source.pop(index)
        destination.append(inverse)
        del destination[:-HISTORY_LIMIT]

    def _exchange_edit(self, item):
        index = history_document(item)
        document = self.documents[index]
        active = document is self.doc
        view = self._document_views[id(document)]
        selection = list(self.selection if active else view.selection)
        kind = item[0]
        if kind == 'charges':
            from .charge_workflow import exchange_charges
            return exchange_charges(self, item)
        if kind == 'surface_hide':
            inverse = (kind, index, view.options.volume_hidden_regions)
            if not active:
                self.change_frame(view.frame_index, switch_doc=index)
            self._set_option('volume_hidden_regions', item[2])
            return inverse
        if kind == 'annotation':
            selected = self._selected_annotation if active else view.selected_annotation
            inverse = (kind, index, item[2], deepcopy(document.annotations), selected)
            self._undo_annotation_item(item)
            return inverse
        if kind == 'pair_rules':
            inverse = self._pair_rules_snapshot(index, item[6], item[7], selection)
            self._undo_element_pair_rules(item)
            return inverse
        if kind in ('selection', 'appearance'):
            _, _, frame_index, old_selection, vibration = item[:5]
            inverse = (kind, index, frame_index, selection, vibration)
            current_images = tuple(getattr(self, '_selected_atom_images', None) or ()) if active else ()
            inverse += (current_images,)
            images = item[5:-1] if kind == 'appearance' else item[5:]
            if kind == 'appearance':
                from .appearance_workflow import restore_appearance
                inverse += (restore_appearance(self, index, item[-1]),)
            if vibration is not None:
                self.select_vibration(*vibration, autoplay=False)
            else:
                self.change_frame(frame_index, switch_doc=index)
            self.selection = list(old_selection)
            exact = bool(images and images[0] and self.frame is not None and
                         list(dict.fromkeys(p.index for p in images[0])) == self.selection)
            if exact:
                from .boundary_selection import _set_images
                _set_images(self, images[0])
            self._sync_selection_to_table(preserve_images=exact)
            self.refresh_scene()
            return inverse

        _, frame_index, saved_frame, geometry, old_selection, volume, vibration, modified = item
        frame = (self._vibration_references[vibration[:2]] if vibration is not None
                 else document.frames[frame_index])
        inverse = frame_snapshot(index, frame_index, frame, document, selection, vibration)
        document.modified = modified
        if vibration is not None:
            self._vibration_references[vibration[:2]] = saved_frame
            self.select_vibration(*vibration, autoplay=False)
            self.selection = list(old_selection)
            self._sync_selection_to_table()
            self.refresh_scene()
        else:
            document.frames[frame_index] = saved_frame
            document.volume = volume
            if volume is not None:
                volume.origin, volume.voxel_vectors = geometry
            self._activate_document(index)
            self.selection = list(old_selection)
            self.change_frame(frame_index, switch_doc=index)
        return inverse
