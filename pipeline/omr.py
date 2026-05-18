import os
import threading
import uuid
from argparse import Namespace
from pathlib import Path

# oemer uses a module-level global layer store; a lock prevents two pipeline
# jobs from corrupting each other's state if they ever run concurrently.
_omr_lock = threading.Lock()


def _ensure_checkpoints() -> None:
    """Download oemer ONNX checkpoints from GitHub if they aren't present."""
    from oemer import MODULE_PATH
    from oemer.ete import CHECKPOINTS_URL, download_file

    chk = os.path.join(MODULE_PATH, "checkpoints", "unet_big", "model.onnx")
    if os.path.exists(chk):
        return

    for title, url in CHECKPOINTS_URL.items():
        save_dir = "unet_big" if title.startswith("1st") else "seg_net"
        save_dir = os.path.join(MODULE_PATH, "checkpoints", save_dir)
        save_path = os.path.join(save_dir, title.split("_")[1])
        download_file(title, url, save_path)


def run_omr(png_path: str) -> str:
    out_dir = Path("/tmp/sheetshift/omr_out") / str(uuid.uuid4())
    out_dir.mkdir(parents=True, exist_ok=True)

    args = Namespace(
        img_path=png_path,
        output_path=str(out_dir),
        use_tf=False,
        save_cache=False,
        without_deskew=False,
    )

    try:
        _ensure_checkpoints()

        with _omr_lock:
            from oemer.ete import clear_data, extract
            clear_data()
            mxl_path = extract(args)

        return mxl_path

    except Exception as exc:
        raise RuntimeError(
            f"OMR failed on {png_path}: {exc}. "
            "Try a higher-resolution or cleaner scan."
        ) from exc
