"""Frame ordering and stage selection, independent of widgets and rendering."""


class FrameSequence:
    """Ordered document indices with constant-time lookup in either direction."""

    def __init__(self, indices):
        self.values = indices if isinstance(indices, range) else tuple(indices)
        self.positions = None if isinstance(indices, range) else {
            frame: position for position, frame in enumerate(self.values)
        }
        self.key = id(self)

    def __len__(self):
        return len(self.values)

    def __iter__(self):
        return iter(self.values)

    def __getitem__(self, index):
        return self.values[index]

    def __contains__(self, frame):
        return frame in (self.values if self.positions is None else self.positions)

    def __eq__(self, other):
        if not hasattr(other, '__len__') or not hasattr(other, '__iter__'):
            return NotImplemented
        return len(self) == len(other) and all(a == b for a, b in zip(self, other))

    def index(self, frame):
        if self.positions is None:
            return self.values.index(frame)
        try:
            return self.positions[frame]
        except KeyError:
            raise ValueError(frame) from None

    def frame_at(self, position):
        """Clamp a zero-based position to the available sequence."""
        return self.values[max(0, min(position, len(self) - 1))]

    def step(self, frame, offset, *, wrap=False):
        position = self.index(frame) + offset
        return self[position % len(self)] if wrap else self.frame_at(position)


class TrajectoryNavigation:
    """Index one file's trajectories once, sharing sequences with the file tree."""

    def __init__(self, frames):
        self.frames = frames
        self.all_frames = FrameSequence(range(len(frames)))
        stage_indices, series_indices, other = {}, {}, []
        for index, frame in enumerate(frames):
            info = frame.info
            if 'stage_index' in info:
                stage_indices.setdefault(info['stage_index'], []).append(index)
            if 'series_key' in info:
                series_indices.setdefault(info['series_key'], []).append(index)
            if 'stage_index' not in info and 'series_key' not in info:
                other.append(index)
        self.stages = {key: self._group(ids) for key, ids in stage_indices.items()}
        self.series = {key: self._group(ids) for key, ids in series_indices.items()}
        self.other = self._group(other)
        self._custom = {}

    def _group(self, ordered_indices):
        return (self.all_frames if len(ordered_indices) == len(self.all_frames)
                else FrameSequence(ordered_indices))

    def shared_sequence(self, indices):
        if isinstance(indices, FrameSequence):
            return indices
        if isinstance(indices, range) and indices == self.all_frames.values:
            return self.all_frames
        values = tuple(indices)
        if values:
            info = self.frames[values[0]].info
            candidates = (self.all_frames, self.stages.get(info.get('stage_index')),
                          self.series.get(info.get('series_key')), self.other)
            for candidate in candidates:
                if candidate is not None and candidate == values:
                    return candidate
        if values not in self._custom:
            self._custom[values] = FrameSequence(values)
        return self._custom[values]

    def sequence_for(self, index, *, selected=None, grouped_results=False):
        if selected is not None and index in selected:
            return selected
        info = self.frames[index].info
        if 'series_key' in info:
            return self.series[info['series_key']]
        if 'stage_index' in info:
            return self.stages[info['stage_index']]
        return self.other if grouped_results else self.all_frames
