import importlib.util
import random
from pathlib import Path

from django.test import SimpleTestCase

SIM_PATH = Path(__file__).resolve().parents[2] / "simulator" / "reader_simulator.py"
spec = importlib.util.spec_from_file_location("reader_simulator", SIM_PATH)
sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sim)


class ReaderSimulatorTests(SimpleTestCase):
    def run_rounds(self, rounds=60, disabled=None, seed=1):
        rng, locations, sent = random.Random(seed), sim.initial_locations(), []
        for _ in range(rounds):
            sim.scan_round(
                rng, locations, disabled, lambda rid, kind, **p: sent.append((rid, kind, p))
            )
        return locations, sent

    def test_three_readers_and_known_tags(self):
        self.assertEqual(sim.READERS, ["RDR-STORES", "RDR-ASSEMBLY", "RDR-DISPATCH"])
        locations = sim.initial_locations()
        self.assertEqual(len(locations), sim.TAGS)
        self.assertEqual({locations[f"TAG-{i:04d}"] for i in (1, 2, 3)}, {0, 1, 2})

    def test_events_are_scans_with_tag_and_rssi_for_every_reader(self):
        _, sent = self.run_rounds()
        self.assertEqual({rid for rid, _, _ in sent}, set(sim.READERS))
        for rid, kind, payload in sent:
            self.assertEqual(kind, "scans")
            self.assertRegex(payload["tag_id"], r"^TAG-\d{4}$")
            self.assertTrue(-75 <= payload["rssi"] <= -35)

    def test_assets_move_between_zones(self):
        start = sim.initial_locations()
        end, _ = self.run_rounds(rounds=200)
        self.assertTrue(any(start[t] != end[t] for t in start))

    def test_repeated_scans_are_generated(self):
        _, sent = self.run_rounds()
        pairs = [(rid, p["tag_id"]) for rid, _, p in sent]
        self.assertLess(len(set(pairs)), len(pairs))  # same reader+tag more than once

    def test_a_disabled_reader_publishes_nothing(self):
        _, sent = self.run_rounds(disabled="RDR-DISPATCH")
        self.assertNotIn("RDR-DISPATCH", {rid for rid, _, _ in sent})
        self.assertIn("RDR-STORES", {rid for rid, _, _ in sent})

    def test_disable_after_delay(self):
        self.assertIsNone(sim.disabled_reader(None, None, 100))
        self.assertEqual(sim.disabled_reader("RDR-STORES", None, 0), "RDR-STORES")
        self.assertIsNone(sim.disabled_reader("RDR-STORES", 35, 10))
        self.assertEqual(sim.disabled_reader("RDR-STORES", 35, 35), "RDR-STORES")

    def test_same_seed_gives_the_same_scans(self):
        self.assertEqual(self.run_rounds(seed=7)[1], self.run_rounds(seed=7)[1])
