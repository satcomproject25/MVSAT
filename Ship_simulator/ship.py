import math
from config import SimulatorConfig


class ShipMotionModel:
    """
    Ship Motion Model
    
    Simulates roll, pitch and yaw caused by ocean waves.
    Uses wave parameters and relative wave direction to calculate realistic ship motions.
    """
    
    def __init__(self, config: SimulatorConfig) -> None:
        self.config = config

    def estimate_attitude(
        self,
        wave_height_m: float,
        wave_period_s: float,
        time_s: float,
        wave_model = None,
    ) -> dict:
        """
        Estimate ship attitude (roll, pitch, yaw) based on wave conditions.
        
        Args:
            wave_height_m: Significant wave height (Hs) in meters
            wave_period_s: Wave period (Tp) in seconds
            time_s: Simulation time in seconds
            wave_model: Optional WaveModel instance for irregular phase-shifted wave profiles
            
        Returns:
            Dictionary with roll_deg, pitch_deg, yaw_deg
        """
        
        # Handle zero wave period
        if wave_period_s == 0 or wave_height_m == 0:
            return {
                "roll_deg": 0.0,
                "pitch_deg": 0.0,
                "yaw_deg": 0.0,
            }
        
        # -------------------------------------------------
        # Relative Wave Direction
        # -------------------------------------------------
        
        relative_wave_angle = abs(
            self.config.heading_deg - self.config.wave_direction_deg
        )
        
        if relative_wave_angle > 180:
            relative_wave_angle = 360 - relative_wave_angle
        
        # -------------------------------------------------
        # Angular Frequency
        # -------------------------------------------------
        
        omega = (2 * math.pi) / wave_period_s
        
        # -------------------------------------------------
        # Direction Factors
        # -------------------------------------------------
        
        # Beam factor: Maximum roll for beam seas (waves from side ~90°)
        beam_factor = abs(math.sin(math.radians(relative_wave_angle)))
        
        # Head factor: Maximum pitch for head/following seas (~0° or 180°)
        head_factor = abs(math.cos(math.radians(relative_wave_angle)))
        
        # -------------------------------------------------
        # Dynamic Wave Elevations
        # If wave_model is provided, use phase-shifted sum of components
        # to ensure realistic, irregular wave slopes that oscillate symmetrically around 0.
        # -------------------------------------------------
        if wave_model is not None:
            # Roll is driven by wave slope (90 deg phase shift / pi/2)
            roll_wave = wave_model.estimate_wave_height(time_s, phase_shift_rad=math.pi / 2)
            # Pitch is directly aligned with wave elevation for UI synchronization
            pitch_wave = wave_model.estimate_wave_height(time_s, phase_shift_rad=0.0)
            # Yaw is driven by wave slope, phase shifted by 180 degrees
            yaw_wave = wave_model.estimate_wave_height(time_s, phase_shift_rad=math.pi)
        else:
            # Fallback for simple sinusoidal profiles
            roll_wave = wave_height_m * math.sin(omega * time_s)
            pitch_wave = wave_height_m * math.sin(omega * time_s)
            # Make sure yaw oscillates symmetrically around 0
            yaw_wave = wave_height_m * math.sin(0.5 * omega * time_s)

        # -------------------------------------------------
        # Roll, Pitch, and Yaw Calculations
        # -------------------------------------------------
        roll = roll_wave * 4.0 * beam_factor
        pitch = pitch_wave * 2.5 * head_factor + abs(roll) * 0.05
        yaw = yaw_wave * 0.6 * beam_factor
        
        # -------------------------------------------------
        # Apply Ship-Specific Gains
        # -------------------------------------------------
        
        return {
            "roll_deg": round(roll * self.config.roll_gain, 2),
            "pitch_deg": round(pitch * self.config.pitch_gain, 2),
            "yaw_deg": round(yaw * self.config.yaw_gain, 2),
        }

    def estimate_attitude_rates(
        self,
        time_s: float,
        wave_model = None,
    ) -> dict:
        """
        Calculate analytical derivatives of ship roll, pitch, and yaw (Euler rates) in deg/s.
        """
        if wave_model is None or not wave_model.components:
            return {"roll_rate_dps": 0.0, "pitch_rate_dps": 0.0, "yaw_rate_dps": 0.0}

        relative_wave_angle = abs(
            self.config.heading_deg - self.config.wave_direction_deg
        )
        
        if relative_wave_angle > 180:
            relative_wave_angle = 360 - relative_wave_angle

        beam_factor = abs(math.sin(math.radians(relative_wave_angle)))
        head_factor = abs(math.cos(math.radians(relative_wave_angle)))

        # Time derivatives of phase-shifted irregular wave profiles
        roll_rate = wave_model.estimate_wave_velocity(time_s, phase_shift_rad=math.pi / 2) * 4.0 * beam_factor
        pitch_rate = wave_model.estimate_wave_velocity(time_s, phase_shift_rad=0.0) * 2.5 * head_factor
        yaw_rate = wave_model.estimate_wave_velocity(time_s, phase_shift_rad=math.pi) * 0.6 * beam_factor

        return {
            "roll_rate_dps": roll_rate * self.config.roll_gain,
            "pitch_rate_dps": pitch_rate * self.config.pitch_gain,
            "yaw_rate_dps": yaw_rate * self.config.yaw_gain,
        }
