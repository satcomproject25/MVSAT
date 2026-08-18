from config import SimulatorConfig


class AntennaController:
    def __init__(self, config: SimulatorConfig):
        self.config = config

    def compute_command(
        self,
        look_angle: dict,
        ship_attitude: dict,
        antenna_position: dict,
        dt: float,
    ) -> dict:

        # Desired satellite pointing
        desired_az = look_angle["azimuth_deg"]
        desired_el = look_angle["elevation_deg"]

        # Ship motion from AHRS
        roll = ship_attitude["roll_deg"]
        pitch = ship_attitude["pitch_deg"]
        yaw = ship_attitude["yaw_deg"]

        # Current antenna encoder positions
        current_az = antenna_position["azimuth_deg"]
        current_el = antenna_position["elevation_deg"]

        # --------------------------------------------------
        # Motion Compensation
        # --------------------------------------------------

        corrected_az = desired_az - yaw

        corrected_el = desired_el - pitch

        # --------------------------------------------------
        # Position Error
        # --------------------------------------------------

        az_error = corrected_az - current_az

        el_error = corrected_el - current_el

        # --------------------------------------------------
        # Simple Proportional Controller
        # --------------------------------------------------

        az_motor = self.config.antenna_azimuth_gain * az_error

        el_motor = self.config.antenna_elevation_gain * el_error

        # --------------------------------------------------
        # Update Antenna Position
        # --------------------------------------------------

        new_az = current_az + az_motor * dt

        new_el = current_el + el_motor * dt

        return {

            "azimuth_deg": round(new_az, 2),

            "elevation_deg": round(new_el, 2),

            "az_error": round(az_error, 2),

            "el_error": round(el_error, 2),

            "motor_az": round(az_motor, 2),

            "motor_el": round(el_motor, 2),

        }
