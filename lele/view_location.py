"""A document-relative display location shared by file switching, projects and export."""
from dataclasses import dataclass
from collections.abc import Sequence
from numbers import Integral
from .frame_navigation import FrameSequence


@dataclass(frozen=True)
class ViewLocation:
    frame: int = 0
    sequence: Sequence[int] | FrameSequence = ()
    label: str = ''
    vibration: tuple[int, int] | None = None
    energy_step: int | None = None

    @classmethod
    def capture(cls, document, index, frame, sequence, vibration, energy):
        indices, label = sequence[1:] if sequence is not None and sequence[0] is document else ((), '')
        mode = tuple(vibration[1:]) if vibration is not None and vibration[0] == index else None
        step = energy[1] if energy is not None and energy[0] == index else None
        return cls(frame, indices, label, mode, step)

    def record(self):
        return dict(frame=self.frame, sequence=tuple(self.sequence), label=self.label,
                    vibration=self.vibration, energy_step=self.energy_step)

    @classmethod
    def from_record(cls, record, document):
        def valid(value, count):
            return isinstance(value, Integral) and not isinstance(value, bool) and 0 <= value < count

        if not isinstance(record, dict):
            raise ValueError('Invalid saved view location.')
        frame = record.get('frame', 0)
        indices = record.get('sequence', ())
        label = record.get('label', '')
        mode = record.get('vibration')
        step = record.get('energy_step')
        if (not valid(frame, max(1, len(document.frames))) or not isinstance(label, str)
                or not isinstance(indices, (list, tuple))
                or not all(valid(i, len(document.frames)) for i in indices)):
            raise ValueError('Invalid saved frame or trajectory sequence.')
        if mode is not None:
            if (not isinstance(mode, (list, tuple)) or len(mode) != 2 or not valid(mode[0], len(document.vibrations))
                    or not valid(mode[1], len(document.vibrations[mode[0]].modes))):
                raise ValueError('Invalid saved vibration mode.')
            mode = tuple(mode)
        if step is not None and (mode is not None or not valid(step, len(getattr(document.calculation_results, 'steps', ())))):
            raise ValueError('Invalid saved energy step.')
        return cls(frame, tuple(indices), label, mode, step)
