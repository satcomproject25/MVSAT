import time
from config import SimulatorConfig
from ship import ShipMotionModel
from look_angles import LookAngleCalculator

config = SimulatorConfig()
config.sea_state = 6

ship = ShipMotionModel(config)
acu = LookAngleCalculator(config)

sim_time = 0.0
dt = 0.02
for _ in range(500):
    sim_time += dt
    attitude = ship.estimate_attitude(2.0, 7.0, sim_time)
    
    look = acu.generate_acu_command(
        ship_latitude_deg=20.0,
        ship_longitude_deg=72.0,
        roll_deg=attitude['roll_deg'],
        pitch_deg=attitude['pitch_deg'],
        yaw_deg=attitude['yaw_deg'],
        dt=dt,
        sim_time=sim_time
    )
    print(f"Time: {sim_time:.2f}s | Err: {look['pointing_error_deg']:.3f} | UI State: {look['tracking_state']} | ACU State: {acu.state}")
