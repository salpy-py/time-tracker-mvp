import uuid
from datetime import datetime, timezone
from pathlib import Path

import mss
from PIL import Image

from src.storage.local_queue import CapturedImage


def capture_screens(
    output_dir: Path,
    segment_id: str,
    max_width: int = 1920,
    thumb_width: int = 320,
    webp_quality: int = 70,
) -> list[CapturedImage]:
    output_dir.mkdir(parents=True, exist_ok=True)
    captured_at = datetime.now(timezone.utc).isoformat()
    results: list[CapturedImage] = []

    with mss.mss() as sct:
        for idx, monitor in enumerate(sct.monitors[1:]):
            raw = sct.grab(monitor)
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

            if img.width > max_width:
                ratio = max_width / img.width
                img = img.resize(
                    (max_width, int(img.height * ratio)),
                    Image.Resampling.LANCZOS,
                )

            shot_id = str(uuid.uuid4())
            full_path = output_dir / f"{segment_id}_{idx}.webp"
            thumb_path = output_dir / f"{segment_id}_{idx}_thumb.webp"

            img.save(full_path, format="WEBP", quality=webp_quality, method=4)

            thumb = img.copy()
            thumb.thumbnail((thumb_width, thumb_width), Image.Resampling.LANCZOS)
            thumb.save(thumb_path, format="WEBP", quality=65, method=4)

            results.append(
                CapturedImage(
                    id=shot_id,
                    monitor_index=idx,
                    local_file_path=str(full_path),
                    local_thumb_path=str(thumb_path),
                    width=img.width,
                    height=img.height,
                    captured_at=captured_at,
                )
            )

    return results
