import asyncio
import json
import math
import random
import http.server
import socketserver
import threading
import os
import websockets

from config import SimulatorConfig
from sea_state import SeaStateEstimator
from waves import WaveModel
from ship import ShipMotionModel
from imu import IMUSensorModel
from look_angles import LookAngleCalculator

# Position change calculator (from main.py)
def calculate_position_change(ship_speed_knots: float, heading_deg: float, current_latitude_deg: float, dt: float) -> tuple:
    nm_per_second = ship_speed_knots / 3600.0
    distance_nm = nm_per_second * dt
    heading_rad = math.radians(heading_deg)
    latitude_rad = math.radians(current_latitude_deg)
    delta_latitude = (distance_nm / 60.0) * math.cos(heading_rad)
    delta_longitude = (distance_nm / 60.0) * math.sin(heading_rad) / max(0.1, math.cos(latitude_rad))
    return delta_latitude, delta_longitude

def calculate_nmea_checksum(sentence_body: str) -> str:
    checksum = 0
    for char in sentence_body:
        checksum ^= ord(char)
    return f"{checksum:02X}"

class SimulationServer:
    def __init__(self):
        self.clients = set()
        self.running = False
        self.simulation_task = None
        self.config = SimulatorConfig()
        self.sim_time = 0.0
        
        # Instantiate modules
        self.sea = SeaStateEstimator(self.config)
        self.wave = WaveModel(self.config)
        self.ship = ShipMotionModel(self.config)
        self.imu = IMUSensorModel(self.config)
        self.look = LookAngleCalculator(self.config)

        # Position tracking
        self.current_latitude = self.config.initial_latitude_deg
        self.current_longitude = self.config.initial_longitude_deg
        self.total_distance_traveled_nm = 0.0
        
        # Heading tracking for turn rate & gyrocompass lag
        self.target_heading_deg = self.config.heading_deg
        self.current_heading_deg = self.config.heading_deg
        self.gyro_heading_deg = self.config.heading_deg

    async def register(self, websocket):
        self.clients.add(websocket)
        print(f"Client connected. Total clients: {len(self.clients)}")
        if not self.running:
            self.config.sea_state = 4
        # Send current status
        await websocket.send(json.dumps({
            "type": "status",
            "running": self.running,
            "sea_state": self.config.sea_state,
            "satellite_name": self.config.satellite_name,
            "satellite_longitude_deg": self.config.satellite_longitude_deg,
            "heading_deg": self.config.heading_deg
        }))
        await self.send_single_update()

    async def send_single_update(self):
        """Broadcasts a single data frame representing the current static state (used when simulator is stopped)."""
        sea_params = self.sea.get_parameters(self.config.sea_state)
        
        # Static attitude (no motion)
        attitude = {"roll_deg": 0.0, "pitch_deg": 0.0, "yaw_deg": 0.0}
        
        imu_data = {
            'roll_deg': 0.0, 'pitch_deg': 0.0, 'yaw_deg': 0.0,
            'gyro_x_dps': 0.0, 'gyro_y_dps': 0.0, 'gyro_z_dps': 0.0,
            'accel_x_g': 0.0, 'accel_y_g': 0.0, 'accel_z_g': 1.0
        }
        
        # Align headings when stopped/paused
        self.current_heading_deg = self.config.heading_deg
        self.gyro_heading_deg = self.config.heading_deg

        # Calculate static look angles based on current configuration
        acu = self.look.generate_acu_command(
            self.current_latitude,
            self.current_longitude,
            0.0, 0.0, 0.0
        )
        
        # Generate NMEA input sentences and Orbit control commands sent TO the ACU
        hdt_body = f"HEHDT,{self.gyro_heading_deg:.1f},T"
        hdt_str = f"${hdt_body}*{calculate_nmea_checksum(hdt_body)}"

        prdid_body = "PRDID,0.00,0.00"
        prdid_str = f"${prdid_body}*{calculate_nmea_checksum(prdid_body)}"

        if self.look.state == "SEARCHING":
            host_cmd = "CMD -> EXECUTE_SPIRAL_SEARCH_PATTERN"
        elif self.look.state == "LOST_LOCK":
            host_cmd = "CMD -> STANDBY_SIGNAL_LOSS_MUTING"
        elif self.look.state == "REACQUIRING":
            host_cmd = f"CMD -> SLEW_TO_REACQUIRE_LOOK_ANGLES (AZ: {acu['nominal_az_deg']:.2f}°, EL: {acu['nominal_el_deg']:.2f}°)"
        else:
            host_cmd = f"CMD -> MAINTAIN_ACTIVE_STABILIZATION (LOCK: {acu['satellite_name']})"
            
        acu_cmd_str = f"{hdt_str}\n{prdid_str}\n{host_cmd}"
        
        data = {
            "type": "data",
            "time": 0.0,
            "sea_state": self.config.sea_state,
            "sea_description": sea_params['description'],
            "position": {"lat": self.current_latitude, "lon": self.current_longitude},
            "distance_nm": self.total_distance_traveled_nm,
            "heading": self.gyro_heading_deg,
            "speed_knots": self.config.ship_speed_knots,
            "wave_direction": self.config.wave_direction_deg,
            "wave_height": 0.0,
            "sea_class": "Calm",
            "hs": sea_params["Hs"],
            "tp": sea_params["Tp"],
            "attitude": {"roll": 0.0, "pitch": 0.0, "yaw": 0.0},
            "gyrocompass": {
                "target_heading": self.config.heading_deg,
                "actual_heading": self.config.heading_deg,
                "gyro_heading": self.config.heading_deg,
                "heading_error": 0.0,
                "rate_of_turn": 0.0,
                "settling_status": "SETTLED / LOCKED"
            },
            "imu": {
                "gyro_x": 0.0, "gyro_y": 0.0, "gyro_z": 0.0,
                "accel_x": 0.0, "accel_y": 0.0, "accel_z": 1.0
            },
            "acu": {
                "satellite": acu['satellite_name'],
                "sat_lon": acu['satellite_lon_deg'],
                "nominal_az": acu['nominal_az_deg'],
                "nominal_el": acu['nominal_el_deg'],
                "corrected_az": acu['corrected_az_deg'],
                "corrected_el": acu['corrected_el_deg'],
                "az_correction": acu['az_correction_deg'],
                "el_correction": acu['el_correction_deg'],
                "pedestal_az": acu['pedestal_az_deg'],
                "pedestal_el": acu['pedestal_el_deg'],
                "acu_cmd_str": acu_cmd_str,
                "tracking_state": acu['tracking_state'],
                "pointing_error": acu['pointing_error_deg'],
                "rf_rssi": acu['rf_rssi'],
                "rf_cn": acu['rf_cn'],
                "rf_ebno": acu['rf_ebno'],
                "sat_lat": acu['sat_lat_deg'],
                "sat_lon": acu['sat_lon_deg'],
                "slant_range": acu['slant_range_km'],
                "target_skew": acu['target_skew_deg'],
                "actual_skew": acu['actual_skew_deg'],
                "skew_error": acu['skew_error_deg'],
                "cross_pol_isolation": acu['cross_pol_isolation']
            }
        }
        await self.broadcast(data)

    async def unregister(self, websocket):
        self.clients.remove(websocket)
        print(f"Client disconnected. Total clients: {len(self.clients)}")

    async def broadcast(self, message):
        if self.clients:
            payload = json.dumps(message)
            await asyncio.gather(*[client.send(payload) for client in self.clients])

    async def simulation_loop(self):
        print("Starting simulation loop...")
        dt = 0.02
        t = 0.0
        
        # Initialize simulation values (preserve existing persistent position)
        wave_direction_base = self.config.wave_direction_deg
        step_counter = 0
        WARP_FACTOR = 1.0 # Realistic ship speed so GEO satellites appear stationary

        try:
            while self.running:
                self.sim_time = t
                # Randomize wave direction slightly and add slow weather drifting
                self.config.wave_direction_deg = (self.config.wave_direction_deg + 0.005) % 360.0
                wave_direction_variation = random.uniform(-5.0, 5.0)
                current_wave_direction = self.config.wave_direction_deg + wave_direction_variation

                # Ocean Wave
                wave_height = self.wave.estimate_wave_height(t)

                # Ship Motion
                sea_params = self.sea.get_parameters(self.config.sea_state)
                attitude = self.ship.estimate_attitude(
                    wave_height,
                    sea_params["Tp"],
                    t,
                    wave_model=self.wave
                )

                # Estimate Attitude Rates (Analytical Derivatives)
                attitude_rates = self.ship.estimate_attitude_rates(t, wave_model=self.wave)

                # IMU Reading (Pass rates to calculate body-frame p,q,r)
                imu_data = self.imu.reading_from_attitude(attitude, attitude_rates)

                # Calculate dynamic speed based on base speed (cruise control)
                base_speed = self.config.ship_speed_knots
                if base_speed > 0.1:
                    current_speed_knots = base_speed
                else:
                    current_speed_knots = 0.0

                # -------------------------------------------------
                # Dynamic Ship Turning Rate & Gyrocompass Lag
                # -------------------------------------------------
                # Heading error wrapped to [-180, 180]
                heading_error = ((self.target_heading_deg - self.current_heading_deg + 180) % 360) - 180
                
                # Maximum turn rate is proportional to ship speed (2.2 deg/sec at 20 knots)
                max_turn_deg_per_sec = 2.2 * max(0.1, current_speed_knots / 20.0)
                max_turn_step = max_turn_deg_per_sec * dt
                
                # Slew actual ship heading towards target heading
                last_heading = self.current_heading_deg
                if abs(heading_error) <= max_turn_step:
                    self.current_heading_deg = self.target_heading_deg
                else:
                    self.current_heading_deg += math.copysign(max_turn_step, heading_error)
                self.current_heading_deg %= 360.0
                
                # Calculate Rate of Turn (ROT) in deg/s
                self.rot_dps = (((self.current_heading_deg - last_heading + 180) % 360) - 180) / dt
                
                # Slew gyro heading towards actual heading with a 1.0s time constant (first-order lag)
                gyro_error = ((self.current_heading_deg - self.gyro_heading_deg + 180) % 360) - 180
                self.gyro_heading_deg += gyro_error * (dt / 1.0)
                self.gyro_heading_deg %= 360.0
                
                # Add minor high-frequency measurement noise (σ = 0.05°)
                gyro_noise = random.gauss(0.0, 0.05)
                reported_gyro_heading = (self.gyro_heading_deg + gyro_noise) % 360.0
                
                # Heading error between helm target and gyrocompass reading
                self.gyro_error_deg = ((self.target_heading_deg - reported_gyro_heading + 180) % 360) - 180
                
                # Update config heading with the gyrocompass heading (since ACU relies on gyro data)
                self.config.heading_deg = reported_gyro_heading

                # Calculate position change using actual ship heading (travel direction)
                delta_lat, delta_lon = calculate_position_change(
                    current_speed_knots * WARP_FACTOR,
                    self.current_heading_deg,
                    self.current_latitude,
                    dt
                )

                self.current_latitude += delta_lat
                self.current_longitude += delta_lon

                # Distance traveled (warped to match coordinates)
                distance_in_step = ((current_speed_knots * WARP_FACTOR) / 3600.0) * dt
                self.total_distance_traveled_nm += distance_in_step

                # Calculate look angles and ACU command
                acu = self.look.generate_acu_command(
                    self.current_latitude,
                    self.current_longitude,
                    imu_data['roll_deg'],
                    imu_data['pitch_deg'],
                    imu_data['yaw_deg'],
                    dt=dt,
                    sim_time=t,
                    wave_height=wave_height
                )

                # Generate NMEA input sentences and Orbit control commands sent TO the ACU
                hdt_body = f"HEHDT,{self.config.heading_deg:.1f},T"
                hdt_str = f"${hdt_body}*{calculate_nmea_checksum(hdt_body)}"

                prdid_body = f"PRDID,{imu_data['pitch_deg']:.2f},{imu_data['roll_deg']:.2f}"
                prdid_str = f"${prdid_body}*{calculate_nmea_checksum(prdid_body)}"

                # Host control command (descriptive verbal commands sent to the ACU)
                if self.look.state == "SEARCHING":
                    host_cmd = "CMD -> EXECUTE_SPIRAL_SEARCH_PATTERN"
                elif self.look.state == "ACQUIRING":
                    host_cmd = "CMD -> OPTIMIZE_BEACON_SIGNAL_LOCK"
                elif self.look.state == "LOST_LOCK":
                    host_cmd = "CMD -> STANDBY_SIGNAL_LOSS_MUTING"
                elif self.look.state == "REACQUIRING":
                    host_cmd = f"CMD -> SLEW_TO_REACQUIRE_LOOK_ANGLES (AZ: {acu['nominal_az_deg']:.2f}°, EL: {acu['nominal_el_deg']:.2f}°)"
                elif self.look.state == "DEGRADED":
                    host_cmd = "CMD -> ENHANCE_COMPENSATION_LOOP (DEGRADED_SIGNAL)"
                else: # TRACKING
                    host_cmd = f"CMD -> MAINTAIN_ACTIVE_STABILIZATION (LOCK: {acu['satellite_name']})"

                acu_cmd_str = f"{hdt_str}\n{prdid_str}\n{host_cmd}"

                # Broadcast every 3rd step (~16.6Hz) to prevent browser overload
                if step_counter % 3 == 0:
                    data = {
                        "type": "data",
                        "time": round(t, 2),
                        "sea_state": self.config.sea_state,
                        "sea_description": sea_params['description'],
                        "position": {"lat": self.current_latitude, "lon": self.current_longitude},
                        "distance_nm": self.total_distance_traveled_nm,
                        "heading": self.config.heading_deg,
                        "speed_knots": current_speed_knots,
                        "wave_direction": current_wave_direction,
                        "wave_height": wave_height,
                        "sea_class": self.sea.classify(sea_params["Hs"]),
                        "hs": sea_params["Hs"],
                        "tp": sea_params["Tp"],
                        "attitude": {
                            "roll": imu_data['roll_deg'],
                            "pitch": imu_data['pitch_deg'],
                            "yaw": imu_data['yaw_deg']
                        },
                        "gyrocompass": {
                            "target_heading": self.target_heading_deg,
                            "actual_heading": self.current_heading_deg,
                            "gyro_heading": self.config.heading_deg, # this has noise and lag applied
                            "heading_error": self.gyro_error_deg,
                            "rate_of_turn": self.rot_dps,
                            "settling_status": "SETTLED / LOCKED" if abs(self.gyro_error_deg) < 0.2 and abs(self.rot_dps) < 0.1 else "SLEWING / BALANCING"
                        },
                        "imu": {
                            "gyro_x": imu_data['gyro_x_dps'],
                            "gyro_y": imu_data['gyro_y_dps'],
                            "gyro_z": imu_data['gyro_z_dps'],
                            "accel_x": imu_data['accel_x_g'],
                            "accel_y": imu_data['accel_y_g'],
                            "accel_z": imu_data['accel_z_g']
                        },
                        "acu": {
                            "satellite": acu['satellite_name'],
                            "sat_lon": acu['satellite_lon_deg'],
                            "nominal_az": acu['nominal_az_deg'],
                            "nominal_el": acu['nominal_el_deg'],
                            "corrected_az": acu['corrected_az_deg'],
                            "corrected_el": acu['corrected_el_deg'],
                            "az_correction": acu['az_correction_deg'],
                            "el_correction": acu['el_correction_deg'],
                            "pedestal_az": acu['pedestal_az_deg'],
                            "pedestal_el": acu['pedestal_el_deg'],
                            "acu_cmd_str": acu_cmd_str,
                            "tracking_state": acu['tracking_state'],
                            "pointing_error": acu['pointing_error_deg'],
                            "rf_rssi": acu['rf_rssi'],
                            "rf_cn": acu['rf_cn'],
                            "rf_ebno": acu['rf_ebno'],
                            "sat_lat": acu['sat_lat_deg'],
                            "sat_lon": acu['sat_lon_deg'],
                            "slant_range": acu['slant_range_km'],
                            "target_skew": acu['target_skew_deg'],
                            "actual_skew": acu['actual_skew_deg'],
                            "skew_error": acu['skew_error_deg'],
                            "cross_pol_isolation": acu['cross_pol_isolation']
                        }
                    }
                    await self.broadcast(data)

                t += dt
                step_counter += 1
                await asyncio.sleep(dt)

        except asyncio.CancelledError:
            print("Simulation loop cancelled.")
        finally:
            self.running = False
            print("Simulation loop stopped.")

    async def handle_message(self, websocket, message_str):
        try:
            msg = json.loads(message_str)
            action = msg.get("action")
            
            if action == "start":
                sea_state = msg.get("sea_state", 4)
                print(f"Received start command for sea state: {sea_state}. Resetting ship position to default coordinates.")
                
                # Update config
                self.config.sea_state = sea_state
                sea_params = self.sea.get_parameters(sea_state)
                self.config.significant_wave_height_m = sea_params["Hs"]
                self.wave.set_wave_parameters(sea_params["Hs"], sea_params["Tp"])
                
                # Force ACU to start in SEARCHING mode to execute real search & acquisition sequence
                self.look.state = "SEARCHING"
                self.look.state_time = 0.0
                self.look.signal_loss_timer = 0.0
                
                if self.simulation_task and self.running:
                    # Smoothly update sea state and trigger ACU search without stopping task
                    await self.broadcast({"type": "status", "running": True, "sea_state": sea_state})
                else:
                    self.current_latitude = self.config.initial_latitude_deg
                    self.current_longitude = self.config.initial_longitude_deg
                    self.total_distance_traveled_nm = 0.0
                    self.running = True
                    self.simulation_task = asyncio.create_task(self.simulation_loop())
                    await self.broadcast({"type": "status", "running": True, "sea_state": sea_state})
                
            elif action == "stop":
                print("Received stop command")
                if self.simulation_task:
                    self.running = False
                    self.simulation_task.cancel()
                    await self.simulation_task
                    self.simulation_task = None
                self.look.state = "SEARCHING"
                self.look.state_time = 0.0
                await self.broadcast({"type": "status", "running": False, "sea_state": self.config.sea_state})
                await self.send_single_update()
                
            elif action == "reset_position":
                print("Received reset position command")
                self.current_latitude = self.config.initial_latitude_deg
                self.current_longitude = self.config.initial_longitude_deg
                self.total_distance_traveled_nm = 0.0
                self.look.state = "SEARCHING"
                self.look.state_time = 0.0
                await self.broadcast({
                    "type": "status",
                    "running": self.running,
                    "sea_state": self.config.sea_state,
                    "satellite_name": self.config.satellite_name,
                    "satellite_longitude_deg": self.config.satellite_longitude_deg
                })
                await self.send_single_update()
                
            elif action == "set_satellite":
                sat_name = msg.get("satellite_name")
                sat_lon = float(msg.get("satellite_longitude_deg", 93.5))
                sat_lat = float(msg.get("satellite_latitude_deg", 0.0))
                sat_alt = float(msg.get("satellite_altitude_km", 35786.0))
                print(f"Setting satellite to {sat_name} ({sat_lon}°E, {sat_lat}°N, {sat_alt}km)")
                
                # Update config
                self.config.satellite_name = sat_name
                self.config.satellite_longitude_deg = sat_lon
                self.config.satellite_latitude_deg = sat_lat
                self.config.satellite_altitude_km = sat_alt
                
                # Force the ACU into SEARCHING mode to execute full search & acquisition sequence
                self.look.state = "SEARCHING"
                self.look.state_time = 0.0
                self.look.signal_loss_timer = 0.0
                self.look.satellite_epoch_time = self.sim_time
                
                # Broadcast updated status immediately so non-running UI also receives satellite details
                await self.broadcast({
                    "type": "status",
                    "running": self.running,
                    "sea_state": self.config.sea_state,
                    "satellite_name": sat_name,
                    "satellite_longitude_deg": sat_lon,
                    "satellite_latitude_deg": sat_lat,
                    "satellite_altitude_km": sat_alt
                })
                await self.send_single_update()
                
            elif action == "set_heading":
                heading_deg = float(msg.get("heading_deg", 45.0))
                print(f"Setting target heading to {heading_deg}°")
                
                # Update target, config, and tracking headings
                self.target_heading_deg = heading_deg
                self.config.heading_deg = heading_deg
                self.current_heading_deg = heading_deg
                self.gyro_heading_deg = heading_deg
                
                # Broadcast updated status immediately so non-running UI receives heading details
                await self.broadcast({
                    "type": "status",
                    "running": self.running,
                    "sea_state": self.config.sea_state,
                    "heading_deg": heading_deg
                })
                await self.send_single_update()
                
                
            elif action == "set_speed":
                speed_knots = float(msg.get("speed_knots", 20.0))
                print(f"Setting speed to {speed_knots} knots")
                
                # Update config
                self.config.ship_speed_knots = speed_knots
                
                # Broadcast updated status immediately so non-running UI receives speed details
                await self.broadcast({
                    "type": "status",
                    "running": self.running,
                    "sea_state": self.config.sea_state,
                    "speed_knots": speed_knots
                })
                await self.send_single_update()
                

        except Exception as e:
            print(f"Error handling message: {e}")

    async def ws_handler(self, websocket, *args, **kwargs):
        await self.register(websocket)
        try:
            async for message in websocket:
                await self.handle_message(websocket, message)
        except websockets.exceptions.ConnectionClosedError:
            pass
        finally:
            await self.unregister(websocket)

class ReuseableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True

class NoCacheHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Force browser to never cache files (essential for real-time development reloading)
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        super().end_headers()

def start_http_server():
    PORT = 8000
    script_dir = os.path.dirname(os.path.abspath(__file__))
    web_dir = os.path.join(script_dir, 'dashboard')
    if not os.path.exists(web_dir):
        os.makedirs(web_dir)
    os.chdir(web_dir)
    Handler = NoCacheHTTPRequestHandler
    try:
        with ReuseableTCPServer(("", PORT), Handler) as httpd:
            print(f"HTTP web server running at http://localhost:{PORT}")
            httpd.serve_forever()
    except OSError:
        print(f"HTTP web server already running on port {PORT}.")

async def main_async():
    server = SimulationServer()
    try:
        async with websockets.serve(server.ws_handler, "127.0.0.1", 8765):
            print("WebSocket Server running at ws://127.0.0.1:8765")
            await asyncio.Future()  # run forever
    except OSError:
        print("WebSocket server port 8765 is already in use by another running server instance.")

if __name__ == "__main__":
    threading.Thread(target=start_http_server, daemon=True).start()
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\nServer shutting down.")
