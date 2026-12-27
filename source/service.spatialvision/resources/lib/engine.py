"""Run a private copy of the audio engine this Kodi ships, for its metadata only.

Kodi's own use of the engine is untouched: this starts a second helper process
with a config of its own, throws its audio away and listens to the object
positions it broadcasts over OSC on the loopback interface.
"""

import glob
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time

CORELEC_ENGINE = "/usr/lib/kodi/omniphony"  # the engine of the CoreELEC build: part of the system
LIBREELEC_ENGINE = "/storage/omniphony"  # on LibreELEC the system is read-only: the helper is put in /storage


def _engine_dir():
    """Where the engine helper is: on LibreELEC (its /etc/os-release) in /storage, else where the CoreELEC build has it.
    Should it not be there, the other place, if it has the helper. By frodo19."""
    try:
        with open("/etc/os-release") as release:
            libreelec = "id=libreelec" in release.read().lower().replace('"', "").split()  # its own name: CoreELEC's says LIBREELEC_ARCH too
    except OSError:
        libreelec = False
    first, other = (LIBREELEC_ENGINE, CORELEC_ENGINE) if libreelec else (CORELEC_ENGINE, LIBREELEC_ENGINE)
    if not os.path.exists(first + "/omniphony-helper") and os.path.exists(other + "/omniphony-helper"):
        return other
    return first


ENGINE_DIR = _engine_dir()
# The cheapest render that starts: the helper insists on two output channels
# and the panner on three speakers or more, which leaves headphones fed by a
# handful of virtual speakers. The audio is discarded anyway, so none of them
# is spatialized: each goes to both ears as it is, without the convolution
# that costs a third of the helper's time. The objects' places and levels are
# the same either way.
LAYOUT = """speakers:
  - { name: "FL", coord_mode: "cartesian", x: -1.0, y: 1.0, z: 0.0, spatialize: false }
  - { name: "FR", coord_mode: "cartesian", x: 1.0, y: 1.0, z: 0.0, spatialize: false }
  - { name: "BL", coord_mode: "cartesian", x: -1.0, y: -1.0, z: 0.0, spatialize: false }
  - { name: "BR", coord_mode: "cartesian", x: 1.0, y: -1.0, z: 0.0, spatialize: false }
"""

_PIECE = struct.Struct("<4sII")  # what each piece the helper gives back begins with, 16 bytes with what is of no use here
OP_OPEN, OP_FEED, OP_FLUSH, OP_RESET, OP_CLOSE = 1, 2, 3, 4, 5

# How often a second the engine tells how loud each sound is, by the clock and not by the film: it can only after a frame it
# decoded, every 32 ms with DD+. Decoding in haste, after a start or a seek, two seconds of film would be told in three times.
METER, HASTY = 40.0, 1000.0

# Matroska codec id -> (engine codec name, decoder bridge)
CODECS = {
    "A_TRUEHD": ("truehd", "libharletty_dolby_bridge.so"),
    "A_EAC3": ("eac3", "libharletty_dolby_bridge.so"),
    "A_AC3": ("ac3", "libharletty_dolby_bridge.so"),
    "A_DTS": ("dts", "libharletty_dts_bridge.so"),
}


def osc_messages(data, wanted=None):
    """Yield (address, args) for an OSC packet, unpacking bundles.

    Addresses that `wanted` turns down are passed over undecoded.
    """
    if data.startswith(b"#bundle\0"):
        pos = 16
        while pos + 4 <= len(data):
            size = int.from_bytes(data[pos : pos + 4], "big")
            pos += 4
            yield from osc_messages(data[pos : pos + size], wanted)
            pos += size
        return
    address, pos = _osc_string(data, 0)
    if wanted and not wanted(address):
        return
    tags, pos = _osc_string(data, pos)
    args = []
    for tag in tags[1:]:
        if tag == "f":
            args.append(struct.unpack_from(">f", data, pos)[0])
            pos += 4
        elif tag == "i":
            args.append(struct.unpack_from(">i", data, pos)[0])
            pos += 4
        elif tag == "h":
            args.append(struct.unpack_from(">q", data, pos)[0])
            pos += 8
        elif tag == "d":
            args.append(struct.unpack_from(">d", data, pos)[0])
            pos += 8
        elif tag == "s":
            text, pos = _osc_string(data, pos)
            args.append(text)
        elif tag in "TFNI":
            args.append({"T": True, "F": False, "N": None, "I": None}[tag])
        else:
            break
    yield address, args


