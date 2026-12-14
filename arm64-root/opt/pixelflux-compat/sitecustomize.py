"""Adapt the RK3588 PixelFlux 2.0 single-output ABI for dsh Selkies 2.2."""

import importlib.util
import os
import struct
import sys
import time
import types


if "selkies" in os.path.basename(sys.argv[0]) or os.getenv("PIXELFLUX_COMPAT_TEST"):
    path = os.getenv("PIXELFLUX_COMPAT_PATH", "/lsiopy/lib/python3.14/site-packages/pixelflux.cpython-314-aarch64-linux-gnu.so")
    spec = importlib.util.spec_from_file_location("pixelflux", path)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)

    class WireFrame(bytes):
        def __new__(cls, payload, frame_id):
            result = super().__new__(cls, payload)
            result.frame_id = frame_id
            return result

    def is_h264_keyframe(payload):
        for marker in (b"\x00\x00\x00\x01", b"\x00\x00\x01"):
            start = 0
            while (start := payload.find(marker, start)) >= 0:
                if start + len(marker) < len(payload) and payload[start + len(marker)] & 0x1F == 5:
                    return True
                start += len(marker)
        return False

    class ScreenCapture:
        width = 1024
        height = 768
        shared_native = None
        pointer_position = None

        def __init__(self):
            if ScreenCapture.shared_native is None:
                ScreenCapture.shared_native = native.ScreenCapture()
            self.native = ScreenCapture.shared_native
            self.started = False
            self.frame_count = 0

        def __getattr__(self, name):
            return getattr(self.native, name)

        def list_outputs(self):
            return [(0, 0, 0, self.width, self.height, 1.0),
                    (1, 0, 0, self.width, self.height, 1.0)]

        def resize_output(self, output_id, width, height, scale=1.0):
            if output_id not in (0, 1):
                return False
            ScreenCapture.width = int(width)
            ScreenCapture.height = int(height)
            return True

        def get_realized_geometry(self, output_id):
            if self.started:
                deadline = time.monotonic() + 10
                while not self.native.is_capturing and time.monotonic() < deadline:
                    time.sleep(0.05)
            return self.width, self.height, 1.0

        def output_capacity(self):
            return 1

        def capture_state(self, output_id):
            return ("running" if self.native.is_capturing else "stopped", None)

        def active_codec(self):
            return "h264"

        def set_app_wayland_display(self, display):
            return None

        def inject_mouse_move(self, x, y):
            previous = ScreenCapture.pointer_position
            ScreenCapture.pointer_position = (x, y)
            if previous is None:
                return self.native.inject_mouse_move(x, y)
            return self.native.inject_relative_mouse_move(x - previous[0], y - previous[1])

        def inject_relative_mouse_move(self, dx, dy):
            previous = ScreenCapture.pointer_position
            if previous is not None:
                ScreenCapture.pointer_position = (previous[0] + dx, previous[1] + dy)
            return self.native.inject_relative_mouse_move(dx, dy)

        def set_cursor_size(self, size):
            return None

        def start_capture(self, callback, settings):
            settings.output_mode = 0 if getattr(settings, "codec", "h264") == "jpeg" else 1
            settings.use_wayland = True
            settings.auto_adjust_screen_capture_size = True
            settings.omit_stripe_headers = False
            settings.capture_width = self.width
            settings.capture_height = self.height
            self.started = True
            self.frame_count = 0
            def inspect_frame(frame):
                self.frame_count += 1
                payload = bytes(frame)
                if not (payload.startswith(b"\x00\x00\x00\x01") or
                        payload.startswith(b"\x00\x00\x01")):
                    callback(frame)
                    return
                keyframe = is_h264_keyframe(payload)
                frame_id = frame.frame_id & 0xFFFF
                header = struct.pack(
                    ">BBHHHHH", 4, 0x11 if keyframe else 0x10,
                    frame_id, frame.stripe_y_start, self.width,
                    frame.stripe_height or self.height, frame_id,
                )
                callback(WireFrame(header + payload, frame_id))
            return self.native.start_capture(inspect_frame, settings)

        def update_tunables(self, settings):
            settings.output_mode = 0 if getattr(settings, "codec", "h264") == "jpeg" else 1
            return self.native.update_tunables(settings)

        def acknowledge_reference(self, frame_id, held=False):
            return None

        def invalidate_reference(self, frame_id, withheld=False):
            self.native.request_idr_frame()

        def update_link_rate(self, rate):
            return None

        def get_keyboard_state(self):
            return [], 0

        def app_screen_control_offered(self, display):
            return False

        def list_app_screens(self, display):
            return []

        def hold_spare_app_screens(self, display, count, width, height):
            return False

    compat = types.ModuleType("pixelflux")
    compat.__dict__.update(native.__dict__)
    compat.ScreenCapture = ScreenCapture
    compat.SOFTWARE_ENCODERS = {"h264": "x264"}
    sys.modules["pixelflux"] = compat
