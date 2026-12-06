import numpy as np

from app.ingest.landmarks import LandmarkTake
from app.services.compose_service import _linear_transition


def test_csv_transition_eases_between_unmodified_endpoints():
    def take(value):
        return LandmarkTake(name='test', fps=60, pose=np.full((1, 33, 3), value),
                            left_hand=np.full((1, 21, 3), value),
                            right_hand=np.full((1, 21, 3), value))

    before, after = take(0.0), take(1.0)
    transition = _linear_transition(before, after, 60, duration=0.18, eased=True)
    values = transition.pose[:, 0, 0]
    assert transition.frame_count == 11
    assert np.all(np.diff(values) > 0)
    assert values[0] < 1 / 12 and values[-1] > 11 / 12
    assert before.pose[0, 0, 0] == 0 and after.pose[0, 0, 0] == 1
