import math
from config import SimulatorConfig


import math
import random
from config import SimulatorConfig


class WaveModel:
    """
    Ocean Wave Generator
    
    Generates irregular sea surface elevations using a multi-frequency
    sinusoidal wave model based on the selected WMO Sea State.
    """
    
    def __init__(self, config: SimulatorConfig) -> None:
        self.config = config
        self.significant_wave_height = config.significant_wave_height_m
        self.wave_period = 7.0  # Default wave period
        self.components = []
        self._generate_components()

    def _generate_components(self) -> None:
        """Generate irregular wave components based on significant wave height and period"""
        if self.wave_period <= 0 or self.significant_wave_height <= 0:
            self.components = []
            return

        # Generate 10 wave components to create a realistic irregular sea state
        self.components = []
        num_components = 10
        base_omega = (2 * math.pi) / self.wave_period

        # Total variance for significant wave height Hs is (Hs/4)^2
        # We distribute this variance among the components
        total_variance = (self.significant_wave_height / 4.0) ** 2
        var_per_component = total_variance / num_components
        amp_per_component = math.sqrt(2 * var_per_component)

        # Seed the generator for repeatable but irregular wave profiles
        rnd = random.Random(42)

        for i in range(num_components):
            # Vary frequency slightly around the base frequency (0.4x to 2.2x)
            freq_factor = 0.4 + (i / (num_components - 1)) * 1.8
            omega_i = base_omega * freq_factor

            # Random phase angle between 0 and 2pi
            phase_i = rnd.uniform(0, 2 * math.pi)

            # Add small random variation to amplitude (±20%)
            amp_i = amp_per_component * rnd.uniform(0.8, 1.2)

            self.components.append({
                "amplitude": amp_i,
                "omega": omega_i,
                "phase": phase_i
            })

    def set_wave_parameters(self, significant_wave_height: float, wave_period: float) -> None:
        """Update wave parameters based on sea state"""
        self.significant_wave_height = significant_wave_height
        self.wave_period = wave_period if wave_period > 0 else 1.0
        self._generate_components()

    def estimate_wave_height(self, time_s: float, phase_shift_rad: float = 0.0) -> float:
        """
        Returns the instantaneous sea surface elevation using
        a sum of sinusoidal wave components with optional phase shift.
        """
        if not self.components:
            return 0.0
        
        elevation = 0.0
        for comp in self.components:
            elevation += comp["amplitude"] * math.sin(comp["omega"] * time_s + comp["phase"] + phase_shift_rad)
        
        return elevation

    def estimate_wave_velocity(self, time_s: float, phase_shift_rad: float = 0.0) -> float:
        """
        Returns the analytical time derivative of the wave elevation.
        Used for computing clean, physically accurate angular rates for the gyroscope.
        """
        if not self.components:
            return 0.0
        
        velocity = 0.0
        for comp in self.components:
            # Time derivative of sin(w*t + p + shift) is w * cos(w*t + p + shift)
            velocity += comp["amplitude"] * comp["omega"] * math.cos(comp["omega"] * time_s + comp["phase"] + phase_shift_rad)
        
        return velocity
