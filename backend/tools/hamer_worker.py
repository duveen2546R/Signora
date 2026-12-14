"""HaMeR hand reconstruction for listed video frames; runs in the separate .venv-hamer.

    .venv-hamer/bin/python backend/tools/hamer_worker.py REQUEST.json RESPONSE.json

REQUEST: {"video": path, "checkpoint": path, "items": [{"id", "frame", "box": [x0, y0, x1, y1],
"right": 0|1, "jitter": [scale, shift]}]}. RESPONSE: {"items": [{"id", "uv": 21x2 pixels in the full
frame, "xyz": 21x3 camera-frame joints, OpenPose hand order}]}. HaMeR's renderer modules (pyrender etc.) are display-only and are
replaced by stand-ins, so only the model and its data pipeline load. Kept apart from the project
environment: HaMeR pins its own torch stack and expects modules the project does not need.
"""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

HAMER_SRC = Path(__file__).resolve().parents[2] / "third_party" / "hamer" / "src"


def _stub(name: str) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__file__, module.__path__ = "<stub>", []

    def attribute(attr):
        if attr.startswith("__"):
            raise AttributeError(attr)
        return type(attr, (), {"__init__": lambda self, *args, **kwargs: None})

    module.__getattr__ = attribute
    return module


def main(request_path: str, response_path: str) -> int:
    for name in ("pyrender", "trimesh", "OpenGL"):
        sys.modules.setdefault(name, _stub(name))
    sys.path.insert(0, str(HAMER_SRC))
    import cv2
    import numpy as np
    import torch
    from hamer.datasets.vitdet_dataset import ViTDetDataset
    from hamer.models import load_hamer
    from hamer.utils.renderer import cam_crop_to_full

    request = json.loads(Path(request_path).read_text())
    model, cfg = load_hamer(request["checkpoint"])
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model = model.to(device).eval()
    capture = cv2.VideoCapture(request["video"])
    out = []
    for item in request["items"]:
        capture.set(cv2.CAP_PROP_POS_FRAMES, item["frame"])
        ok, image = capture.read()
        if not ok:
            out.append({"id": item["id"], "uv": None})
            continue
        x0, y0, x1, y1 = item["box"]
        scale, shift = item.get("jitter", [1.0, 0.0])
        cx, cy, half = (x0 + x1) / 2 + shift * (x1 - x0), (y0 + y1) / 2, scale * max(x1 - x0, y1 - y0) / 2
        box = np.array([[cx - half, cy - half, cx + half, cy + half]], dtype=np.float32)
        dataset = ViTDetDataset(cfg, image, box, np.array([item["right"]]), rescale_factor=2.0)
        # The Apple GPU (MPS) has no float64, which HaMeR's data pipeline produces.
        batch = {key: value.to(device, torch.float32 if value.dtype == torch.float64 else value.dtype)
                 if torch.is_tensor(value) else value
                 for key, value in torch.utils.data.default_collate([dataset[0]]).items()}
        with torch.no_grad():
            pred = model(batch)
        right = batch["right"].float()
        cam = pred["pred_cam"].clone()
        cam[:, 1] = (2 * right - 1) * cam[:, 1]
        size = batch["img_size"].float()
        focal = cfg.EXTRA.FOCAL_LENGTH / cfg.MODEL.IMAGE_SIZE * size.max()
        translation = cam_crop_to_full(cam, batch["box_center"].float(), batch["box_size"].float(), size, focal)[0].cpu().numpy()
        joints = pred["pred_keypoints_3d"][0].cpu().numpy().copy()
        joints[:, 0] *= 2 * item["right"] - 1
        camera = joints + translation
        height, width = image.shape[:2]
        focal = float(focal)
        uv = np.stack([focal * camera[:, 0] / camera[:, 2] + width / 2, focal * camera[:, 1] / camera[:, 2] + height / 2], axis=1)
        # xyz: the 21 joints in the camera frame (metres); the 3D comparison uses it, the 2D one uv.
        out.append({"id": item["id"], "uv": uv.tolist(), "xyz": camera.tolist()})
    capture.release()
    Path(response_path).write_text(json.dumps({"model": "HaMeR", "device": str(device), "items": out}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
