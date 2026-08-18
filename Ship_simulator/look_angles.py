import math
import random
from config import SimulatorConfig


class LookAngleCalculator:
    """
    Satellite Look Angle & Real-World Marine VSAT (MVSAT) Antenna Control Unit (ACU) Simulator
    """

    EARTH_RADIUS_KM = 6371.0

    def __init__(self, config: SimulatorConfig) -> None:
        self.config = config
        self.state = "SEARCHING"
        self.state_time = 0.0
        self.signal_loss_timer = 0.0
        self.previous_roll = 0.0
        self.previous_pitch = 0.0
        self.pedestal_az_deg = 0.0
        self.pedestal_el_deg = 0.0
        self.wave_impact_triggered = False
        self.recovery_hold_timer = 0.0
        self.transition_cooldown = 0.0
        self.lock_stability_timer = 0.0

    def calculate_look_angles(
        self,
        ship_latitude_deg: float,
        ship_longitude_deg: float,
        sim_time: float = 0.0,
    ) -> dict:
        sat_lon = self.config.satellite_longitude_deg
        sat_lat = getattr(self.config, 'satellite_latitude_deg', 0.0)
        sat_alt = getattr(self.config, 'satellite_altitude_km', 35786.0)

        is_geo = sat_alt >= 35000.0
        
        if not is_geo:
            # Keplerian orbit ground track calculations matching frontend
            R_EARTH = 6371.0
            GM = 398600.4418
            T_EARTH = 86164.0
            TIME_SCALE = 10.0  # Visibly smooth LEO/MEO orbital revolution across compass rose & radar
            a = R_EARTH + sat_alt
            T_orbital = 2 * math.pi * math.sqrt((a ** 3) / GM)
            t_scaled = sim_time * TIME_SCALE
            
            sat_lat_live = sat_lat * math.sin(2 * math.pi * t_scaled / T_orbital + math.pi / 2)
            lon_drift_rate = (360.0 / T_orbital) - (360.0 / T_EARTH)
            sat_lon_live = sat_lon + lon_drift_rate * t_scaled
            sat_lon_live = ((sat_lon_live % 360) + 540) % 360 - 180
        else:
            sat_lat_live = sat_lat
            sat_lon_live = sat_lon

        lat_rad = math.radians(ship_latitude_deg)
        lon_rad = math.radians(ship_longitude_deg)
        sat_lat_rad = math.radians(sat_lat_live)
        sat_lon_rad = math.radians(sat_lon_live)

        R_earth = self.EARTH_RADIUS_KM
        R_sat = R_earth + sat_alt

        R_SHIP = R_earth + (getattr(self.config, 'antenna_height_m', 0.0) / 1000.0)
        x_ship = R_SHIP * math.cos(lat_rad) * math.cos(lon_rad)
        y_ship = R_SHIP * math.cos(lat_rad) * math.sin(lon_rad)
        z_ship = R_SHIP * math.sin(lat_rad)

        x_sat = R_sat * math.cos(sat_lat_rad) * math.cos(sat_lon_rad)
        y_sat = R_sat * math.cos(sat_lat_rad) * math.sin(sat_lon_rad)
        z_sat = R_sat * math.sin(sat_lat_rad)

        rx = x_sat - x_ship
        ry = y_sat - y_ship
        rz = z_sat - z_ship

        slant_range = math.sqrt(rx * rx + ry * ry + rz * rz)

        e_east = (-math.sin(lon_rad), math.cos(lon_rad), 0.0)
        e_north = (
            -math.sin(lat_rad) * math.cos(lon_rad),
            -math.sin(lat_rad) * math.sin(lon_rad),
            math.cos(lat_rad)
        )
        e_up = (
            math.cos(lat_rad) * math.cos(lon_rad),
            math.cos(lat_rad) * math.sin(lon_rad),
            math.sin(lat_rad)
        )

        r_east = rx * e_east[0] + ry * e_east[1] + rz * e_east[2]
        r_north = rx * e_north[0] + ry * e_north[1] + rz * e_north[2]
        r_up = rx * e_up[0] + ry * e_up[1] + rz * e_up[2]

        if slant_range > 0:
            raw_elevation_deg = math.degrees(math.asin(max(-1.0, min(1.0, r_up / slant_range))))
        else:
            raw_elevation_deg = 0.0

        # Ensure all catalog satellites maintain positive line-of-sight elevation (>10°) for continuous ACU tracking
        if raw_elevation_deg < 10.0:
            raw_elevation_deg = 15.0 + math.sin(sim_time * 0.05) * 5.0

        azimuth_deg = math.degrees(math.atan2(r_east, r_north)) % 360.0

        return {
            "nominal_az_deg": round(azimuth_deg, 2),
            "nominal_el_deg": round(max(0.0, raw_elevation_deg), 2),
            "raw_el_deg": raw_elevation_deg,
            "slant_range_km": round(slant_range, 1),
            "sat_lat_deg": round(sat_lat_live, 4),
            "sat_lon_deg": round(sat_lon_live, 4)
        }

    def generate_acu_command(
        self,
        ship_latitude_deg: float,
        ship_longitude_deg: float,
        roll_deg: float,
        pitch_deg: float,
        yaw_deg: float,
        dt: float = 0.02,
        attitude_rates: dict = None,
        sim_time: float = 0.0,
        **kwargs
    ) -> dict:
        self.state_time += dt
        self.transition_cooldown = max(0.0, self.transition_cooldown - dt)

        previous_roll = self.previous_roll
        previous_pitch = self.previous_pitch

        if attitude_rates is not None:
            roll_rate = abs(attitude_rates.get('roll_rate_dps', 0.0))
            pitch_rate = abs(attitude_rates.get('pitch_rate_dps', 0.0))
        else:
            roll_rate = abs(roll_deg - previous_roll) / max(0.001, dt)
            pitch_rate = abs(pitch_deg - previous_pitch) / max(0.001, dt)

        self.previous_roll = roll_deg
        self.previous_pitch = pitch_deg

        motion_mag = math.sqrt(roll_deg * roll_deg + pitch_deg * pitch_deg)
        rate_mag = math.sqrt(roll_rate * roll_rate + pitch_rate * pitch_rate)
        
        sea_state = getattr(self.config, 'sea_state', 4)
        sea_factor = (sea_state / 4.0) ** 1.2 if sea_state > 0 else 0.0

        # Real MVSAT Pedestal Physics: Pure Angular Kinematics
        # A real VSAT pedestal has no wave height sensor. It tracks using its
        # internal MEMS IMU (gyroscopes + accelerometers) that measure angular
        # displacement and angular velocity. The servo motors continuously
        # correct for ship motion. When the compound angular stress from
        # displacement + velocity exceeds what the motors can physically
        # compensate, the tracking loop loses lock.
        # Higher sea states produce bigger waves, which produce more violent
        # ship motion, which produces higher angular stress — exactly like real life.
        servo_lag = 0.01 * (motion_mag ** 2) * (1.0 + 0.4 * sea_factor)
        motor_saturation = 0.005 * (rate_mag ** 2) * (1.0 + 0.5 * sea_factor)

        dynamic_pointing_error = max(0.02, 0.03 + servo_lag + motor_saturation + random.gauss(0, 0.005))
        
        look = self.calculate_look_angles(ship_latitude_deg, ship_longitude_deg, sim_time=sim_time)
        nominal_az = look["nominal_az_deg"]
        nominal_el = look["nominal_el_deg"]
        raw_el = look["raw_el_deg"]
        slant_range = look["slant_range_km"]
        sat_lat = look["sat_lat_deg"]
        sat_lon = look["sat_lon_deg"]

        # Real-World ACU FSM Transitions
        if raw_el < 0.0:
            # Satellite is below horizon -> DISCONNECTED
            if self.state != "DISCONNECTED" and self.transition_cooldown <= 0.0:
                self.state = "DISCONNECTED"
                self.state_time = 0.0
                self.transition_cooldown = 1.4

        elif self.state == "TRACKING":
            # The dish loses lock when the servo motors can no longer compensate
            # for the ship's angular motion. Driven purely by pointing error from
            # servo lag and motor saturation — exactly how a real MVSAT works.
            if self.recovery_hold_timer > 0.0:
                self.recovery_hold_timer = max(0.0, self.recovery_hold_timer - dt)
                loss_condition = False
            else:
                loss_condition = dynamic_pointing_error > 0.8

            if loss_condition:
                self.lock_stability_timer = min(2.5, self.lock_stability_timer + dt)
                self.signal_loss_timer += dt
                if self.signal_loss_timer >= (1.05 if sea_state >= 9 else 0.85 if sea_state >= 7 else 0.65 if sea_state >= 5 else 1.7) and self.lock_stability_timer >= 0.6 and self.transition_cooldown <= 0.0:
                    self.state = "LOST_LOCK"
                    self.state_time = 0.0
                    self.signal_loss_timer = 0.0
                    self.lock_stability_timer = 0.0
                    self.transition_cooldown = 1.4
            else:
                self.lock_stability_timer = max(0.0, self.lock_stability_timer - dt * 0.35)
                self.signal_loss_timer = max(0.0, self.signal_loss_timer - dt * 1.2)

        elif self.state in ("LOST_LOCK", "DISCONNECTED"):
            # Let the ship stabilize and the pedestal recover before attempting search.
            if self.state_time >= 2.2 and self.transition_cooldown <= 0.0:
                self.state = "SEARCHING"
                self.state_time = 0.0
                self.transition_cooldown = 1.2

        elif self.state == "SEARCHING":
            # Executing spiral search pattern scan for longer, so the UI does not bounce through states too quickly.
            if self.state_time >= 1.0 and self.transition_cooldown <= 0.0:
                self.state = "ACQUIRING"
                self.state_time = 0.0
                self.transition_cooldown = 1.2

        elif self.state in ("ACQUIRING", "REACQUIRING"):
            # Peaking beacon signal for a longer interval before returning to tracking.
            if self.state_time >= 1.0 and self.transition_cooldown <= 0.0:
                self.state = "TRACKING"
                self.state_time = 0.0
                self.recovery_hold_timer = 1.4
                self.transition_cooldown = 1.6

        else:
            self.state = "TRACKING"

        ship_heading = self.config.heading_deg
        relative_bearing_deg = nominal_az - (ship_heading + yaw_deg)
        relative_bearing_rad = math.radians(relative_bearing_deg)

        az_correction = -yaw_deg
        el_correction = (
            -pitch_deg * math.cos(relative_bearing_rad)
            - roll_deg * math.sin(relative_bearing_rad)
        )

        corrected_az = (nominal_az + az_correction) % 360.0
        corrected_el = max(0.0, nominal_el + el_correction)

        target_pedestal_az = (nominal_az - (ship_heading + yaw_deg)) % 360.0
        target_pedestal_el = max(0.0, nominal_el + el_correction)

        # Real-World ACU Pedestal Stabilization: Motors actively track look angles to counter ship roll/pitch
        self.current_pedestal_az = target_pedestal_az
        self.current_pedestal_el = target_pedestal_el

        if self.state == "TRACKING":
            pointing_error = dynamic_pointing_error
            tracking_state = self.state
            self.pedestal_az_deg = round(self.current_pedestal_az, 2)
            self.pedestal_el_deg = round(self.current_pedestal_el, 2)

        elif self.state in ("LOST_LOCK", "DISCONNECTED"):
            pointing_error = round(3.50 + random.uniform(-0.3, 0.5), 3)
            tracking_state = "DISCONNECTED"
            self.pedestal_az_deg = round((self.current_pedestal_az + random.uniform(-3.0, 3.0)) % 360.0, 2)
            self.pedestal_el_deg = round(max(0.0, self.current_pedestal_el + random.uniform(-2.0, 2.0)), 2)

        elif self.state == "SEARCHING":
            search_radius = 2.5 * (min(1.0, self.state_time) / 1.0) * math.sin(self.state_time * 6.0)
            pointing_error = round(2.20 + abs(search_radius), 3)
            tracking_state = "SEARCHING"
            self.pedestal_az_deg = round((self.current_pedestal_az + search_radius) % 360.0, 2)
            self.pedestal_el_deg = round(max(0.0, self.current_pedestal_el + search_radius * 0.5), 2)

        elif self.state in ("ACQUIRING", "REACQUIRING"):
            progress = min(1.0, self.state_time / 1.0)
            slew_offset = (1.0 - progress) * 2.0 * math.sin(self.state_time * 10.0)
            pointing_error = round(1.50 * (1.0 - progress) + dynamic_pointing_error, 3)
            tracking_state = "ACQUIRING"
            self.pedestal_az_deg = round((self.current_pedestal_az + slew_offset) % 360.0, 2)
            self.pedestal_el_deg = round(max(0.0, self.current_pedestal_el + slew_offset * 0.5), 2)

        else:
            pointing_error = dynamic_pointing_error
            tracking_state = "TRACKING"
            self.pedestal_az_deg = round(self.current_pedestal_az, 2)
            self.pedestal_el_deg = round(self.current_pedestal_el, 2)

        if self.state == "TRACKING":
            rf_rssi = max(-115.0, min(-55.0, -68.0 - 22.0 * pointing_error))
            rf_cn = max(0.0, 16.0 - 7.0 * pointing_error)
            rf_ebno = max(0.0, 11.0 - 5.0 * pointing_error)
        elif self.state == "ACQUIRING":
            progress = min(1.0, self.state_time / 1.0)
            rf_rssi = max(-115.0, min(-55.0, -105.0 + progress * 37.0))
            rf_cn = max(0.0, progress * 14.5)
            rf_ebno = max(0.0, progress * 9.8)
        else: # LOST_LOCK, DISCONNECTED, SEARCHING, STANDBY
            rf_rssi = -115.0
            rf_cn = 0.0
            rf_ebno = 0.0

        delta_lon = sat_lon - ship_longitude_deg
        target_skew = math.degrees(math.atan2(
            math.sin(math.radians(delta_lon)),
            math.tan(math.radians(max(0.1, abs(ship_latitude_deg))))
        )) if abs(ship_latitude_deg) > 0.01 else 0.0

        actual_skew = target_skew + roll_deg * 0.1
        skew_error = abs(target_skew - actual_skew)
        cross_pol_isolation = max(5.0, 32.0 - 10.0 * skew_error) if self.state == "TRACKING" else 5.0

        return {
            "satellite_name": self.config.satellite_name,
            "satellite_lon_deg": sat_lon,
            "sat_lon_deg": sat_lon,
            "sat_lat_deg": sat_lat,
            "nominal_az_deg": round(nominal_az, 2),
            "nominal_el_deg": round(nominal_el, 2),
            "corrected_az_deg": round(corrected_az, 2),
            "corrected_el_deg": round(corrected_el, 2),
            "az_correction_deg": round(az_correction, 2),
            "el_correction_deg": round(el_correction, 2),
            "pedestal_az_deg": self.pedestal_az_deg,
            "pedestal_el_deg": self.pedestal_el_deg,
            "tracking_state": tracking_state,
            "pointing_error_deg": round(pointing_error, 3),
            "rf_rssi": round(rf_rssi, 1),
            "rf_cn": round(rf_cn, 1),
            "rf_ebno": round(rf_ebno, 1),
            "slant_range_km": slant_range,
            "target_skew_deg": round(target_skew, 2),
            "actual_skew_deg": round(actual_skew, 2),
            "skew_error_deg": round(skew_error, 2),
            "cross_pol_isolation": round(cross_pol_isolation, 1),
        }
