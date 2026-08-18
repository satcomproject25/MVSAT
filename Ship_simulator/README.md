# Marine Ship Motion Simulator

## Overview

The Marine Ship Motion Simulator is a Python-based simulation framework that models the dynamic motion of a ship under various sea conditions.

The simulator generates realistic vessel motion by modelling ocean waves and the ship's response to them. It also provides a virtual IMU (Inertial Measurement Unit) that outputs sensor data similar to that of a real marine AHRS.

This simulator is being developed as the first phase of a larger Marine VSAT Stabilization Simulator.

---

## Objectives

The simulator aims to:

- Simulate different sea conditions using the WMO Sea State scale.
- Generate realistic ocean wave profiles.
- Model ship motion caused by waves.
- Generate virtual IMU sensor outputs.
- Provide a modular platform for future integration with Marine VSAT antenna stabilization.

---

## Current Features

### Environment

- WMO Sea State selection (0–9)
- Automatic wave parameter generation
- Ocean wave simulation

### Ship Motion

- Roll simulation
- Pitch simulation
- Yaw simulation

### Virtual IMU

- Roll
- Pitch
- Yaw
- Gyroscope (Angular Velocity)
- Accelerometer

### Simulation

- Configurable simulation duration
- Configurable update rate
- Time-based continuous simulation

---

## Simulation Workflow

```text
User
 │
 ▼
Select Sea State
 │
 ▼
Sea State Model
 │
 ▼
Wave Generator
 │
 ▼
Ship Motion Model
 │
 ▼
Virtual IMU
 │
 ▼
Simulation Output
```

---

## Project Structure

```text
Ship_Simulator/

│
├── config.py
├── sea_state.py
├── waves.py
├── ship.py
├── imu.py
├── main.py
│
├── tests/
│   └── test_ship_motion.py
│
└── README.md
```

---

## Future Development

The following modules will be developed after the Ship Motion Simulator is completed.

### Phase 2

- GPS Model
- Ship Position Simulation
- Navigation Model

### Phase 3

- Satellite Look Angle Calculator
- GEO Satellite Database

### Phase 4

- Marine VSAT Stabilization
- PID Controller
- Antenna Motion Controller
- Encoder Simulation

### Phase 5

- 3D Ship Visualization
- 3D Ocean Surface
- Real-time Graphs
- Live IMU Dashboard

---

## Running the Simulator

```bash
python main.py
```

When the simulator starts, enter a WMO Sea State (0–9).

Example:

```text
Enter Sea State (0-9): 4
```

The simulator automatically calculates:

- Significant Wave Height
- Wave Period
- Wave Amplitude
- Ship Roll
- Ship Pitch
- Ship Yaw
- Virtual IMU Measurements

---

## Running the Tests

```bash
python -m unittest discover -s tests -v
```

---

## Planned Improvements

As the simulator evolves, the following models will replace the simplified implementations:

- Pierson-Moskowitz Wave Spectrum
- JONSWAP Wave Spectrum
- Response Amplitude Operator (RAO) Ship Model
- 6 Degrees of Freedom (6-DOF) Ship Motion
- Realistic IMU Bias, Drift and Noise Models
- Marine VSAT Antenna Stabilization System

---

## License

This project is intended for educational and research purposes.