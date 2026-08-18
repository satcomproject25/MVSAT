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
        
        # Instantiate modules
        self.sea = SeaStateEstimator(self.config)
        self.wave = WaveModel(self.config)
        self.ship = ShipMotionModel(self.config)
        self.imu = IMUSensorModel(self.config)
        self.look = LookAngleCalculator(self.config)

    async def register(self, websocket):
        self.clients.add(websocket)
        print(f"Client connected. Total clients: {len(self.clients)}")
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
        
        # Calculate static look angles based on current configuration
        acu = self.look.generate_acu_command(
            self.config.initial_latitude_deg,
            self.config.initial_longitude_deg,
            0.0, 0.0, 0.0
        )
        
        # Generate NMEA ACU sentence
        nmea_body = f"GPACU,{acu['corrected_az_deg']:.2f},{acu['corrected_el_deg']:.2f},{acu['pedestal_az_deg']:.2f},{acu['pedestal_el_deg']:.2f}"
        acu_cmd_str = f"${nmea_body}*{calculate_nmea_checksum(nmea_body)}"
        
        data = {
            "type": "data",
            "time": 0.0,
            "sea_state": self.config.sea_state,
            "sea_description": sea_params['description'],
            "position": {"lat": self.config.initial_latitude_deg, "lon": self.config.initial_longitude_deg},
            "distance_nm": 0.0,
            "heading": self.config.heading_deg,
            "speed_knots": self.config.ship_speed_knots,
            "wave_direction": self.config.wave_direction_deg,
            "wave_height": 0.0,
            "sea_class": "Calm",
            "hs": sea_params["Hs"],
            "tp": sea_params["Tp"],
            "attitude": {"roll": 0.0, "pitch": 0.0, "yaw": 0.0},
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
                "acu_cmd_str": acu_cmd_str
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
        
        # Initialize simulation values
        current_latitude = self.config.initial_latitude_deg
        current_longitude = self.config.initial_longitude_deg
        total_distance_traveled_nm = 0.0
        wave_direction_base = self.config.wave_direction_deg
        
        step_counter = 0

        try:
            while self.running:
                # Add slight variation to wave direction (±5 degrees randomly)
                wave_direction_variation = random.uniform(-5.0, 5.0)
                current_wave_direction = wave_direction_base + wave_direction_variation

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

                # Calculate position change
                delta_lat, delta_lon = calculate_position_change(
                    self.config.ship_speed_knots,
                    self.config.heading_deg,
                    current_latitude,
                    dt
                )

                current_latitude += delta_lat
                current_longitude += delta_lon

                # Distance traveled
                distance_in_step = (self.config.ship_speed_knots / 3600.0) * dt
                total_distance_traveled_nm += distance_in_step

                # Calculate look angles and ACU command
                acu = self.look.generate_acu_command(
                    current_latitude,
                    current_longitude,
                    imu_data['roll_deg'],
                    imu_data['pitch_deg'],
                    imu_data['yaw_deg'],
                )

                # Generate NMEA ACU sentence
                # Format: $GPACU,AZ_ABS,EL_ABS,AZ_PED,EL_PED*Checksum
                nmea_body = f"GPACU,{acu['corrected_az_deg']:.2f},{acu['corrected_el_deg']:.2f},{acu['pedestal_az_deg']:.2f},{acu['pedestal_el_deg']:.2f}"
                acu_cmd_str = f"${nmea_body}*{calculate_nmea_checksum(nmea_body)}"

                # Broadcast every 3rd step (~16.6Hz) to prevent browser overload
                if step_counter % 3 == 0:
                    data = {
                        "type": "data",
                        "time": round(t, 2),
                        "sea_state": self.config.sea_state,
                        "sea_description": sea_params['description'],
                        "position": {"lat": current_latitude, "lon": current_longitude},
                        "distance_nm": total_distance_traveled_nm,
                        "heading": self.config.heading_deg,
                        "speed_knots": self.config.ship_speed_knots,
                        "wave_direction": current_wave_direction,
                        "wave_height": wave_height,
                        "sea_class": self.sea.classify(wave_height),
                        "hs": sea_params["Hs"],
                        "tp": sea_params["Tp"],
                        "attitude": {
                            "roll": imu_data['roll_deg'],
                            "pitch": imu_data['pitch_deg'],
                            "yaw": imu_data['yaw_deg']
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
                            "acu_cmd_str": acu_cmd_str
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
                print(f"Received start command for sea state: {sea_state}")
                
                # Update config
                self.config.sea_state = sea_state
                sea_params = self.sea.get_parameters(sea_state)
                self.config.significant_wave_height_m = sea_params["Hs"]
                self.wave.set_wave_parameters(sea_params["Hs"], sea_params["Tp"])
                
                # Reset simulation task if running
                if self.simulation_task:
                    self.running = False
                    self.simulation_task.cancel()
                    await self.simulation_task
                    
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
                await self.broadcast({"type": "status", "running": False, "sea_state": self.config.sea_state})
                await self.send_single_update()
                
            elif action == "set_satellite":
                sat_name = msg.get("satellite_name")
                sat_lon = float(msg.get("satellite_longitude_deg", 83.0))
                print(f"Setting satellite to {sat_name} ({sat_lon}°E)")
                
                # Update config
                self.config.satellite_name = sat_name
                self.config.satellite_longitude_deg = sat_lon
                
                # Broadcast updated status immediately so non-running UI also receives satellite details
                await self.broadcast({
                    "type": "status",
                    "running": self.running,
                    "sea_state": self.config.sea_state,
                    "satellite_name": sat_name,
                    "satellite_longitude_deg": sat_lon
                })
                await self.send_single_update()
                
            elif action == "set_heading":
                heading_deg = float(msg.get("heading_deg", 45.0))
                print(f"Setting heading to {heading_deg}°")
                
                # Update config
                self.config.heading_deg = heading_deg
                
                # Broadcast updated status immediately so non-running UI receives heading details
                await self.broadcast({
                    "type": "status",
                    "running": self.running,
                    "sea_state": self.config.sea_state,
                    "heading_deg": heading_deg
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

# Start simple HTTP server in a daemon thread
def start_http_server():
    PORT = 8888
    # Serve files from the dashboard subdirectory relative to the script directory
    script_dir = os.path.dirname(os.path.abspath(__file__))
    web_dir = os.path.join(script_dir, 'dashboard')
    
    # Ensure dashboard directory exists
    if not os.path.exists(web_dir):
        os.makedirs(web_dir)
        
    os.chdir(web_dir)
    
    Handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("", PORT), Handler) as httpd:
        print(f"HTTP web server running at http://localhost:{PORT}")
        httpd.serve_forever()

async def main_async():
    # Start websocket server
    server = SimulationServer()
    async with websockets.serve(server.ws_handler, "localhost", 8889):
        print("WebSocket Server running at ws://localhost:8765")
        await asyncio.Future()  # run forever

if __name__ == "__main__":
    # Start web server thread
    threading.Thread(target=start_http_server, daemon=True).start()
    
    # Run the async loop
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\nServer shutting down.")
