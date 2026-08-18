from config import SimulatorConfig
from sea_state import SeaStateEstimator
from waves import WaveModel
from ship import ShipMotionModel
from imu import IMUSensorModel
from look_angles import LookAngleCalculator
import math
import random


def calculate_position_change(ship_speed_knots: float, heading_deg: float, current_latitude_deg: float, dt: float) -> tuple:
    """
    Calculate latitude and longitude change based on ship speed, heading, and current latitude.
    Accounts for Earth's curvature (longitude degrees get smaller at higher latitudes).
    
    Returns:
        tuple: (delta_latitude, delta_longitude) in degrees
    """
    nm_per_second = ship_speed_knots / 3600.0
    distance_nm = nm_per_second * dt
    heading_rad = math.radians(heading_deg)
    latitude_rad = math.radians(current_latitude_deg)
    delta_latitude = (distance_nm / 60.0) * math.cos(heading_rad)
    delta_longitude = (distance_nm / 60.0) * math.sin(heading_rad) / max(0.1, math.cos(latitude_rad))
    return delta_latitude, delta_longitude


def main():

    print("=" * 70)
    print("            MARINE SHIP MOTION SIMULATOR")
    print("=" * 70)

    while True:
        try:
            sea_state_input = int(input("Enter Sea State (0-9): "))
            if 0 <= sea_state_input <= 9:
                break
            print("Please enter a value between 0 and 9.\n")
        except ValueError:
            print("Invalid input.\n")

    config = SimulatorConfig()
    config.sea_state = sea_state_input

    sea = SeaStateEstimator(config)
    sea_params = sea.get_parameters(sea_state_input)
    config.significant_wave_height_m = sea_params["Hs"]

    wave = WaveModel(config)
    wave.set_wave_parameters(sea_params["Hs"], sea_params["Tp"])
    ship = ShipMotionModel(config)
    imu = IMUSensorModel(config)
    look = LookAngleCalculator(config)

    print("\n" + "=" * 70)
    print("SIMULATION CONFIGURATION")
    print("=" * 70)
    print(f"Sea State        : {sea_state_input} - {sea_params['description']}")
    print(f"Wave Height Hs   : {sea_params['Hs']} m")
    print(f"Wave Period Tp   : {sea_params['Tp']} s")
    print("-" * 70)
    print(f"Ship Speed       : {config.ship_speed_knots:6.2f} knots")
    print(f"Ship Heading     : {config.heading_deg:6.2f}°")
    print(f"Wave Direction   : {config.wave_direction_deg:6.2f}°")
    print(f"Initial Position : Lat {config.initial_latitude_deg:8.5f}°, Lon {config.initial_longitude_deg:8.5f}°")
    print(f"Satellite        : {config.satellite_name} ({config.satellite_longitude_deg}°E)")
    print("=" * 70 + "\n")

    dt = 0.02

    if sea_state_input <= 2:
        simulation_duration = 10.0
    elif sea_state_input <= 5:
        simulation_duration = 15.0
    elif sea_state_input <= 7:
        simulation_duration = 20.0
    else:
        simulation_duration = 25.0

    t = 0.0
    next_print_time = 0.0
    current_latitude = config.initial_latitude_deg
    current_longitude = config.initial_longitude_deg
    total_distance_traveled_nm = 0.0
    wave_direction_base = config.wave_direction_deg

    while t <= simulation_duration:

        wave_direction_variation = random.uniform(-5.0, 5.0)
        current_wave_direction = wave_direction_base + wave_direction_variation

        wave_height = wave.estimate_wave_height(t)

        attitude = ship.estimate_attitude(
            wave_height,
            sea_params["Tp"],
            t
        )

        imu_data = imu.reading_from_attitude(attitude)

        delta_lat, delta_lon = calculate_position_change(
            config.ship_speed_knots,
            config.heading_deg,
            current_latitude,
            dt
        )

        current_latitude += delta_lat
        current_longitude += delta_lon

        distance_in_step = (config.ship_speed_knots / 3600.0) * dt
        total_distance_traveled_nm += distance_in_step

        # Print Once Every Second
        if t >= next_print_time:

            sea_class = sea.classify(wave_height)

            print("=" * 70)
            print(f"Time            : {t:6.2f} s")
            print("=" * 70)
            print(f"Position        : Lat {current_latitude:.6f}°, Lon {current_longitude:.6f}°")
            print(f"Distance        : {total_distance_traveled_nm:.5f} nm")
            print(f"Ship Heading    : {config.heading_deg:6.2f}°")
            print(f"Wave Direction  : {current_wave_direction:6.2f}°")
            print(f"Wave Height     : {wave_height:6.2f} m  |  Sea Class: {sea_class}")
            print(f"Roll            : {imu_data['roll_deg']:7.2f}°")
            print(f"Pitch           : {imu_data['pitch_deg']:7.2f}°")
            print(f"Yaw             : {imu_data['yaw_deg']:7.2f}°")
            print("-" * 70)
            print(f"Gyro  X (Roll)  : {imu_data['gyro_x_dps']:8.3f} °/s")
            print(f"Gyro  Y (Pitch) : {imu_data['gyro_y_dps']:8.3f} °/s")
            print(f"Gyro  Z (Yaw)   : {imu_data['gyro_z_dps']:8.3f} °/s")
            print("-" * 70)
            print(f"Accel X         : {imu_data['accel_x_g']:8.4f} g")
            print(f"Accel Y         : {imu_data['accel_y_g']:8.4f} g")
            print(f"Accel Z         : {imu_data['accel_z_g']:8.4f} g")
            print("-" * 70)

            # Satellite Look Angles & ACU Command
            acu = look.generate_acu_command(
                current_latitude,
                current_longitude,
                imu_data['roll_deg'],
                imu_data['pitch_deg'],
                imu_data['yaw_deg'],
            )

            print(f"Satellite       : {acu['satellite_name']} ({acu['satellite_lon_deg']}°E)")
            print(f"Nominal Az      : {acu['nominal_az_deg']:7.2f}°")
            print(f"Nominal El      : {acu['nominal_el_deg']:7.2f}°")
            print("-" * 70)
            print(f"ACU CMD >>>  AZ: {acu['corrected_az_deg']:7.2f}°   EL: {acu['corrected_el_deg']:7.2f}°")
            print(f"  Az Correction : {acu['az_correction_deg']:+7.2f}°")
            print(f"  El Correction : {acu['el_correction_deg']:+7.2f}°")
            print("=" * 70)

            next_print_time += 1.0

        t += dt

    print("\n" + "=" * 70)
    print("SIMULATION SUMMARY")
    print("=" * 70)
    print(f"Total Distance Traveled : {total_distance_traveled_nm:.5f} nautical miles")
    print(f"Expected Distance       : {(config.ship_speed_knots / 3600.0) * simulation_duration:.5f} nm (Speed × Duration)")
    print(f"Final Position          : Lat {current_latitude:.6f}°, Lon {current_longitude:.6f}°")
    print(f"Position Change         : Lat diff {current_latitude - config.initial_latitude_deg:.6f}°, Lon diff {current_longitude - config.initial_longitude_deg:.6f}°")
    print(f"Simulation Duration     : {simulation_duration} seconds")
    print(f"Ship Speed              : {config.ship_speed_knots:.2f} knots")
    print(f"Ship Heading            : {config.heading_deg:.2f}°")
    print("Simulation Completed Successfully.")
    print("=" * 70)


if __name__ == "__main__":
    main()