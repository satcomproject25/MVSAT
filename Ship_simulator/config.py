from dataclasses import dataclass


@dataclass
class SimulatorConfig:
    """
    Configuration for the Ship Motion Simulator.

    The user only provides the sea state and basic ship parameters.
    All wave characteristics and ship motion are calculated automatically.
    """

    # ==========================================================
    # USER INPUTS
    # ==========================================================

    # WMO Sea State (0 - 9)
    sea_state: int = 4

    # Ship Speed
    ship_speed_knots: float = 20.0

    # Ship Heading (degrees True)
    heading_deg: float = 45.0

    # Direction from which waves are approaching
    wave_direction_deg: float = 30.0

    # ==========================================================
    # SHIP POSITION
    # ==========================================================

    # Initial latitude (degrees North, use negative for South)
    initial_latitude_deg: float = 15.0

    # Initial longitude (degrees East)
    initial_longitude_deg: float = 75.0

    # ==========================================================
    # SIMULATION SETTINGS
    # ==========================================================

    # Time step (seconds)
    simulation_step: float = 0.02

    # Total simulation duration (seconds)
    simulation_duration: float = 10.0

    # IMU Update Rate
    imu_update_rate_hz: int = 100

    # ==========================================================
    # SHIP PARAMETERS
    # ==========================================================

    # These will be used later when we implement a
    # more realistic ship dynamics model (RAO)

    ship_length_m: float = 120.0

    ship_beam_m: float = 22.0

    ship_draft_m: float = 7.5

    ship_displacement_tonnes: float = 12000.0

    # Motion Gains (scaling factors for ship motion)
    roll_gain: float = 1.0
    pitch_gain: float = 0.8
    yaw_gain: float = 0.6

    # ==========================================================
    # SATELLITE PARAMETERS
    # ==========================================================

    # GEO Satellite Orbital Longitude (degrees East)
    satellite_longitude_deg: float = 93.5

    # GEO Satellite Latitude (degrees North, 0 for equatorial GEO)
    satellite_latitude_deg: float = 0.0

    # Satellite Altitude above Earth's surface (km)
    satellite_altitude_km: float = 35786.0

    # Satellite Name (for display)
    satellite_name: str = "GSAT-15"

    # Antenna Control Gains & Physical Parameters
    antenna_azimuth_gain: float = 0.3
    antenna_elevation_gain: float = 0.2
    antenna_height_m: float = 15.0  # Height of VSAT antenna above sea level

    # Wave parameters for base calculations
    significant_wave_height_m: float = 1.8
    target_azimuth_deg: float = 120.0
    target_elevation_deg: float = 35.0