def _osc_string(data, pos):
    end = data.index(b"\0", pos)
    return data[pos:end].decode("utf-8", "replace"), (end + 4) & ~3


# kB the box must have left for an engine to be kept ready beside the one in use, which takes 25 to
# 35 MB: a streamed film's cache and other add-ons may leave little.
SPARE_MEMORY = 400 << 10


def room_to_spare():
    """Whether the box has memory enough left to keep an engine ready, unused."""
    try:
        with open("/proc/meminfo") as info:
            for line in info:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) >= SPARE_MEMORY
    except (OSError, ValueError):
        pass
    return False


def _sweep():
    """Take away the directories of engines whose process was killed before it could: each is
    named after the process that made it."""
    for path in glob.glob(os.path.join(tempfile.gettempdir(), "spatialvision-*-*")):
        owner = os.path.basename(path).split("-")[1]
        if owner.isdigit() and not os.path.exists("/proc/%s" % owner):
            shutil.rmtree(path, ignore_errors=True)


class Engine:
    """One helper process. `on_message(address, args)` runs on a reader thread."""

    def __init__(self, mkv_codec, on_message, on_status=None, rate=48000, nice=10, wanted=None):
        codec, bridge = CODECS[mkv_codec]
        self.codec = mkv_codec
        # Both may be given anew, for an engine opened before it is known what it is to decode.
        self.on_message = on_message
        self.wanted = wanted
        self.on_status = on_status or (lambda code, text: None)
        self.frames_out = 0
        self.running = True

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(0.5)
        port = self.sock.getsockname()[1]
        # A free port for the engine's own listener, so that it never meets
        # another engine on the default 9000.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            self._ear = rx_port = probe.getsockname()[1]

        # A directory per session: on exit the engine leaves its live state
        # beside its config, and the next one to open that config would take
        # this session's OSC ports from it.
        _sweep()
        self.work_dir = tempfile.mkdtemp(prefix="spatialvision-%d-" % os.getpid())
        config = os.path.join(self.work_dir, "engine.yaml")
        with open(config, "w", encoding="utf-8") as out:
            out.write(
                "render:\n"
                "  bridge_path: '%s/%s'\n"
                "  auto_gain: false\n"
                "  osc: true\n"
                "  osc_host: '127.0.0.1'\n"
                "  osc_port: %d\n"
                "  osc_rx_port: %d\n"
                "  osc_metering: true\n"
                "  meter_rate: %.1f\n"
                # Gains jump from one block to the next, rather than glide sample by sample:
                # the sound is not listened to.
                "  ramp_mode: off\n"
                "  binaural:\n"
                "    output_mode: binaural\n"
                "    mode: cascaded\n"
                "    hrir_source: saf\n"
                "    air_absorption: false\n"
                "    reflections: { enabled: false }\n"
                "    reverb: { enabled: false }\n" % (ENGINE_DIR, bridge, port, rx_port, METER)
            )

        layout = os.path.join(self.work_dir, "layout.yaml")
        with open(layout, "w", encoding="utf-8") as out:
            out.write(LAYOUT)

        self.proc = subprocess.Popen(
            ["nice", "-n", str(nice), ENGINE_DIR + "/omniphony-helper"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=1 << 16,
            # What it leaves among the temporary files, stopped at once as it is, goes away with that directory.
            env=dict(os.environ, TMPDIR=self.work_dir),
        )
        self.threads = [
            threading.Thread(target=self._read_audio, daemon=True),
            threading.Thread(target=self._read_osc, daemon=True),
        ]
        for thread in self.threads:
            thread.start()
        self._send(
            OP_OPEN,
            (
                "lib=%s/liborender.so\nbridge=%s/%s\nconfig=%s\nlayout=%s\nrate=%d\ncodec=%s\n"
                % (ENGINE_DIR, ENGINE_DIR, bridge, config, layout, rate, codec)
            ).encode(),
        )
        # At once: opening takes the helper a quarter of a second, while the film is read meanwhile.
        # Left in the pipe's buffer, it would only open with the first sound.
        self.proc.stdin.flush()

    def _send(self, op, payload=b""):
        self.proc.stdin.write(struct.pack("<4sBBHII", b"OMNC", op, 0, 0, len(payload), 0) + payload)

    def feed(self, unit):
        self._send(OP_FEED, unit)

    def flush_pipe(self):
        self.proc.stdin.flush()

    def drain(self):
        self._send(OP_FLUSH)
        self.proc.stdin.flush()

    def reset(self):
        self._send(OP_RESET)
        self.proc.stdin.flush()

    def measure(self, often):
        """Have it tell how loud each sound is that often a second from now on (METER). Once it is open: before, it hears
        nothing. An engine that does not know of it goes on as it was."""
        address, value = b"/omniphony/control/metering/rate_hz\0,f\0\0", struct.pack(">f", often)
        try:
            self.sock.sendto(address + value, ("127.0.0.1", self._ear))
        except OSError:
            pass  # closed meanwhile

    def _read_audio(self):
        """What the helper gives back: the audio itself, not wanted, and here and there what it has to say.

        With TrueHD it comes in 1200 small pieces a second. They are let gather in the pipe for a moment and
        taken together: read one by one, they cost a tenth of a core."""
        out, got, at = self.proc.stdout.fileno(), b"", 0
        while True:
            try:
                more = os.read(out, 1 << 16)
            except OSError:
                break
            if not more:
                break
            got, at = got[at:] + more, max(0, at - len(got))  # what is left, but what of it is to be passed over
            while at + 16 <= len(got):
                kind, first, second = _PIECE.unpack_from(got, at)
                if kind == b"OMNI":
                    self.frames_out += first
                    at += 16 + 8 * first
                elif kind == b"OMNS":
                    if at + 16 + second > len(got):
                        break
                    self.on_status(first, got[at + 16 : at + 16 + second].decode("utf-8", "replace"))
                    at += 16 + second
                else:
                    self.running = False
                    return
            if len(more) < 1 << 14:  # else it decodes in haste, and must not wait for room in the pipe
                time.sleep(0.01)
        self.running = False

    def _read_osc(self):
        while self.running:
            try:
                data = self.sock.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                break
            for address, args in osc_messages(data, self.wanted):
                self.on_message(address, args)

    def alive(self):
        return self.running and self.proc.poll() is None

    def release(self):
        """Drop what was still to be fed; for the feeding thread, at its end.

        Left to the garbage collector, the unsent bytes meet the closed pipe
        there and Python prints a traceback in Kodi's log.
        """
        try:
            self.proc.stdin.close()
        except (OSError, ValueError):
            pass

    def kill(self):
        """Stop at once, from any thread; the feeding thread gets a broken pipe."""
        self.running = False
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait()
        self.sock.close()
        shutil.rmtree(self.work_dir, ignore_errors=True)

    def close(self):
        try:
            self._send(OP_CLOSE)
            self.proc.stdin.close()
        except (BrokenPipeError, OSError, ValueError):
            pass
        try:
            self.proc.wait(3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.running = False
        self.sock.close()
        shutil.rmtree(self.work_dir, ignore_errors=True)
