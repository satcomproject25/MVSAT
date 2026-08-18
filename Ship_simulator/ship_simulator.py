from __future__ import annotations

from typing import Dict, Union

from config import SimulatorConfig
from sea_state import SeaStateEstimator
from waves import WaveModel
from ship import ShipMotionModel
from imu import IMUSensorModel


def classify_seastate(value: Union[int, float]) -> Dict:
    config = SimulatorConfig()
    sea = SeaStateEstimator(config)
    if isinstance(value, float):
        if value <= 0.1: ss = 0
        elif value <= 0.4: ss = 1
        elif value <= 0.6: ss = 2
        elif value <= 1.2: ss = 3
        elif value <= 2.2: ss = 4
        elif value <= 3.8: ss = 5
        elif value <= 6.0: ss = 6
        elif value <= 9.0: ss = 7
        elif value <= 13.0: ss = 8
        else: ss = 9
    else:
        ss = int(value)
    return sea.get_parameters(ss)


def estimate_attitude(
    wave_height_m: float,
    wave_period_s: float = 7.0,
    time_s: float = 1.0,
    ship_speed_knots: float = 20.0,
    heading_deg: float = 45.0,
    wave_direction_deg: float = 0.0,
    **kwargs
) -> Dict:
    config = SimulatorConfig(
        ship_speed_knots=ship_speed_knots,
        heading_deg=heading_deg,
        wave_direction_deg=wave_direction_deg
    )
    ship = ShipMotionModel(config)
    return ship.estimate_attitude(wave_height_m, wave_period_s, time_s)


def simulate_step(
    sea_state: int = 4,
    ship_speed_knots: float = 20.0,
    heading_deg: float = 45.0,
    wave_direction_deg: float = 0.0,
    time_s: float = 1.0,
) -> Dict:
    config = SimulatorConfig(
        sea_state=sea_state,
        ship_speed_knots=ship_speed_knots,
        heading_deg=heading_deg,
        wave_direction_deg=wave_direction_deg,
    )

    sea = SeaStateEstimator(config)
    wave = WaveModel(config, sea)
    ship = ShipMotionModel(config)
    imu = IMUSensorModel(config)

    sea_parameters = sea.get_parameters(sea_state)
    wave_height = wave.estimate_wave_height(time_s)

    attitude = ship.estimate_attitude(
        wave_height,
        sea_parameters["Tp"],
        time_s,
        wave_model=wave,
    )

    rates = ship.estimate_attitude_rates(time_s, wave_model=wave)
    imu_data = imu.reading_from_attitude(attitude, rates)

    return {
        "sea_state": sea_parameters,
        "wave_height_m": round(wave_height, 3),
        "ship_attitude": attitude,
        "imu": imu_data,
    }
