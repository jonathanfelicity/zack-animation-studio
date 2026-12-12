"""House VFX recipes (moved here from the visual-effects-artist sample in Phase 5).

Recipe functions keep the sample's signature (scene, scene_id, ..., frame_start, fps) so the
skill's self-test still runs them unchanged; lib/vfx.py adapts plans/vfx.json effects to them.
"""
from .air_streaks import air_streaks  # noqa: F401
from .bursts import ballistic_burst  # noqa: F401
from .cutaway_plane import cutaway_plane  # noqa: F401
from .ghost_trail import ghost_trail  # noqa: F401
from .measure_line import measure_line  # noqa: F401
from .rim_atmosphere import rim_atmosphere  # noqa: F401
