"""Chasse aux défauts de décembre 2026 : chaque cas échouait sur la version publiée."""

import os
import socket
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="sirene-hunt-")

from fake_buds import FakeWatcher  # noqa: E402
from sirene.backend.handlers import Equalizer, eq_rows  # noqa: E402
from sirene.backend.protocol import Packet  # noqa: E402


class StubDev:
    def __init__(self):
        self.store, self.sent = {}, []

    def ask(self, pkt):
        self.sent.append(pkt)
        return pkt

    def get(self, _g, prop, default=None):
        return self.store.get(prop, default)

    def update(self, _g, values):
        self.store.update(values)


class EqualizerTest(unittest.TestCase):
    def setUp(self):
        self.dev, self.eq = StubDev(), Equalizer(custom=True)
        old = bytes([10] * 10)
        chunk = (bytes([100, 10]) + old + b"Moi").ljust(36, b"\0")
        self.eq.on_packet(self.dev, Packet(b"\x2b\x4a", [(2, 100), (3, b"\x01"), (8, chunk)]))
        self.assertEqual(self.dev.store["eq_preset"], "Moi")

    def last_rows(self):
        return eq_rows(self.dev.sent[-1].get(3))

    def test_save_keeps_the_new_bands(self):
        """« Enregistrer » renvoyait les bandes d'AVANT la modification : l'égaliseur revenait en arrière."""
        self.eq.set(self.dev, "sound", "eq_rows", [20] * 10)
        self.eq.set(self.dev, "sound", "eq_rows", [30] * 10)
        self.eq.set(self.dev, "sound", "eq_saved", True)
        self.assertEqual(self.last_rows(), [30] * 10)
        self.assertEqual(self.dev.store["eq_rows"], [30] * 10)

    def test_cancel_returns_to_the_old_bands(self):
        self.eq.set(self.dev, "sound", "eq_rows", [20] * 10)
        self.eq.set(self.dev, "sound", "eq_rows", [30] * 10)
        self.eq.set(self.dev, "sound", "eq_saved", False)
        self.assertEqual(self.last_rows(), [10] * 10)
        self.eq.set(self.dev, "sound", "eq_rows", [40] * 10)
        self.eq.set(self.dev, "sound", "eq_saved", False)
        self.assertEqual(self.last_rows(), [10] * 10)


@unittest.skipUnless(os.environ.get("DISPLAY"), "pas d'écran")
class ReopenTest(unittest.TestCase):
    def test_channel_closed_at_once(self):
        """Canal refermé à peine ouvert : rouvert sans fin, ou page vide si la fermeture passait avant l'ouverture."""
        from gi.repository import GLib
        from sirene.app import SireneApp
        opened, watchers = [], []

        def connect(_a, _c):
            ours, theirs = socket.socketpair()
            opened.append(time.monotonic())
            ours.close()
            return theirs
        app = SireneApp(watcher=lambda cb: watchers.append(FakeWatcher(cb)) or watchers[-1], connect=connect,
                        autopause=object(), timeout=0.3)
        app.notify = lambda *a, **k: None
        states = []
        app.connect("activate", lambda *_: None)
        GLib.timeout_add(300, lambda: (watchers[0].announce(True), False)[1])
        GLib.timeout_add(1800, lambda: (states.append((app.state, app._retry_id != 0)), app.quit(), False)[-1])
        app.run(["sirene"])
        self.assertEqual(len(opened), 2)                # rouvert une fois tout de suite, puis dans 2 s
        self.assertEqual(states, [("busy", True)])


if __name__ == "__main__":
    unittest.main()
