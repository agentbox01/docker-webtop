"""Adapt the RK3588 PixelFlux 2.0 single-output ABI for dsh Selkies 2.2.

The RK3588 wheel carries capture, keymap and pointer injection but none of the
text/clipboard ABI Selkies 2.2 routes Wayland input through, and the session is
nested (pixelflux composites `wayland-1`, labwc serves the apps on `wayland-0`),
so the missing pieces are supplied here:

- ``get_wayland_display_name``: the capture socket this process listens on,
  authoritative over a stale ``$WAYLAND_DISPLAY`` / socket-index hint.
- ``ScreenCapture.type_text_wayland``: IME and non-ASCII text through
  ``wtype``, which builds its own keymap on the APP compositor's seat. Typing
  Unicode keysyms into the capture compositor's seat instead does not survive
  the nested session re-translating keycodes with its own layout, so every
  CJK/accented character would be dropped.
- ``ScreenCapture.clipboard_{write,read,types,clear}_app``: the app
  compositor's selection through ``wl-copy`` / ``wl-paste``.
- ``SELKIES_APP_WAYLAND_DISPLAY`` is dropped at import when it names the
  capture compositor, so Selkies auto-detects the nested session socket
  instead of aiming text injection at its own (see the note above).
"""

import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import time
import types


def _wayland_env(display):
    """The environment for a wtype/wl-copy/wl-paste call on `display`."""
    env = os.environ.copy()
    if display:
        env["WAYLAND_DISPLAY"] = display
    return env


def _run(argv, display, timeout, data=None, capture=True):
    """Run one Wayland client on `display` off any event loop; bytes of stdout.

    Args:
        data: Bytes to feed on stdin, or None for a closed stdin.
        capture: Whether stdout/stderr are collected. A client that forks a
            resident child (wl-copy keeps the selection alive) passes False:
            the child inherits the pipes, which would otherwise keep the call
            waiting for EOF long after the write landed.
    """
    try:
        completed = subprocess.run(
            argv,
            input=data,
            env=_wayland_env(display),
            stdin=subprocess.DEVNULL if data is None else None,
            stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
            stderr=subprocess.PIPE if capture else subprocess.DEVNULL,
            timeout=timeout,
        )
    except FileNotFoundError:
        raise RuntimeError(f"{os.path.basename(argv[0])} is not installed")
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{os.path.basename(argv[0])} timed out on {display}")
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(
            f"{os.path.basename(argv[0])} failed on {display}"
            + (f": {detail}" if detail else f" (exit {completed.returncode})"))
    return completed.stdout


def _own_wayland_socket():
    """Name of the Wayland socket this process listens on, or None.

    Matched by inode: the listening socket's fd is ours, and /proc/net/unix
    carries its filesystem path, which is the name pixelflux actually bound
    (it auto-picks the first free `wayland-<N>`, so the env hint can be stale).
    """
    inodes = set()
    try:
        for entry in os.scandir("/proc/self/fd"):
            try:
                target = os.readlink(entry.path)
            except OSError:
                continue
            if target.startswith("socket:[") and target.endswith("]"):
                inodes.add(target[len("socket:["):-1])
        if not inodes:
            return None
        with open("/proc/net/unix", encoding="utf-8", errors="replace") as table:
            for line in table:
                parts = line.split()
                if len(parts) < 8 or parts[6] not in inodes:
                    continue
                name = os.path.basename(parts[7])
                if name.startswith("wayland-"):
                    return name
    except OSError:
        return None
    return None


def get_wayland_display_name():
    """The capture compositor's real socket name ('' when it cannot be told)."""
    return _own_wayland_socket() or os.environ.get("WAYLAND_DISPLAY") or ""


def _drop_capture_app_override():
    """Forget a SELKIES_APP_WAYLAND_DISPLAY that names the capture compositor.

    Selkies uses that setting to decide whether the apps live under a compositor
    of their own; naming the capture socket makes it type text as Unicode
    keysyms on its own seat, where the nested session's layout discards them.
    Empty is the setting's built-in value: resolution then auto-detects the
    single other live `wayland-*` socket once the session is up.
    """
    value = (os.environ.get("SELKIES_APP_WAYLAND_DISPLAY") or "").strip()
    if not value:
        return
    capture = (os.environ.get("WAYLAND_DISPLAY") or "").strip()
    if capture and value != capture:
        return
    del os.environ["SELKIES_APP_WAYLAND_DISPLAY"]


if "selkies" in os.path.basename(sys.argv[0]) or os.getenv("PIXELFLUX_COMPAT_TEST"):
    path = os.getenv("PIXELFLUX_COMPAT_PATH", "/lsiopy/lib/python3.14/site-packages/pixelflux.cpython-314-aarch64-linux-gnu.so")
    spec = importlib.util.spec_from_file_location("pixelflux", path)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)

    _drop_capture_app_override()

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
            if name == "native":
                raise AttributeError(name)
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

        # -- Text injection -------------------------------------------------
        # Selkies' rung for a separate app compositor: one shot of text onto
        # that compositor's seat. wtype installs its own keymap there, so the
        # characters resolve even though the nested session owns the layout.
        def type_text_wayland(self, display, text):
            if not text:
                return
            exe = shutil.which("wtype")
            if exe is None:
                raise RuntimeError("wtype is not installed")
            _run([exe, "--", text], display, 15)

        # -- App-compositor clipboard ---------------------------------------
        # The session's selection lives on the compositor the apps use, so a
        # paste from the page lands in the dialog the user is looking at.
        def clipboard_write_app(self, display, entries):
            entries = [entry for entry in (entries or []) if entry[1]]
            if not entries:
                return False
            exe = shutil.which("wl-copy")
            if exe is None:
                raise RuntimeError("wl-copy is not installed")
            mime, payload = entries[0]
            for candidate_mime, candidate_payload in entries:
                if candidate_mime == "text/plain":
                    mime, payload = candidate_mime, candidate_payload
                    break
            _run([exe, "--type", mime], display, 15,
                 data=payload.encode("utf-8") if isinstance(payload, str) else bytes(payload),
                 capture=False)
            return True

        def clipboard_types_app(self, display):
            exe = shutil.which("wl-paste")
            if exe is None:
                return []
            try:
                output = _run([exe, "--list-types"], display, 5)
            except RuntimeError:
                return []
            return [line.strip() for line in output.decode("utf-8", "replace").splitlines()
                    if line.strip()]

        def clipboard_read_app(self, display, mime):
            exe = shutil.which("wl-paste")
            if exe is None:
                return None
            try:
                return _run([exe, "--no-newline", "--type", mime], display, 10)
            except RuntimeError:
                return None

        def clipboard_clear_app(self, display):
            exe = shutil.which("wl-copy")
            if exe is None:
                return None
            return _run([exe, "--clear"], display, 5, capture=False)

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
    compat.get_wayland_display_name = get_wayland_display_name
    compat.SOFTWARE_ENCODERS = {"h264": "x264"}
    sys.modules["pixelflux"] = compat
