import sys
import os
import random
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from config import SimulatorConfig
from look_angles import LookAngleCalculator
from ship_simulator import (
    classify_seastate,
    estimate_attitude,
)


class ShipSimulatorTests(unittest.TestCase):

    def test_sea_state_0(self):
        result = classify_seastate(0.05)
        self.assertEqual(result["sea_state"], 0)

    def test_sea_state_4(self):
        result = classify_seastate(1.8)
        self.assertEqual(result["sea_state"], 4)

    def test_sea_state_6(self):
        result = classify_seastate(5.0)
        self.assertEqual(result["sea_state"], 6)

    def test_zero_wave_motion(self):
        attitude = estimate_attitude(
            wave_height_m=0.0,
            ship_speed_knots=20.0,
            heading_deg=0.0,
            wave_direction_deg=0.0
        )
        self.assertAlmostEqual(attitude["roll_deg"], 0.0)
        self.assertAlmostEqual(attitude["pitch_deg"], 0.0)
        self.assertAlmostEqual(attitude["yaw_deg"], 0.0)

    def test_wave_creates_motion(self):
        attitude = estimate_attitude(
            wave_height_m=3.0,
            ship_speed_knots=20.0,
            heading_deg=90.0,
            wave_direction_deg=0.0
        )
        self.assertGreater(abs(attitude["roll_deg"]), 0)
        self.assertGreater(abs(attitude["pitch_deg"]), 0)
        self.assertGreaterEqual(abs(attitude["yaw_deg"]), 0)

    def test_wave_impact_motion_triggers_lost_lock(self):
        random.seed(0)
        config = SimulatorConfig(
            sea_state=5,
            significant_wave_height_m=1.5,
            heading_deg=0.0,
            wave_direction_deg=0.0,
        )
        acu = LookAngleCalculator(config)
        acu.state = "TRACKING"
        seen_states = set()

        for i in range(20):
            roll_deg = 2.5 if i % 2 == 0 else -2.5
            pitch_deg = 1.8 if i % 3 == 0 else -1.8
            acu.generate_acu_command(
                ship_latitude_deg=15.0,
                ship_longitude_deg=75.0,
                roll_deg=roll_deg,
                pitch_deg=pitch_deg,
                yaw_deg=0.0,
                dt=0.1,
                sim_time=i * 0.1,
                wave_height=0.8,
            )
            seen_states.add(acu.state)

        self.assertTrue(seen_states & {"LOST_LOCK", "DISCONNECTED"})

    def test_reacquisition_holds_lost_lock_longer(self):
        config = SimulatorConfig(
            sea_state=7,
            significant_wave_height_m=2.0,
            heading_deg=0.0,
            wave_direction_deg=0.0,
        )
        acu = LookAngleCalculator(config)
        acu.state = "LOST_LOCK"
        acu.state_time = 0.0

        for _ in range(9):
            acu.generate_acu_command(
                ship_latitude_deg=15.0,
                ship_longitude_deg=75.0,
                roll_deg=0.0,
                pitch_deg=0.0,
                yaw_deg=0.0,
                dt=0.1,
                sim_time=0.0,
                wave_height=0.4,
            )

        self.assertEqual(acu.state, "LOST_LOCK")

    def test_searching_state_waits_for_cooldown_before_acquiring(self):
        config = SimulatorConfig(
            sea_state=4,
            significant_wave_height_m=0.5,
            heading_deg=0.0,
            wave_direction_deg=0.0,
        )
        acu = LookAngleCalculator(config)
        acu.state = "SEARCHING"
        acu.state_time = 0.4
        acu.transition_cooldown = 1.0

        acu.generate_acu_command(
            ship_latitude_deg=15.0,
            ship_longitude_deg=75.0,
            roll_deg=0.0,
            pitch_deg=0.0,
            yaw_deg=0.0,
            dt=0.1,
            sim_time=0.0,
            wave_height=0.2,
        )

        self.assertEqual(acu.state, "SEARCHING")


if __name__ == "__main__":
    unittest.main()
