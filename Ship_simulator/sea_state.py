from config import SimulatorConfig


class SeaStateEstimator:
    """
    World Meteorological Organization (WMO) Sea State Model
    """
    
    def __init__(self, config: SimulatorConfig) -> None:
        self.config = config
        
        self.sea_states = {
            0: {"sea_state": 0, "description": "Calm (Glassy)", "Hs": 0.0, "Tp": 0.0},
            1: {"sea_state": 1, "description": "Calm (Rippled)", "Hs": 0.10, "Tp": 2.0},
            2: {"sea_state": 2, "description": "Smooth", "Hs": 0.30, "Tp": 3.0},
            3: {"sea_state": 3, "description": "Slight", "Hs": 0.90, "Tp": 5.0},
            4: {"sea_state": 4, "description": "Moderate", "Hs": 1.80, "Tp": 7.0},
            5: {"sea_state": 5, "description": "Rough", "Hs": 3.00, "Tp": 8.5},
            6: {"sea_state": 6, "description": "Very Rough", "Hs": 5.00, "Tp": 10.0},
            7: {"sea_state": 7, "description": "High", "Hs": 7.50, "Tp": 11.5},
            8: {"sea_state": 8, "description": "Very High", "Hs": 11.0, "Tp": 13.0},
            9: {"sea_state": 9, "description": "Phenomenal", "Hs": 15.0, "Tp": 15.0}
        }

    def classify(self, wave_height_m: float) -> str:
        if wave_height_m < 0.1: return "Calm"
        if wave_height_m < 0.25: return "Calm"
        if wave_height_m < 0.6: return "Smooth"
        if wave_height_m < 1.25: return "Slight"
        if wave_height_m < 2.5: return "Moderate"
        if wave_height_m < 4.0: return "Rough"
        if wave_height_m < 6.0: return "Very Rough"
        if wave_height_m < 9.0: return "High"
        if wave_height_m < 14.0: return "Very High"
        return "Phenomenal"
    
    def get_parameters(self, sea_state: int = None) -> dict:
        if sea_state is None:
            sea_state = getattr(self.config, 'sea_state', 4)
        return self.sea_states.get(sea_state, self.sea_states[4])
