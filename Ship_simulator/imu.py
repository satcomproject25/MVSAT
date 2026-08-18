import math
import random
from config import SimulatorConfig


class IMUSensorModel:

    def __init__(self, config: SimulatorConfig):
        self.config = config
        self.dt = config.simulation_step

        self.previous_roll = 0.0
        self.previous_pitch = 0.0
        self.previous_yaw = 0.0

        self.noise_std = 0.02
        self.roll_bias = 0.0
        self.pitch_bias = 0.0
        self.yaw_bias = 0.0

    def reading_from_attitude(self, attitude: dict, attitude_rates: dict = None) -> dict:
        true_roll = attitude["roll_deg"]
        true_pitch = attitude["pitch_deg"]
        true_yaw = attitude["yaw_deg"]

        roll = true_roll + self.roll_bias + random.gauss(0, self.noise_std)
        pitch = true_pitch + self.pitch_bias + random.gauss(0, self.noise_std)
        yaw = true_yaw + self.yaw_bias + random.gauss(0, self.noise_std)

        if attitude_rates is not None and "roll_rate_dps" in attitude_rates:
            gyro_x = attitude_rates["roll_rate_dps"]
            gyro_y = attitude_rates["pitch_rate_dps"]
            gyro_z = attitude_rates["yaw_rate_dps"]
        else:
            gyro_x = (roll - self.previous_roll) / self.dt
            gyro_y = (pitch - self.previous_pitch) / self.dt
            gyro_z = (yaw - self.previous_yaw) / self.dt

        self.previous_roll = roll
        self.previous_pitch = pitch
        self.previous_yaw = yaw

        accel_x = math.sin(math.radians(pitch))
        accel_y = -math.sin(math.radians(roll))
        accel_z = math.cos(math.radians(roll)) * math.cos(math.radians(pitch))

        heading = (self.config.heading_deg + yaw) % 360

        roll_r = math.radians(roll)
        pitch_r = math.radians(pitch)
        yaw_r = math.radians(yaw)

        cy = math.cos(yaw_r * 0.5)
        sy = math.sin(yaw_r * 0.5)
        cp = math.cos(pitch_r * 0.5)
        sp = math.sin(pitch_r * 0.5)
        cr = math.cos(roll_r * 0.5)
        sr = math.sin(roll_r * 0.5)

        qw = cr * cp * cy + sr * sp * sy
        qx = sr * cp * cy - cr * sp * sy
        qy = cr * sp * cy + sr * cp * sy
        qz = cr * cp * sy - sr * sp * cy

        return {
            "roll_deg": round(roll, 3),
            "pitch_deg": round(pitch, 3),
            "yaw_deg": round(yaw, 3),
            "heading_deg": round(heading, 3),
            "gyro_x_dps": round(gyro_x, 3),
            "gyro_y_dps": round(gyro_y, 3),
            "gyro_z_dps": round(gyro_z, 3),
            "accel_x_g": round(accel_x, 3),
            "accel_y_g": round(accel_y, 3),
            "accel_z_g": round(accel_z, 3),
            "quat_w": round(qw, 5),
            "quat_x": round(qx, 5),
            "quat_y": round(qy, 5),
            "quat_z": round(qz, 5),
            "status": "OK"
        }
