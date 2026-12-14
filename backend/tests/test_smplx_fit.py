"""SMPL-X fit helpers (skipped without the licensed model file, which is not in Git)."""

import pytest

from app.validation.smplx_fit import JOINTS, MODEL_FILE, _top_of_shoulder

pytestmark = pytest.mark.skipif(not MODEL_FILE.is_file(), reason="SMPL-X model not downloaded")


def test_top_of_shoulder_with_a_batched_model():
    """Regression: a model built for many frames rejected a one-frame forward pass (size 225 vs 1)."""
    import smplx
    import torch

    model = smplx.SMPLX(str(MODEL_FILE), use_pca=False, batch_size=7, num_betas=10, num_expression_coeffs=10)
    picks = _top_of_shoulder(model)
    with torch.no_grad():
        out = model(betas=torch.zeros(7, 10), return_verts=True)
    for side in ("left", "right"):
        vertex, joint = out.vertices[0, picks[side]], out.joints[0, JOINTS[f"{side}_shoulder"]]
        assert 0.02 < float(vertex[1] - joint[1]) < 0.15  # above the joint centre, on the skin
