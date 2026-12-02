"""Virtual webcam output (pyvirtualcam -> OBS Virtual Camera / Unity Capture)."""
import logging

import numpy as np

log = logging.getLogger("vcam")


class Compositor:
    """Letterboxes decoded frames into a fixed-size RGB canvas."""

    def __init__(self):
        self._canvas = None
        self._layout = None
        self.mirror = False  # horizontal flip (selfie view)
        self.flip = False    # vertical flip (phone mounted upside down)

    def compose(self, frame, ow, oh):
        if self._canvas is None or self._canvas.shape[:2] != (oh, ow):
            self._canvas = np.zeros((oh, ow, 3), np.uint8)
            self._layout = None
        scale = min(ow / frame.width, oh / frame.height)
        nw = max(2, int(frame.width * scale) // 2 * 2)
        nh = max(2, int(frame.height * scale) // 2 * 2)
        img = frame.reformat(width=nw, height=nh, format="rgb24").to_ndarray()
        if self.mirror:
            img = img[:, ::-1]
        if self.flip:
            img = img[::-1, :]
        if self._layout != (nw, nh):
            self._canvas.fill(0)
            self._layout = (nw, nh)
        x0, y0 = (ow - nw) // 2, (oh - nh) // 2
        self._canvas[y0:y0 + nh, x0:x0 + nw] = img
        return self._canvas


class VirtualCam:
    def __init__(self):
        self._cam = None
        self.width, self.height, self.fps = 1280, 720, 30
        self.last_error = ""

    @property
    def active(self):
        return self._cam is not None

    def open(self, width, height, fps) -> str:
        self.close()
        try:
            import pyvirtualcam
        except Exception as exc:
            log.warning("pyvirtualcam import failed: %s", exc)
            return f"Virtual camera unavailable: {exc}"
        errors = []
        for backend in (None, "obs", "unitycapture"):  # default first, then the known Windows drivers
            try:
                kwargs = {} if backend is None else {"backend": backend}
                self._cam = pyvirtualcam.Camera(
                    width=width, height=height, fps=fps, fmt=pyvirtualcam.PixelFormat.RGB, **kwargs
                )
                self.width, self.height, self.fps = width, height, fps
                self.push_black()
                self.last_error = ""
                return f"Virtual camera ready: {self._cam.device}"
            except Exception as exc:  # driver missing, device busy, ...
                self._cam = None
                errors.append(f"{backend or 'default'}: {exc}")
        log.warning("virtual camera unavailable: %s", "; ".join(errors))
        self.last_error = errors[0] if errors else "unknown error"
        return (
            "Virtual camera unavailable. Install OBS Studio, and if OBS is open stop its own "
            f"Virtual Camera (only one app can feed it). Retrying automatically. [{self.last_error}]"
        )

    def push(self, rgb):
        if self._cam is None:
            return
        try:
            self._cam.send(rgb)
        except Exception:
            log.exception("virtual camera send failed")

    def push_black(self):
        if self._cam is not None:
            self.push(np.zeros((self.height, self.width, 3), np.uint8))

    def close(self):
        cam, self._cam = self._cam, None
        if cam is not None:
            try:
                cam.close()
            except Exception:
                pass
