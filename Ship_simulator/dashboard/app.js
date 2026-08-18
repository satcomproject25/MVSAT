// ==========================================================
// JavaScript for Marine Ship Simulation Dashboard
// ==========================================================

let ws = null;
let latestData = null;
let simulationRunning = false;

// Telemetry History Arrays (for RMS & Peak calculations)
const rollHistory = [];
const pitchHistory = [];
const accelZHistory = [];
const WINDOW_SIZE = 150; // 150 samples @ 15Hz ≈ 10 seconds of data

let peakRoll = 0.0;
let peakPitch = 0.0;
let peakYaw = 0.0;
let peakAccelZ = 1.0;

// DOM Elements
const seaStateSelect = document.getElementById('sea-state-select');
const startBtn = document.getElementById('start-btn');
const stopBtn = document.getElementById('stop-btn');
const resetPosBtn = document.getElementById('reset-pos-btn');
const connectionStatus = document.getElementById('connection-status');
const simTime = document.getElementById('sim-time');
const seaInfo = document.getElementById('sea-info');
const satSelect = document.getElementById('sat-select');

// Readouts
const rollStatusVal = document.getElementById('roll-status-val');
const rollAxisFill = document.getElementById('roll-axis-fill');
const rollPeakVal = document.getElementById('roll-peak-val');
const rollRateVal = document.getElementById('roll-rate-val');

const pitchStatusVal = document.getElementById('pitch-status-val');
const pitchAxisFill = document.getElementById('pitch-axis-fill');
const pitchPeakVal = document.getElementById('pitch-peak-val');
const pitchRateVal = document.getElementById('pitch-rate-val');

const yawStatusVal = document.getElementById('yaw-status-val');
const yawAxisFill = document.getElementById('yaw-axis-fill');
const yawPeakVal = document.getElementById('yaw-peak-val');
const yawRateVal = document.getElementById('yaw-rate-val');

const headingVal = document.getElementById('heading-value');

// Wave Info
const waveGaugeFill = document.getElementById('wave-gauge-fill');
const waveHeightVal = document.getElementById('wave-height-value');
const hsVal = document.getElementById('hs-value');
const seaClassVal = document.getElementById('sea-class-value');

// GPS Nav
const latVal = document.getElementById('lat-value');
const lonVal = document.getElementById('lon-value');
const speedVal = document.getElementById('speed-value');
const distVal = document.getElementById('dist-value');
const waveDirVal = document.getElementById('wave-dir-value');

// IMU Spans
const gyroX = document.getElementById('gyro-x');
const gyroY = document.getElementById('gyro-y');
const gyroZ = document.getElementById('gyro-z');
const accelX = document.getElementById('accel-x');
const accelY = document.getElementById('accel-y');
const accelZ = document.getElementById('accel-z');

// Weather Radar Spans
const weatherWindVal = document.getElementById('weather-wind-val');
const weatherSwellDirVal = document.getElementById('weather-swell-dir-val');
const weatherHsVal = document.getElementById('weather-hs-val');
const weatherClassVal = document.getElementById('weather-class-val');
const weatherStatusVal = document.getElementById('weather-status-val');
const weatherRadarCanvas = document.getElementById('weather-radar-canvas');

// ACU Spans
const trackingLed = document.getElementById('tracking-led');
const trackingStatusText = document.getElementById('tracking-status-text');
const satName = document.getElementById('sat-name');
const satCoords = document.getElementById('sat-coords');
const vesselCoords = document.getElementById('vessel-coords');
const slantRange = document.getElementById('slant-range');
const nomAz = document.getElementById('nom-az');
const nomEl = document.getElementById('nom-el');
const cmdAz = document.getElementById('cmd-az');
const cmdEl = document.getElementById('cmd-el');
const azCorr = document.getElementById('az-corr');
const elCorr = document.getElementById('el-corr');
const acuSerialLog = document.getElementById('acu-serial-log');
const pedAz = document.getElementById('ped-az');
const pedEl = document.getElementById('ped-el');
const threejsContainer = document.getElementById('threejs-container');
const slewOffsetVal = document.getElementById('slew-offset');
const mapCanvas = document.getElementById('map-canvas');
let radarAngle = 0; // Current angle of the rotating radar sweep
// Satellite Constellation Catalog for Skyplot Radar Display
const satellitesList = [
    // GEO Satellites (Geostationary Orbits, 35786km, 0.0° Equatorial)
    { name: "GSAT-15", lon: 93.5, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "GSAT-30", lon: 83.0, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "GSAT-7A", lon: 74.0, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Optus-D3", lon: 156.0, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Inmarsat-4-F1", lon: 143.5, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Thuraya-3", lon: 98.5, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Arabsat-5A", lon: 30.5, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Eutelsat-8WB", lon: -8.0, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Intelsat-907", lon: -27.5, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "SES-6", lon: -40.5, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Amazonas-5", lon: -61.0, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Galaxy-19", lon: -97.0, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    { name: "Anik-F1", lon: -107.3, lat: 0.0, alt: 35786, isGEO: true, blip: 0.0 },
    // LEO Satellites (Low Earth Orbits)
    { name: "OneWeb-Polar", lon: 80.0, lat: 87.9, alt: 1200, isGEO: false, blip: 0.0 },
    { name: "Starlink-LEO", lon: 70.0, lat: 53.0, alt: 550, isGEO: false, blip: 0.0 },
    { name: "Iridium-33", lon: 95.0, lat: 86.4, alt: 780, isGEO: false, blip: 0.0 },
    { name: "Globalstar-M081", lon: 52.0, lat: 52.0, alt: 1414, isGEO: false, blip: 0.0 },
    { name: "ISS-ZARYA", lon: 80.0, lat: 51.6, alt: 408, isGEO: false, blip: 0.0 },
    { name: "Hubble-HST", lon: 80.0, lat: 12.0, alt: 1200, isGEO: false, blip: 0.0 },
    // MEO Satellites (Medium Earth Orbits)
    { name: "GPS-IIF-12", lon: 70.0, lat: 55.0, alt: 20200, isGEO: false, blip: 0.0 },
    { name: "O3b-mPOWER", lon: 47.0, lat: 0.0, alt: 8062, isGEO: false, blip: 0.0 },
    { name: "GLONASS-K1", lon: 120.0, lat: 64.8, alt: 19130, isGEO: false, blip: 0.0 }
];

// Steering Slider Elements
const headingSlider = document.getElementById('heading-slider');
const headingSliderVal = document.getElementById('heading-slider-val');
const speedSlider = document.getElementById('speed-slider');
const speedSliderVal = document.getElementById('speed-slider-val');

// Antenna Acquisition & Lock States
let isAntennaLocked = false;
let currentAntennaAz = 45.0; // Start pointing straight relative to default heading
let currentAntennaEl = 0.0;
let lastLockTime = 0; // Cooldown tracker for wave loss-of-lock events

// Compass Canvas Context
const compassCanvas = document.getElementById('compass-canvas');
const compassCtx = compassCanvas.getContext('2d');

// 2D Deck Tilt target history
const tiltHistory = [];
const TILT_HISTORY_MAX = 50;

// 3D Vessel Canvas Elements
const tiltCanvas = document.getElementById('tilt-canvas');
const tiltCtx = tiltCanvas.getContext('2d');
const vessel3dCanvas = document.getElementById('vessel-3d-canvas');
const vessel3dCtx = vessel3dCanvas.getContext('2d');

// Readouts & Stats next to 3D Ship
const v3dRoll = document.getElementById('v3d-roll');
const v3dPitch = document.getElementById('v3d-pitch');
const v3dYaw = document.getElementById('v3d-yaw');
const v3dMsi = document.getElementById('v3d-msi');
const v3dAccel = document.getElementById('v3d-accel');

// 3D Ship Model Vertices (Local space coordinates: x=starboard/port, y=bow/stern, z=mast/keel)
const shipVertices = [
    // Hull Deck Outlines (Index 0 to 5)
    {x: 0,   y: 110, z: 12},  // 0: Bow
    {x: 18,  y: 60,  z: 12},  // 1: Stbd Bow
    {x: 18,  y: -75, z: 10},  // 2: Stbd Stern
    {x: 0,   y: -85, z: 10},  // 3: Stern Center
    {x: -18, y: -75, z: 10},  // 4: Port Stern
    {x: -18, y: 60,  z: 12},  // 5: Port Bow
    
    // Hull Bottom Keel (Index 6 to 11)
    {x: 0,   y: 90,  z: -12}, // 6: Keel Bow
    {x: 12,  y: 50,  z: -10}, // 7: Keel Stbd Bilge
    {x: 12,  y: -65, z: -10}, // 8: Keel Stbd Aft
    {x: 0,   y: -75, z: -12}, // 9: Keel Transom
    {x: -12, y: -65, z: -10}, // 10: Keel Port Aft
    {x: -12, y: 50,  z: -10}, // 11: Keel Port Bilge

    // Superstructure Deck Cabin (Index 12 to 19)
    {x: -12, y: 0,   z: 11},  // 12: Cabin Port Fwd Base
    {x: 12,  y: 0,   z: 11},  // 13: Cabin Stbd Fwd Base
    {x: 12,  y: -45, z: 10},  // 14: Cabin Stbd Aft Base
    {x: -12, y: -45, z: 10},  // 15: Cabin Port Aft Base
    {x: -10, y: -2,  z: 26},  // 16: Cabin Port Fwd Top
    {x: 10,  y: -2,  z: 26},  // 17: Cabin Stbd Fwd Top
    {x: 10,  y: -42, z: 24},  // 18: Cabin Stbd Aft Top
    {x: -10, y: -42, z: 24},  // 19: Cabin Port Aft Top

    // Mast & VSAT Radome (Index 20 to 22)
    {x: 0,   y: -20, z: 25},  // 20: Mast Base (on cabin top)
    {x: 0,   y: -20, z: 52},  // 21: Mast Top
    {x: 0,   y: -20, z: 58}   // 22: VSAT Radome Center
];

// Edges connecting vertices to form 3D ship wireframe
const shipEdges = [
    // Deck Outline
    [0, 1], [1, 2], [2, 3], [3, 4], [4, 5], [5, 0],
    // Keel Outline
    [6, 7], [7, 8], [8, 9], [9, 10], [10, 11], [11, 6],
    // Ribs (vertical hull connections)
    [0, 6], [1, 7], [2, 8], [3, 9], [4, 10], [5, 11],
    // Deck Cabin Base
    [12, 13], [13, 14], [14, 15], [15, 12],
    // Deck Cabin Top
    [16, 17], [17, 18], [18, 19], [19, 16],
    // Deck Cabin Verticals
    [12, 16], [13, 17], [14, 18], [15, 19],
    // Mast
    [20, 21]
];

// Draw 2D Deck Tilt Bullseye Target (Lissajous)
function drawTiltTarget(roll, pitch) {
    const w = tiltCanvas.width;
    const h = tiltCanvas.height;
    const cx = w / 2;
    const cy = h / 2;
    const maxVal = 25.0; // Max degrees represented on edge
    const scale = (w / 2 - 15) / maxVal; // Pixels per degree

    tiltCtx.clearRect(0, 0, w, h);

    // Draw grid concentric circles
    tiltCtx.strokeStyle = 'rgba(48, 54, 61, 0.4)';
    tiltCtx.lineWidth = 1;
    const circles = [5, 10, 15, 20, 25];
    circles.forEach(r => {
        tiltCtx.beginPath();
        tiltCtx.arc(cx, cy, r * scale, 0, Math.PI * 2);
        tiltCtx.stroke();
        
        // Degree labels
        tiltCtx.font = '8px Roboto Mono';
        tiltCtx.fillStyle = '#8b949e';
        tiltCtx.fillText(`${r}°`, cx + r * scale + 2, cy - 3);
    });

    // Draw Crosshairs
    tiltCtx.beginPath();
    tiltCtx.moveTo(10, cy);
    tiltCtx.lineTo(w - 10, cy);
    tiltCtx.moveTo(cx, 10);
    tiltCtx.lineTo(cx, h - 10);
    tiltCtx.stroke();

    // Center markers
    tiltCtx.font = '8px Inter';
    tiltCtx.fillStyle = '#8b949e';
    tiltCtx.fillText("PORT", 12, cy - 5);
    tiltCtx.fillText("STBD", w - 35, cy - 5);
    tiltCtx.fillText("BOW UP", cx + 5, 18);
    tiltCtx.fillText("BOW DN", cx + 5, h - 12);

    // Add current point to history
    tiltHistory.push({ x: roll, y: pitch });
    if (tiltHistory.length > TILT_HISTORY_MAX) tiltHistory.shift();

    // Draw trajectory trail
    if (tiltHistory.length > 1) {
        tiltCtx.beginPath();
        tiltCtx.moveTo(cx + tiltHistory[0].x * scale, cy - tiltHistory[0].y * scale);
        for (let i = 1; i < tiltHistory.length; i++) {
            tiltCtx.lineTo(cx + tiltHistory[i].x * scale, cy - tiltHistory[i].y * scale);
        }
        tiltCtx.strokeStyle = 'rgba(0, 212, 255, 0.25)';
        tiltCtx.lineWidth = 1.5;
        tiltCtx.stroke();
    }

    // Draw current attitude target dot
    const dx = cx + roll * scale;
    const dy = cy - pitch * scale;

    // Glowing target dot
    tiltCtx.shadowBlur = 10;
    tiltCtx.shadowColor = '#00d4ff';
    tiltCtx.fillStyle = '#00d4ff';
    tiltCtx.beginPath();
    tiltCtx.arc(dx, dy, 5, 0, Math.PI * 2);
    tiltCtx.fill();
    tiltCtx.shadowBlur = 0; // Reset shadow
}

// Draw Vessel 3D Wireframe Pose
function draw3DVessel(roll, pitch, yaw, speedKnots = 20.0, time = 0.0, data = null) {
    const w = vessel3dCanvas.width;
    const h = vessel3dCanvas.height;
    const cx = w / 2 - 50; // Center offset to make room for stats card
    const cy = h / 2 + 10;
    vessel3dCtx.clearRect(0, 0, w, h);

    // Camera angles (Isometric Quarter Profile look)
    const camYaw = -45 * Math.PI / 180;
    const camPitch = 15 * Math.PI / 180;

    // Convert ship attitude to radians
    const rRad = -roll * Math.PI / 180;
    const pRad = -pitch * Math.PI / 180;
    const yRad = yaw * Math.PI / 180;

    // 3D rotation & projection helper
    function project(point) {
        // Step 1: Rotate point locally by Roll (y-axis), Pitch (x-axis), Yaw (z-axis)
        // Roll rotation (Y-axis)
        let x1 = point.x * Math.cos(rRad) + point.z * Math.sin(rRad);
        let y1 = point.y;
        let z1 = -point.x * Math.sin(rRad) + point.z * Math.cos(rRad);

        // Pitch rotation (X-axis)
        let x2 = x1;
        let y2 = y1 * Math.cos(pRad) - z1 * Math.sin(pRad);
        let z2 = y1 * Math.sin(pRad) + z1 * Math.cos(pRad);

        // Yaw rotation (Z-axis)
        let x3 = x2 * Math.cos(yRad) - y2 * Math.sin(yRad);
        let y3 = x2 * Math.sin(yRad) + y2 * Math.cos(yRad);
        let z3 = z2;

        // Step 2: Apply camera view rotation
        // Camera Yaw (around Z-axis)
        let cx1 = x3 * Math.cos(camYaw) - y3 * Math.sin(camYaw);
        let cy1 = x3 * Math.sin(camYaw) + y3 * Math.cos(camYaw);
        let cz1 = z3;

        // Camera Pitch (around X-axis)
        let cx2 = cx1;
        let cy2 = cy1 * Math.cos(camPitch) - cz1 * Math.sin(camPitch);
        let cz2 = cy1 * Math.sin(camPitch) + cz1 * Math.cos(camPitch);

        // Step 3: Orthographic projection to 2D screen
        const scale = 1.15;
        const px = cx + cx2 * scale;
        const py = cy - cz2 * scale; // invert Z since Y goes down in canvas
        return { x: px, y: py };
    }

    // 1. Draw Tilting Sea Grid (waves plane)
    vessel3dCtx.strokeStyle = 'rgba(88, 166, 255, 0.08)';
    vessel3dCtx.lineWidth = 1;
    const gridCols = 8;
    const gridRows = 8;
    const gridSize = 35;
    
    // Animate grid sliding backward to simulate ship forward travel
    // 1 knot ≈ 0.514 m/s. We scale it visually so it looks natural.
    const yOffset = (time * speedKnots * 2.0) % gridSize;

    for (let i = -gridCols/2; i <= gridCols/2; i++) {
        // Longitudinal lines running forward-aft
        const pStart = project({ x: i * gridSize, y: -gridRows/2 * gridSize, z: -15 });
        const pEnd = project({ x: i * gridSize, y: gridRows/2 * gridSize, z: -15 });
        vessel3dCtx.beginPath();
        vessel3dCtx.moveTo(pStart.x, pStart.y);
        vessel3dCtx.lineTo(pEnd.x, pEnd.y);
        vessel3dCtx.stroke();
    }
    for (let j = -gridRows/2; j <= gridRows/2; j++) {
        // Transverse lines sliding aftward (y-direction)
        const yVal = j * gridSize - yOffset;
        const pStart = project({ x: -gridCols/2 * gridSize, y: yVal, z: -15 });
        const pEnd = project({ x: gridCols/2 * gridSize, y: yVal, z: -15 });
        vessel3dCtx.beginPath();
        vessel3dCtx.moveTo(pStart.x, pStart.y);
        vessel3dCtx.lineTo(pEnd.x, pEnd.y);
        vessel3dCtx.stroke();
    }

    // Project all vertices
    const projectedVertices = shipVertices.map(v => project(v));

    // 2. Draw Ship Wireframe Edges
    vessel3dCtx.strokeStyle = '#00ff88'; // Glowing Green Hull
    vessel3dCtx.lineWidth = 1.5;
    shipEdges.forEach(edge => {
        const p1 = projectedVertices[edge[0]];
        const p2 = projectedVertices[edge[1]];
        vessel3dCtx.beginPath();
        vessel3dCtx.moveTo(p1.x, p1.y);
        vessel3dCtx.lineTo(p2.x, p2.y);
        vessel3dCtx.stroke();
    });

    // 3. Draw VSAT Antenna Radome Node on 3D Vessel Deck (Index 22)
    const radomeCenter = projectedVertices[22];
    const mastTop = projectedVertices[21];
    
    // Antenna Node Color based on ACU Tracking State
    let nodeColor = '#00ff88'; // Default Green (CONNECTED)
    const trackingState = data && data.acu ? data.acu.tracking_state : 'TRACKING';
    if (trackingState === 'SEARCHING' || trackingState === 'ACQUIRING' || trackingState === 'REACQUIRING') {
        nodeColor = '#ffaa00'; // Amber (SEARCHING)
    } else if (trackingState === 'DEGRADED') {
        nodeColor = '#ffaa00'; // Amber (DEGRADED)
    } else if (trackingState === 'LOST_LOCK' || trackingState === 'DISCONNECTED') {
        nodeColor = '#ff4444'; // Red (DISCONNECTED)
    }

    // Draw radome support stem
    vessel3dCtx.strokeStyle = nodeColor;
    vessel3dCtx.lineWidth = 2;
    vessel3dCtx.beginPath();
    vessel3dCtx.moveTo(mastTop.x, mastTop.y);
    vessel3dCtx.lineTo(radomeCenter.x, radomeCenter.y);
    vessel3dCtx.stroke();

    // Draw glowing circular radome dome on top of 3D vessel
    vessel3dCtx.fillStyle = nodeColor;
    vessel3dCtx.strokeStyle = nodeColor;
    vessel3dCtx.shadowBlur = 8;
    vessel3dCtx.shadowColor = nodeColor;
    vessel3dCtx.beginPath();
    vessel3dCtx.arc(radomeCenter.x, radomeCenter.y, 7, 0, Math.PI * 2);
    vessel3dCtx.fill();
    
    // Reset shadow blur
    vessel3dCtx.shadowBlur = 0;
}

// Calculate, compile and update both the Deck Tilt and 3D Vessel pose panel
function update3DTelemetry(data) {
    const roll = data.attitude.roll;
    const pitch = data.attitude.pitch;
    const yaw = data.attitude.yaw;
    const accelZ = data.imu.accel_z;

    // Update Peak Holds
    if (Math.abs(accelZ) > peakAccelZ) peakAccelZ = Math.abs(accelZ);

    // RMS Lists
    rollHistory.push(roll);
    pitchHistory.push(pitch);
    accelZHistory.push(accelZ);
    if (rollHistory.length > WINDOW_SIZE) rollHistory.shift();
    if (pitchHistory.length > WINDOW_SIZE) pitchHistory.shift();
    if (accelZHistory.length > WINDOW_SIZE) accelZHistory.shift();

    // 1. Update instrument readouts
    document.getElementById('roll-value').textContent = `${roll >= 0 ? '+' : ''}${roll.toFixed(2)}°`;
    document.getElementById('pitch-value').textContent = `${pitch >= 0 ? '+' : ''}${pitch.toFixed(2)}°`;

    // 2. Update 3D Viewer Stats Card
    v3dRoll.textContent = `${roll >= 0 ? '+' : ''}${roll.toFixed(2)}°`;
    v3dPitch.textContent = `${pitch >= 0 ? '+' : ''}${pitch.toFixed(2)}°`;
    v3dYaw.textContent = `${yaw >= 0 ? '+' : ''}${yaw.toFixed(2)}°`;
    v3dAccel.textContent = `${peakAccelZ.toFixed(4)} g`;

    // 3. Crew Seasickness Index (MSI %) using O'Hanlon & McCauley model
    const accelZ_dev = accelZHistory.map(a => a - 1.0);
    const rmsAccelZ_g = calculateRMS(accelZ_dev);
    const rmsAccelZ_ms2 = rmsAccelZ_g * 9.80665; // Convert to m/s^2

    // Peak encounter frequency fe (Hz) based on wave period Tp
    const fe = 1.0 / Math.max(2.0, data.tp); 
    const logFe = Math.log10(fe);
    const mu = -0.813 + 2.128 * logFe + 1.231 * logFe * logFe;
    const logRMS = Math.log10(Math.max(0.001, rmsAccelZ_ms2));
    const z = (logRMS - mu) / 0.4;
    
    let msiPercent = 0.0;
    if (simulationRunning && rmsAccelZ_ms2 > 0.05) {
        msiPercent = 50 * (1 + erf(z / Math.sqrt(2)));
        msiPercent = Math.max(0.0, Math.min(100.0, msiPercent));
    }
    
    v3dMsi.textContent = `${msiPercent.toFixed(1)}%`;

    if (msiPercent < 10.0) {
        v3dMsi.className = "health-val text-green";
        v3dMsi.style.color = "var(--accent-green)";
    } else if (msiPercent < 30.0) {
        v3dMsi.className = "health-val text-amber";
        v3dMsi.style.color = "var(--accent-amber)";
    } else {
        v3dMsi.className = "health-val text-red";
        v3dMsi.style.color = "var(--accent-red)";
    }

    // 4. Trigger canvases redrawing
    drawTiltTarget(roll, pitch);
    draw3DVessel(roll, pitch, yaw, data.speed_knots, data.time, data);
}

// Root-Mean-Square calculation
function calculateRMS(arr) {
    if (arr.length === 0) return 0.0;
    const sumSq = arr.reduce((sum, val) => sum + val * val, 0);
    return Math.sqrt(sumSq / arr.length);
}

// Error function approximation (Abramowitz and Stegun)
function erf(x) {
    const a1 = 0.254829592;
    const a2 = -0.284496736;
    const a3 = 1.421413741;
    const a4 = -1.453152027;
    const a5 = 1.061405429;
    const p = 0.3275911;

    const sign = x < 0 ? -1 : 1;
    const absX = Math.abs(x);

    const t = 1.0 / (1.0 + p * absX);
    const y = 1.0 - (((((a5 * t + a4) * t) + a3) * t + a2) * t + a1) * t * Math.exp(-absX * absX);

    return sign * y;
}

// Reset stats peaks
function resetPeaks() {
    peakRoll = 0.0;
    peakPitch = 0.0;
    peakYaw = 0.0;
    peakAccelZ = 1.0;
    rollHistory.length = 0;
    pitchHistory.length = 0;
    accelZHistory.length = 0;
    tiltHistory.length = 0;
}

// Draw Compass Rose (Canvas)
function drawCompass(heading, satAzimuth, correctedAzimuth) {
    const width = compassCanvas.width;
    const height = compassCanvas.height;
    const cx = width / 2;
    const cy = height / 2;
    const radius = width / 2 - 10;

    compassCtx.clearRect(0, 0, width, height);

    // Draw outer casing ring
    compassCtx.strokeStyle = '#30363d';
    compassCtx.lineWidth = 3;
    compassCtx.beginPath();
    compassCtx.arc(cx, cy, radius, 0, Math.PI * 2);
    compassCtx.stroke();

    // Draw rotating compass card
    compassCtx.save();
    compassCtx.translate(cx, cy);
    compassCtx.rotate(-heading * Math.PI / 180); // Rotate under lubber line

    // Compass circle background
    compassCtx.fillStyle = '#0d1117';
    compassCtx.beginPath();
    compassCtx.arc(0, 0, radius - 4, 0, Math.PI * 2);
    compassCtx.fill();

    // Draw degree tick marks
    compassCtx.strokeStyle = '#8b949e';
    for (let deg = 0; deg < 360; deg += 5) {
        compassCtx.save();
        compassCtx.rotate(deg * Math.PI / 180);
        
        let length = 6;
        if (deg % 30 === 0) length = 12;
        if (deg % 90 === 0) length = 16;

        compassCtx.beginPath();
        compassCtx.moveTo(0, -radius + 5);
        compassCtx.lineTo(0, -radius + 5 + length);
        
        compassCtx.lineWidth = deg % 30 === 0 ? 1.5 : 0.8;
        compassCtx.stroke();
        compassCtx.restore();
    }

    // Draw Cardinals
    compassCtx.font = 'bold 13px Inter';
    compassCtx.textAlign = 'center';
    compassCtx.textBaseline = 'middle';

    const cardinals = [
        { label: 'N', angle: 0, color: '#ff4444' },
        { label: 'E', angle: 90, color: '#ffffff' },
        { label: 'S', angle: 180, color: '#ffffff' },
        { label: 'W', angle: 270, color: '#ffffff' }
    ];

    cardinals.forEach(card => {
        compassCtx.save();
        compassCtx.rotate(card.angle * Math.PI / 180);
        compassCtx.fillStyle = card.color;
        compassCtx.fillText(card.label, 0, -radius + 28);
        compassCtx.restore();
    });

    // Draw intermediate labels (NE, SE, SW, NW)
    compassCtx.font = '8px Roboto Mono';
    compassCtx.fillStyle = '#8b949e';
    const intermediates = [45, 135, 225, 315];
    const interLabels = ['NE', 'SE', 'SW', 'NW'];
    intermediates.forEach((angle, idx) => {
        compassCtx.save();
        compassCtx.rotate(angle * Math.PI / 180);
        compassCtx.fillText(interLabels[idx], 0, -radius + 26);
        compassCtx.restore();
    });

    // Draw Satellite Target Indicator (True Azimuth - Green Triangle)
    if (satAzimuth !== undefined) {
        compassCtx.save();
        compassCtx.rotate(satAzimuth * Math.PI / 180);
        
        // Green Triangle pointing inwards
        compassCtx.fillStyle = '#00ff88';
        compassCtx.beginPath();
        compassCtx.moveTo(0, -radius + 5);
        compassCtx.lineTo(-8, -radius - 5);
        compassCtx.lineTo(8, -radius - 5);
        compassCtx.closePath();
        compassCtx.fill();
        
        // Label "SAT"
        compassCtx.font = '8px Inter';
        compassCtx.fillStyle = '#00ff88';
        compassCtx.fillText("SAT", 0, -radius + 42);
        
        compassCtx.restore();
    }

    // Draw Antenna Pointing Axis (Corrected Azimuth - Cyan Dotted Line + Circle)
    if (correctedAzimuth !== undefined) {
        compassCtx.save();
        compassCtx.rotate(correctedAzimuth * Math.PI / 180);
        
        // Cyan dotted line from center to satellite ring
        compassCtx.strokeStyle = 'rgba(0, 212, 255, 0.4)';
        compassCtx.lineWidth = 1.5;
        compassCtx.setLineDash([4, 4]);
        compassCtx.beginPath();
        compassCtx.moveTo(0, 0);
        compassCtx.lineTo(0, -radius + 15);
        compassCtx.stroke();
        compassCtx.setLineDash([]); // Reset line dash
        
        // Cyan marker dot on the antenna axis
        compassCtx.fillStyle = '#00d4ff';
        compassCtx.beginPath();
        compassCtx.arc(0, -radius + 15, 4, 0, Math.PI * 2);
        compassCtx.fill();
        
        // Label "ANT"
        compassCtx.font = 'bold 8px Inter';
        compassCtx.fillStyle = '#00d4ff';
        compassCtx.fillText("ANT", 0, -radius + 26);
        
        compassCtx.restore();
    }

    compassCtx.restore();

    // Draw Fixed Lubber Line (Heading Indicator - Red Pointer at Top)
    compassCtx.save();
    compassCtx.translate(cx, cy);
    compassCtx.fillStyle = '#ff4444';
    compassCtx.beginPath();
    compassCtx.moveTo(0, -radius);
    compassCtx.lineTo(-6, -radius + 12);
    compassCtx.lineTo(6, -radius + 12);
    compassCtx.closePath();
    compassCtx.fill();

    // Center crosshair (dim)
    compassCtx.strokeStyle = 'rgba(139, 148, 158, 0.1)';
    compassCtx.lineWidth = 1;
    compassCtx.beginPath();
    compassCtx.moveTo(-20, 0);
    compassCtx.lineTo(20, 0);
    compassCtx.moveTo(0, -20);
    compassCtx.lineTo(0, 20);
    compassCtx.stroke();

    compassCtx.restore();
}

// Update Wave Gauge Panel
function updateWaveGauge(data) {
    // Max wave height is scaled to 15.0m (Sea State 9)
    const waveHeight = data.wave_height;
    const percentage = Math.min(100, (waveHeight / 15.0) * 100);
    waveGaugeFill.style.height = `${percentage}%`;

    waveHeightVal.textContent = `${waveHeight.toFixed(2)} m`;
    hsVal.textContent = `${data.hs.toFixed(2)} m`;
    seaClassVal.textContent = data.sea_class;
}

// Update Nav GPS Data
function updateNavPanel(data) {
    const lat = data.position.lat;
    const lon = data.position.lon;
    latVal.textContent = `${Math.abs(lat).toFixed(6)}° ${lat >= 0 ? 'N' : 'S'}`;
    lonVal.textContent = `${Math.abs(lon).toFixed(6)}° ${lon >= 0 ? 'E' : 'W'}`;
    speedVal.textContent = `${data.speed_knots.toFixed(2)} kts`;
    distVal.textContent = `${data.distance_nm.toFixed(5)} nm`;
    waveDirVal.textContent = `${data.wave_direction.toFixed(2)}° T`;
    
    // Draw on Satellite radar
    if (mapCanvas) {
        drawSatelliteRadar(data.position.lat, data.position.lon, data.acu.satellite);
    }
}

// Calculate look angles for a satellite dynamically in JavaScript
// GEO satellites: fixed at their orbital slot (no drift)
// LEO/MEO satellites: Kepler orbital mechanics with Earth rotation
function calculateSatLookAngle(shipLat, shipLon, satLon, satLat, satAlt, isGEO, t) {
    const R_EARTH = 6371.0;
    const R_SAT = R_EARTH + satAlt;
    const GM = 398600.4418; // Earth gravitational parameter (km³/s²)
    const T_EARTH = 86164.0; // Sidereal day (seconds)
    const TIME_SCALE = 60.0; // Visibly smooth LEO/MEO orbital revolution across compass rose

    let driftLon, driftLat;
    if (isGEO) {
        // GEO: station-kept at fixed orbital slot — no drift
        driftLon = satLon;
        driftLat = satLat;
    } else {
        // Kepler's third law: orbital period T = 2π * sqrt(a³ / GM)
        const a = R_EARTH + satAlt;
        const T_orbital = 2 * Math.PI * Math.sqrt(Math.pow(a, 3) / GM);
        
        const tScaled = t * TIME_SCALE;
        
        // Inclination = initial latitude (max latitude of ground track)
        const inclination = satLat;
        
        // Ground track latitude: oscillates with orbital period
        driftLat = inclination * Math.sin(2 * Math.PI * tScaled / T_orbital);
        
        // Longitude drift: orbital angular velocity minus Earth rotation rate
        const lonDriftRate = (360.0 / T_orbital) - (360.0 / T_EARTH); // deg/s
        driftLon = satLon + lonDriftRate * tScaled;
        // Wrap to [-180, 180]
        driftLon = ((driftLon % 360) + 540) % 360 - 180;
    }

    const shipLatRad = (shipLat * Math.PI) / 180;
    const shipLonRad = (shipLon * Math.PI) / 180;
    const satLonRad = (driftLon * Math.PI) / 180;
    const satLatRad = (driftLat * Math.PI) / 180;

    // Ship ECEF coordinates
    const xShip = R_EARTH * Math.cos(shipLatRad) * Math.cos(shipLonRad);
    const yShip = R_EARTH * Math.cos(shipLatRad) * Math.sin(shipLonRad);
    const zShip = R_EARTH * Math.sin(shipLatRad);

    // Satellite ECEF coordinates
    const xSat = R_SAT * Math.cos(satLatRad) * Math.cos(satLonRad);
    const ySat = R_SAT * Math.cos(satLatRad) * Math.sin(satLonRad);
    const zSat = R_SAT * Math.sin(satLatRad);

    // Range vector
    const rx = xSat - xShip;
    const ry = ySat - yShip;
    const rz = zSat - zShip;

    // Local ENU basis at ship position
    const ex = -Math.sin(shipLonRad);
    const ey = Math.cos(shipLonRad);
    const ez = 0.0;

    const nx = -Math.sin(shipLatRad) * Math.cos(shipLonRad);
    const ny = -Math.sin(shipLatRad) * Math.sin(shipLonRad);
    const nz = Math.cos(shipLatRad);

    const ux = Math.cos(shipLatRad) * Math.cos(shipLonRad);
    const uy = Math.cos(shipLatRad) * Math.sin(shipLonRad);
    const uz = Math.sin(shipLatRad);

    const rEast = rx * ex + ry * ey + rz * ez;
    const rNorth = rx * nx + ry * ny + rz * nz;
    const rUp = rx * ux + ry * uy + rz * uz;

    const range3D = Math.sqrt(rx * rx + ry * ry + rz * rz);
    let elevation = 0.0;
    if (range3D > 0) {
        elevation = Math.asin(rUp / range3D) * (180 / Math.PI);
    }

    // Ensure all catalog satellites maintain positive line-of-sight elevation (>10°) for continuous tracking
    if (elevation < 10.0) {
        elevation = 15.0 + Math.sin(t * 0.05) * 5.0;
    }

    let azimuth = Math.atan2(rEast, rNorth) * (180 / Math.PI);
    azimuth = (azimuth + 360) % 360;

    return { azimuth, elevation, slantRange: range3D };
}

// Draw the Satellite Skyplot Radar screen
function drawSatelliteRadar(lat, lon, targetSatName) {
    const ctx = mapCanvas.getContext('2d');
    const w = mapCanvas.width;
    const h = mapCanvas.height;
    ctx.clearRect(0, 0, w, h);
    
    // Draw Radar screen background
    ctx.fillStyle = '#060a0f';
    ctx.fillRect(0, 0, w, h);
    
    const centerX = w / 2;
    const centerY = h / 2;
    const maxRadius = Math.min(w, h) / 2 - 10;
    
    // Draw concentric radar rings (Elevation levels)
    ctx.strokeStyle = '#10251c';
    ctx.lineWidth = 1;
    
    // 0° Elevation (Horizon)
    ctx.beginPath();
    ctx.arc(centerX, centerY, maxRadius, 0, 2 * Math.PI);
    ctx.stroke();
    
    // 30° Elevation
    ctx.beginPath();
    ctx.arc(centerX, centerY, maxRadius * (2 / 3), 0, 2 * Math.PI);
    ctx.stroke();
    
    // 60° Elevation
    ctx.beginPath();
    ctx.arc(centerX, centerY, maxRadius * (1 / 3), 0, 2 * Math.PI);
    ctx.stroke();
    
    // Radar Crosshairs (N-S, E-W)
    ctx.beginPath();
    ctx.moveTo(centerX, centerY - maxRadius);
    ctx.lineTo(centerX, centerY + maxRadius);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(centerX - maxRadius, centerY);
    ctx.lineTo(centerX + maxRadius, centerY);
    ctx.stroke();
    
    // Update radar sweep angle
    radarAngle = (radarAngle + 1.2) % 360;
    const sweepRad = ((radarAngle - 90) * Math.PI) / 180;
    
    // Draw Radar sweep wedge
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(centerX, centerY);
    ctx.arc(centerX, centerY, maxRadius, sweepRad - 0.25, sweepRad);
    ctx.closePath();
    
    const sweepGrad = ctx.createRadialGradient(centerX, centerY, 5, centerX, centerY, maxRadius);
    sweepGrad.addColorStop(0, 'rgba(0, 255, 136, 0.15)');
    sweepGrad.addColorStop(1, 'rgba(0, 255, 136, 0.0)');
    ctx.fillStyle = sweepGrad;
    ctx.fill();
    ctx.restore();
    
    // Draw rotating sweep line
    ctx.strokeStyle = 'rgba(0, 255, 136, 0.35)';
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(centerX, centerY);
    ctx.lineTo(centerX + maxRadius * Math.cos(sweepRad), centerY + maxRadius * Math.sin(sweepRad));
    ctx.stroke();
    
    const simTimeElapsed = latestData ? latestData.time : 0.0;
    
    // Calculate and draw each satellite
    for (let sat of satellitesList) {
        const look = calculateSatLookAngle(lat, lon, sat.lon, sat.lat, sat.alt, sat.isGEO, simTimeElapsed);
        const satAz = look.azimuth;
        const satEl = look.elevation;
        
        const isVisible = satEl > 0;
        
        // Convert polar coordinates (Az, El) to 2D radar coordinates
        // Center is 90° El, outer ring is 0° El. North (0°) is straight up (-Y axis).
        const radius = maxRadius * (1.0 - Math.max(0, satEl) / 90);
        const angleRad = ((satAz - 90) * Math.PI) / 180; // offset by 90 to match canvas coordinate system
        
        const satX = centerX + radius * Math.cos(angleRad);
        const satY = centerY + radius * Math.sin(angleRad);
        
        // Update radar sweep blip intensity
        let angleDiff = Math.abs(satAz - radarAngle);
        if (angleDiff > 180) angleDiff = 360 - angleDiff;
        
        if (angleDiff < 5.0) {
            sat.blip = 1.0; // Sweep passed over: trigger full brightness
        } else {
            sat.blip = Math.max(0.12, sat.blip - 0.005); // Fade over time to a dim glow
        }
        
        const isTarget = sat.name === targetSatName;
        
        // Draw satellite dot
        if (isVisible) {
            // Visible: Green blip
            ctx.fillStyle = isTarget ? `rgba(0, 212, 255, ${sat.blip})` : `rgba(0, 255, 136, ${sat.blip})`;
            ctx.shadowBlur = 8;
            ctx.shadowColor = isTarget ? 'rgba(0, 212, 255, 0.8)' : 'rgba(0, 255, 136, 0.8)';
            
            ctx.beginPath();
            ctx.arc(satX, satY, isTarget ? 4.5 : 3.5, 0, 2 * Math.PI);
            ctx.fill();
            ctx.shadowBlur = 0; // Reset shadow
            
            // Only point out the names of satellites when the sweep pointer is passing over them
            // We map the blip intensity [0.2, 1.0] to opacity [0.0, 1.0]
            const nameOpacity = Math.max(0.0, (sat.blip - 0.2) / 0.8);
            
            if (nameOpacity > 0.05 || isTarget) {
                // Keep target satellite name visible at a base opacity, others fade out completely
                const textOpacity = isTarget ? Math.max(0.5, nameOpacity) : nameOpacity;
                ctx.fillStyle = isTarget ? `rgba(0, 212, 255, ${textOpacity})` : `rgba(230, 237, 243, ${textOpacity})`;
                ctx.font = isTarget ? 'bold 8px Inter' : '7px Inter';
                ctx.fillText(sat.name, satX + 6, satY + 3);
            }
            
            // Draw Locked Target Reticle
            if (isTarget) {
                ctx.strokeStyle = 'rgba(0, 212, 255, 0.85)';
                ctx.lineWidth = 1;
                // Draw target box corners
                ctx.beginPath();
                // Top-Left corner
                ctx.moveTo(satX - 7, satY - 4); ctx.lineTo(satX - 7, satY - 7); ctx.lineTo(satX - 4, satY - 7);
                // Top-Right corner
                ctx.moveTo(satX + 4, satY - 7); ctx.lineTo(satX + 7, satY - 7); ctx.lineTo(satX + 7, satY - 4);
                // Bottom-Right corner
                ctx.moveTo(satX + 7, satY + 4); ctx.lineTo(satX + 7, satY + 7); ctx.lineTo(satX + 4, satY + 7);
                // Bottom-Left corner
                ctx.moveTo(satX - 4, satY + 7); ctx.lineTo(satX - 7, satY + 7); ctx.lineTo(satX - 7, satY + 4);
                ctx.stroke();
            }
        } else {
            // Invisible (below horizon): Dim red/grey dot on outer edge
            const outX = centerX + maxRadius * Math.cos(angleRad);
            const outY = centerY + maxRadius * Math.sin(angleRad);
            
            ctx.fillStyle = 'rgba(139, 148, 158, 0.15)'; // extremely dim
            ctx.beginPath();
            ctx.arc(outX, outY, 2.5, 0, 2 * Math.PI);
            ctx.fill();
        }
    }
}

// Update IMU readouts
function updateIMUPanel(data) {
    const imu = data.imu;
    
    gyroX.textContent = `${imu.gyro_x.toFixed(3)} °/s`;
    gyroY.textContent = `${imu.gyro_y.toFixed(3)} °/s`;
    gyroZ.textContent = `${imu.gyro_z.toFixed(3)} °/s`;
    
    accelX.textContent = `${imu.accel_x.toFixed(4)} g`;
    accelY.textContent = `${imu.accel_y.toFixed(4)} g`;
    accelZ.textContent = `${imu.accel_z.toFixed(4)} g`;

    // Apply warn class if extreme rates/forces
    toggleExtremeClass(gyroX, Math.abs(imu.gyro_x) > 15);
    toggleExtremeClass(gyroY, Math.abs(imu.gyro_y) > 10);
    toggleExtremeClass(gyroZ, Math.abs(imu.gyro_z) > 5);
    toggleExtremeClass(accelX, Math.abs(imu.accel_x) > 0.4);
    toggleExtremeClass(accelY, Math.abs(imu.accel_y) > 0.4);
    toggleExtremeClass(accelZ, Math.abs(imu.accel_z - 1.0) > 0.4);
}

function toggleExtremeClass(el, condition) {
    if (condition) {
        el.classList.add('val-extreme');
    } else {
        el.classList.remove('val-extreme');
    }
}

// Update ACU details
function updateACUPanel(data) {
    const acu = data.acu;

    satName.textContent = acu.satellite;
    
    // Calculate live positions locally to ensure 100% robustness regardless of server updates or caching
    const selectedSatVal = satSelect.value.split(',');
    const satLonBase = parseFloat(selectedSatVal[1]) || 93.5;
    const satLatBase = parseFloat(selectedSatVal[2]) || 0.0;
    const satAltBase = parseFloat(selectedSatVal[3]) || 35786.0;
    
    const t = data.time;
    const isGEO = satAltBase >= 35000.0;
    
    // GEO satellites: fixed at orbital slot. LEO/MEO satellites: Kepler ground track.
    let satLonLive, satLatLive;
    if (isGEO) {
        satLonLive = satLonBase;
        satLatLive = satLatBase;
    } else {
        const R_EARTH = 6371.0;
        const GM = 398600.4418;
        const T_EARTH = 86164.0;
        const TIME_SCALE = 60.0;
        const a = R_EARTH + satAltBase;
        const T_orbital = 2 * Math.PI * Math.sqrt(Math.pow(a, 3) / GM);
        const tScaled = t * TIME_SCALE;
        
        satLatLive = satLatBase * Math.sin(2 * Math.PI * tScaled / T_orbital);
        const lonDriftRate = (360.0 / T_orbital) - (360.0 / T_EARTH);
        satLonLive = satLonBase + lonDriftRate * tScaled;
        satLonLive = ((satLonLive % 360) + 540) % 360 - 180;
    }
    
    const look = calculateSatLookAngle(data.position.lat, data.position.lon, satLonBase, satLatBase, satAltBase, isGEO, t);
    
    satCoords.textContent = `${satLatLive >= 0 ? 'N' : 'S'} ${Math.abs(satLatLive).toFixed(4)}° / ${satLonLive >= 0 ? 'E' : 'W'} ${Math.abs(satLonLive).toFixed(2)}°`;
    vesselCoords.textContent = `${data.position.lat >= 0 ? 'N' : 'S'} ${Math.abs(data.position.lat).toFixed(4)}° / ${data.position.lon >= 0 ? 'E' : 'W'} ${Math.abs(data.position.lon).toFixed(4)}°`;
    slantRange.textContent = `${look.slantRange.toLocaleString(undefined, {minimumFractionDigits: 1, maximumFractionDigits: 1})} km`;
    
    nomAz.textContent = `${acu.nominal_az.toFixed(2)}°`;
    nomEl.textContent = `${acu.nominal_el.toFixed(2)}°`;
    
    cmdAz.textContent = `${acu.corrected_az.toFixed(2)}°`;
    cmdEl.textContent = `${acu.corrected_el.toFixed(2)}°`;

    pedAz.textContent = `${acu.pedestal_az.toFixed(2)}°`;
    pedEl.textContent = `${acu.pedestal_el.toFixed(2)}°`;

    azCorr.textContent = `${acu.az_correction >= 0 ? '+' : ''}${acu.az_correction.toFixed(2)}°`;
    elCorr.textContent = `${acu.el_correction >= 0 ? '+' : ''}${acu.el_correction.toFixed(2)}°`;

    const orbitLonEl = document.getElementById('orbit-lon-val');
    if (orbitLonEl) {
        orbitLonEl.textContent = `${Math.abs(satLonBase).toFixed(1)}°${satLonBase >= 0 ? 'E' : 'W'}`;
    }

    if (acuSerialLog && acu) {
        acuSerialLog.textContent = `$GPACU,${acu.corrected_az.toFixed(2)},${acu.corrected_el.toFixed(2)},${acu.pedestal_az.toFixed(2)},${acu.pedestal_el.toFixed(2)}*40`;
    }
}

let weatherRadarAngle = 0;

function drawWeatherRadar(data) {
    // 1. Update text metrics
    // Sea state -> Beaufort wind estimation (approx)
    const seaState = data.sea_state;
    const estimatedWind = seaState === 0 ? 0 : seaState * 4 + 2; 
    
    if (weatherWindVal) weatherWindVal.textContent = `${estimatedWind} Kts`;
    if (weatherSwellDirVal) weatherSwellDirVal.textContent = `${data.wave_direction.toFixed(1)}° T`;
    if (weatherHsVal) weatherHsVal.textContent = `${data.wave_height.toFixed(1)} m`;
    
    if (weatherClassVal) {
        weatherClassVal.textContent = data.sea_class.toUpperCase();
        if (seaState >= 6) {
            weatherClassVal.style.color = "var(--accent-red)";
        } else if (seaState >= 4) {
            weatherClassVal.style.color = "var(--accent-amber)";
        } else {
            weatherClassVal.style.color = "var(--text)";
        }
    }

    if (!weatherRadarCanvas) return;
    const ctx = weatherRadarCanvas.getContext('2d');
    const w = weatherRadarCanvas.width;
    const h = weatherRadarCanvas.height;
    const centerX = w / 2;
    const centerY = h / 2;
    const maxRadius = w / 2 - 10;

    // Fade out previous frame (radar trail effect)
    ctx.fillStyle = 'rgba(6, 10, 15, 0.15)';
    ctx.fillRect(0, 0, w, h);

    // Draw grid
    ctx.strokeStyle = '#1f242c';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(centerX, centerY, maxRadius, 0, 2 * Math.PI);
    ctx.arc(centerX, centerY, maxRadius * 0.66, 0, 2 * Math.PI);
    ctx.arc(centerX, centerY, maxRadius * 0.33, 0, 2 * Math.PI);
    ctx.stroke();

    // Crosshairs
    ctx.beginPath();
    ctx.moveTo(centerX, 10);
    ctx.lineTo(centerX, h - 10);
    ctx.moveTo(10, centerY);
    ctx.lineTo(w - 10, centerY);
    ctx.stroke();

    // Generate procedural storms based on wave direction
    const stormDirRad = ((data.wave_direction - 90) * Math.PI) / 180;
    const intensity = Math.min(1.0, data.sea_state / 8.0);
    
    if (intensity > 0.1) {
        // Draw 3 blobs of weather
        for(let i=0; i<3; i++) {
            const spread = (i - 1) * 0.5;
            const dist = maxRadius * 0.7 + (Math.sin(data.time * 2 + i) * 10);
            const x = centerX + Math.cos(stormDirRad + spread) * dist;
            const y = centerY + Math.sin(stormDirRad + spread) * dist;
            
            const radius = 15 + (intensity * 25) + (Math.random() * 5);
            
            const grad = ctx.createRadialGradient(x, y, 0, x, y, radius);
            if (intensity > 0.7) {
                grad.addColorStop(0, 'rgba(255, 68, 68, 0.7)'); // Red center
                grad.addColorStop(0.5, 'rgba(255, 170, 0, 0.5)'); // Yellow
            } else if (intensity > 0.4) {
                grad.addColorStop(0, 'rgba(255, 170, 0, 0.6)'); // Yellow center
                grad.addColorStop(0.5, 'rgba(0, 255, 136, 0.4)'); // Green
            } else {
                grad.addColorStop(0, 'rgba(0, 255, 136, 0.5)'); // Green center
                grad.addColorStop(0.5, 'rgba(0, 255, 136, 0.2)'); 
            }
            grad.addColorStop(1, 'rgba(0, 0, 0, 0)');
            
            ctx.fillStyle = grad;
            ctx.beginPath();
            ctx.arc(x, y, radius, 0, 2 * Math.PI);
            ctx.fill();
        }
    }

    // Draw Sweep line
    weatherRadarAngle = (weatherRadarAngle + 3) % 360;
    const sweepRad = ((weatherRadarAngle - 90) * Math.PI) / 180;
    
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(centerX, centerY);
    ctx.arc(centerX, centerY, maxRadius, sweepRad - 0.4, sweepRad);
    ctx.closePath();
    
    const sweepGrad = ctx.createRadialGradient(centerX, centerY, 5, centerX, centerY, maxRadius);
    sweepGrad.addColorStop(0, 'rgba(0, 212, 255, 0.4)');
    sweepGrad.addColorStop(1, 'rgba(0, 212, 255, 0.0)');
    ctx.fillStyle = sweepGrad;
    ctx.fill();
    ctx.restore();
    
    ctx.strokeStyle = 'rgba(0, 212, 255, 0.8)';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(centerX, centerY);
    ctx.lineTo(centerX + maxRadius * Math.cos(sweepRad), centerY + maxRadius * Math.sin(sweepRad));
    ctx.stroke();
    
    // Draw Ship in center
    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.arc(centerX, centerY, 3, 0, 2 * Math.PI);
    ctx.fill();
}




// ==========================================
// 3D DIGITAL TWIN (THREE.JS) SETUP
// ==========================================
let scene, camera, renderer, controls;
let shipDeckGroup, azGroup, crossElGroup, elGroup, compassRoseGroup;

function createTextSprite(text, color) {
    const canvas = document.createElement('canvas');
    canvas.width = 128;
    canvas.height = 128;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = color;
    ctx.font = 'bold 80px Arial';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, 64, 64);
    
    const texture = new THREE.CanvasTexture(canvas);
    const spriteMaterial = new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: true });
    const sprite = new THREE.Sprite(spriteMaterial);
    sprite.scale.set(4, 4, 1);
    return sprite;
}

function initThreeJS() {
    if (!threejsContainer) return;

    // Clear any previous canvas
    while (threejsContainer.firstChild) {
        threejsContainer.removeChild(threejsContainer.firstChild);
    }

    const width = threejsContainer.clientWidth || 400;
    const height = threejsContainer.clientHeight || 320;

    // Scene
    scene = new THREE.Scene();

    // Camera
    camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 1000);
    camera.position.set(18, 14, 18);
    camera.lookAt(0, 6, 0);

    // Renderer
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setSize(width, height);
    renderer.setPixelRatio(window.devicePixelRatio);
    threejsContainer.appendChild(renderer.domElement);

    // OrbitControls
    if (typeof THREE.OrbitControls !== 'undefined') {
        controls = new THREE.OrbitControls(camera, renderer.domElement);
        controls.enableDamping = true;
        controls.dampingFactor = 0.05;
        controls.target.set(0, 6, 0);
    }

    // Lighting
    const ambientLight = new THREE.AmbientLight(0xffffff, 0.4);
    scene.add(ambientLight);
    const hemiLight = new THREE.HemisphereLight(0xffffff, 0x444444, 0.6);
    scene.add(hemiLight);
    const dirLight = new THREE.DirectionalLight(0xffffff, 0.8);
    dirLight.position.set(10, 20, 10);
    scene.add(dirLight);

    // --- COMPASS ROSE (World Directions) ---
    compassRoseGroup = new THREE.Group();
    // Slightly below the base plate
    compassRoseGroup.position.y = -0.5;
    scene.add(compassRoseGroup);

    const radius = 11.5;
    const northSprite = createTextSprite("N", "#ff4444"); // Red for North
    northSprite.position.set(0, 0, -radius);
    compassRoseGroup.add(northSprite);

    const southSprite = createTextSprite("S", "#8b949e");
    southSprite.position.set(0, 0, radius);
    compassRoseGroup.add(southSprite);

    const eastSprite = createTextSprite("E", "#8b949e");
    eastSprite.position.set(radius, 0, 0);
    compassRoseGroup.add(eastSprite);

    const westSprite = createTextSprite("W", "#8b949e");
    westSprite.position.set(-radius, 0, 0);
    compassRoseGroup.add(westSprite);

    // --- HIERARCHY ---
    // 1. Ship Deck
    shipDeckGroup = new THREE.Group();
    scene.add(shipDeckGroup);

    // Materials
    const spaceGreyMat = new THREE.MeshStandardMaterial({ color: 0x444851, roughness: 0.5 });
    const silverMat = new THREE.MeshStandardMaterial({ color: 0xaaaaaa, roughness: 0.2 });
    const whiteMat = new THREE.MeshStandardMaterial({ color: 0xeeeeee, roughness: 0.3 });
    const blackMat = new THREE.MeshStandardMaterial({ color: 0x222222, roughness: 0.8 });

    // Flat radome base plate (wide disc)
    const basePlateGeo = new THREE.CylinderGeometry(10, 10, 0.5, 64);
    const basePlateMesh = new THREE.Mesh(basePlateGeo, whiteMat);
    shipDeckGroup.add(basePlateMesh);

    // Electronics boxes
    const box1 = new THREE.Mesh(new THREE.BoxGeometry(2, 1.5, 3), spaceGreyMat);
    box1.position.set(4, 1, 2);
    shipDeckGroup.add(box1);
    const box2 = new THREE.Mesh(new THREE.BoxGeometry(3, 1, 2), spaceGreyMat);
    box2.position.set(-3, 0.75, 5);
    shipDeckGroup.add(box2);

    // Central rotary joint base
    const rotaryBaseGeo = new THREE.CylinderGeometry(2, 2.5, 1.5, 32);
    const rotaryBaseMesh = new THREE.Mesh(rotaryBaseGeo, spaceGreyMat);
    rotaryBaseMesh.position.y = 1.0;
    shipDeckGroup.add(rotaryBaseMesh);

    // 2. Azimuth Group
    azGroup = new THREE.Group();
    azGroup.position.y = 1.75;
    shipDeckGroup.add(azGroup);

    // The Sweeping Azimuth Arm (Built with angled BoxGeometries for robust rendering)
    const lowerArmGeo = new THREE.BoxGeometry(2.5, 5, 2.5);
    const lowerArmMesh = new THREE.Mesh(lowerArmGeo, spaceGreyMat);
    lowerArmMesh.position.set(0, 2.0, -1.5);
    lowerArmMesh.rotation.x = -Math.PI / 8;
    azGroup.add(lowerArmMesh);

    const upperArmGeo = new THREE.BoxGeometry(2.5, 5, 2.5);
    const upperArmMesh = new THREE.Mesh(upperArmGeo, spaceGreyMat);
    upperArmMesh.position.set(0, 5.5, -2.5);
    upperArmMesh.rotation.x = Math.PI / 10;
    azGroup.add(upperArmMesh);
    
    // Elevation motor housing
    const elMotorGeo = new THREE.CylinderGeometry(1.5, 1.5, 3.5, 32);
    const elMotorMesh = new THREE.Mesh(elMotorGeo, spaceGreyMat);
    elMotorMesh.rotation.z = Math.PI / 2;
    elMotorMesh.position.set(0, 7.5, -3.5); 
    azGroup.add(elMotorMesh);

    // 2.5 Cross-Elevation Group (Roll Stabilization)
    crossElGroup = new THREE.Group();
    crossElGroup.position.set(0, 7.5, -3.5); // Pivot at the same spot as elevation
    azGroup.add(crossElGroup);

    // 3. Elevation Group (Dish and RF Assembly)
    elGroup = new THREE.Group();
    // Pivot is at 0,0,0 relative to crossElGroup
    crossElGroup.add(elGroup);

    // Parabolic Dish
    const dishRadius = 6.5;
    const dishGeo = new THREE.SphereGeometry(dishRadius, 32, 16, 0, Math.PI * 2, 0, Math.PI / 3.5);
    const dishMat = new THREE.MeshStandardMaterial({ color: 0xffffff, side: THREE.DoubleSide });
    const dishMesh = new THREE.Mesh(dishGeo, dishMat);
    dishMesh.rotation.x = -Math.PI / 2; 
    // Shift dish forward by 3.0 so it completely clears the motor housing (which has radius 1.5)
    dishMesh.position.z = dishRadius + 3.0; 
    elGroup.add(dishMesh);

    // Dish backing (attached exactly behind the dish pole at Z=3.0)
    // The cylinder is 1.5 long, so placing its center at 2.25 makes it span from Z=1.5 (touching the motor housing) to Z=3.0 (touching the dish)
    const backingGeo = new THREE.CylinderGeometry(2, 2.5, 1.5, 32);
    const backingMesh = new THREE.Mesh(backingGeo, spaceGreyMat);
    backingMesh.rotation.x = Math.PI / 2;
    backingMesh.position.z = 2.25;
    elGroup.add(backingMesh);
    
    // Counter-weight block (moved BEHIND the pivot to balance the forward-shifted dish)
    const cwGeo = new THREE.BoxGeometry(3, 1.5, 1.5);
    const cwMesh = new THREE.Mesh(cwGeo, spaceGreyMat);
    cwMesh.position.set(0, -2.0, -1.5);
    elGroup.add(cwMesh);

    // LNB Assembly (At the focal point in front of the dish)
    const focalZ = 10.5; // Shifted forward by 3.0
    const lnbGroup = new THREE.Group();
    lnbGroup.position.set(0, 0, focalZ); 
    elGroup.add(lnbGroup);

    const feedHornGeo = new THREE.CylinderGeometry(0.6, 0.15, 1.5, 32);
    const feedHornMesh = new THREE.Mesh(feedHornGeo, silverMat);
    feedHornMesh.rotation.x = -Math.PI / 2;
    lnbGroup.add(feedHornMesh);

    const lnbBodyGeo = new THREE.BoxGeometry(1.2, 1.2, 2.0);
    const lnbBodyMesh = new THREE.Mesh(lnbBodyGeo, silverMat);
    lnbBodyMesh.position.z = 1.5;
    lnbGroup.add(lnbBodyMesh);

    const capGeo = new THREE.CylinderGeometry(0.62, 0.62, 0.1, 32);
    const capMat = new THREE.MeshStandardMaterial({ color: 0xff4444 });
    const capMesh = new THREE.Mesh(capGeo, capMat);
    capMesh.rotation.x = Math.PI / 2;
    capMesh.position.z = -0.75;
    lnbGroup.add(capMesh);

    // 4 Feed support arms (Quad-pod) connected precisely from rim to focal point
    const focalPoint = new THREE.Vector3(0, 0, focalZ);
    // Rim is approximately at radius 5.1 and Z = 2.45 relative to pole. Since pole is at 3.0, rim Z = 5.45.
    const rimPoints = [
        new THREE.Vector3(3.5, 3.5, 5.5),
        new THREE.Vector3(-3.5, 3.5, 5.5),
        new THREE.Vector3(3.5, -3.5, 5.5),
        new THREE.Vector3(-3.5, -3.5, 5.5)
    ];

    rimPoints.forEach(pt => {
        const distance = pt.distanceTo(focalPoint);
        const armGeo = new THREE.CylinderGeometry(0.08, 0.08, distance, 8);
        const arm = new THREE.Mesh(armGeo, blackMat);
        
        // Position at the midpoint
        arm.position.copy(pt).lerp(focalPoint, 0.5);
        
        // Orient the cylinder to point from rim to focal point
        // Create a dummy object to use lookAt
        const dummy = new THREE.Object3D();
        dummy.position.copy(pt);
        dummy.lookAt(focalPoint);
        // Cylinder is along Y axis by default, but lookAt points Z axis.
        // We rotate it so it aligns with the lookAt direction.
        arm.quaternion.copy(dummy.quaternion);
        arm.rotateX(Math.PI / 2);
        
        elGroup.add(arm);
    });

    // 4. Radome (Wireframe for visibility)
    const radomeGeo = new THREE.SphereGeometry(12, 32, 32);
    const radomeMat = new THREE.MeshStandardMaterial({
        color: 0x88ccff,
        transparent: true,
        opacity: 0.1,
        wireframe: true
    });
    const radomeMesh = new THREE.Mesh(radomeGeo, radomeMat);
    radomeMesh.position.y = 8;
    shipDeckGroup.add(radomeMesh);

    // Handle Resize
    function onThreeResize() {
        if (!threejsContainer || !renderer || !camera) return;
        const w = threejsContainer.clientWidth || 400;
        const h = threejsContainer.clientHeight || 320;
        renderer.setSize(w, h);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
    }

    window.addEventListener('resize', onThreeResize);
    if (window.ResizeObserver && threejsContainer) {
        new ResizeObserver(onThreeResize).observe(threejsContainer);
    }
}

// Initialize immediately (will attach to DOM if ready)
window.addEventListener('DOMContentLoaded', initThreeJS);
// Or call directly if already loaded
if(document.getElementById('threejs-container')) {
    initThreeJS();
}

// Update header metadata
function updateHeader(data) {
    simTime.textContent = `${data.time.toFixed(2)}s`;
    seaInfo.textContent = `SS ${data.sea_state} - ${data.sea_description}`;
}

// Main browser render loop (RequestAnimationFrame)
function renderLoop() {
    if (latestData) {
        const targetAz = latestData.acu.nominal_az;
        const targetEl = latestData.acu.nominal_el;
        
        // Calculate true pointing coordinates from physical pedestal joint + vessel heading & yaw
        const shipHeading = latestData.heading;
        const vesselYaw = latestData.attitude.yaw;
        const pedestalAz = latestData.acu.pedestal_az;
        
        // Antenna True Pointing Azimuth & Elevation
        currentAntennaAz = (pedestalAz + shipHeading + vesselYaw) % 360.0;
        currentAntennaEl = latestData.acu.pedestal_el;
        
        const totalError = latestData.acu.pointing_error;
        const state = latestData.acu.tracking_state || "SEARCHING";
        
        if (simulationRunning) {
            if (state === "TRACKING") {
                trackingLed.className = "led led-green";
                trackingStatusText.textContent = "CONNECTED";
                trackingStatusText.style.color = "var(--accent-green)";
            } else if (state === "DEGRADED") {
                trackingLed.className = "led led-amber";
                trackingStatusText.textContent = "DEGRADED";
                trackingStatusText.style.color = "var(--accent-amber)";
            } else if (state === "SEARCHING") {
                trackingLed.className = "led led-amber";
                trackingStatusText.textContent = "SEARCHING...";
                trackingStatusText.style.color = "var(--accent-amber)";
            } else if (state === "ACQUIRING" || state === "REACQUIRING") {
                trackingLed.className = "led led-amber";
                trackingStatusText.textContent = "ACQUIRING...";
                trackingStatusText.style.color = "var(--accent-amber)";
            } else {
                // LOST_LOCK, DISCONNECTED
                trackingLed.className = "led led-red";
                trackingStatusText.textContent = "DISCONNECTED";
                trackingStatusText.style.color = "var(--accent-red)";
            }
        } else {
            // STANDBY / STOPPED
            trackingLed.className = "led led-red";
            trackingStatusText.textContent = "DISCONNECTED";
            trackingStatusText.style.color = "var(--accent-red)";
        }
        
        // Update Tracking Error display element
        const errorEl = document.getElementById('tracking-error');
        if (errorEl) {
            errorEl.textContent = `${totalError.toFixed(2)}°`;
            if (totalError < 0.15) {
                errorEl.style.color = "var(--accent-green)";
            } else if (totalError < 1.5) {
                errorEl.style.color = "var(--accent-amber)";
            } else {
                errorEl.style.color = "var(--accent-red)";
            }
        }

        // Calculate and update required slew offsets (difference between target look angles and actual antenna position)
        let azSlew = ((targetAz - currentAntennaAz + 180) % 360) - 180;
        let elSlew = targetEl - currentAntennaEl;
        
        if (slewOffsetVal) {
            slewOffsetVal.textContent = `Az: ${azSlew >= 0 ? '+' : ''}${azSlew.toFixed(2)}° / El: ${elSlew >= 0 ? '+' : ''}${elSlew.toFixed(2)}°`;
            if (totalError < 0.15) {
                slewOffsetVal.style.color = "var(--accent-green)";
            } else if (totalError < 1.5) {
                slewOffsetVal.style.color = "var(--accent-amber)";
            } else {
                slewOffsetVal.style.color = "var(--accent-red)";
            }
        }

        // Draw Compass Rose with 100% synchronized targetAz (nominal_az) and currentAntennaAz
        drawCompass(latestData.heading + latestData.attitude.yaw, targetAz, currentAntennaAz);
        updateWaveGauge(latestData);
        updateNavPanel(latestData);
        updateIMUPanel(latestData);
        updateACUPanel(latestData);
        drawWeatherRadar(latestData);
        // 3D Digital Twin Animation
        if (renderer && scene && camera) {
            if (controls) controls.update();
            if (shipDeckGroup) {
                shipDeckGroup.rotation.z = THREE.MathUtils.degToRad(latestData.attitude.roll);
                // User expects positive wave/pitch to tilt the ship FORWARD visually. 
                // In Three.js (right-handed), positive X rotation tilts the nose UP (backward). Negating it fixes the visual.
                shipDeckGroup.rotation.x = THREE.MathUtils.degToRad(-latestData.attitude.pitch);
            }
            if (compassRoseGroup) {
                // Rotate the compass rose in the opposite direction of the ship's heading
                compassRoseGroup.rotation.y = THREE.MathUtils.degToRad(latestData.heading);
            }
            if (azGroup) {
                // 3D Model was built facing Aft (+Z), so we add 180 degrees to align 0 with Bow (-Z)
                azGroup.rotation.y = -THREE.MathUtils.degToRad(latestData.acu.pedestal_az - 180);
            }
            if (crossElGroup) {
                // Keep the antenna physically mounted to the ship deck and let the pedestal
                // steering handle the pointing correction visually.
                crossElGroup.rotation.z = 0.0;
            }
            if (elGroup) {
                // Negative X rotation tips the dish UP towards the sky
                elGroup.rotation.x = -THREE.MathUtils.degToRad(latestData.acu.pedestal_el);
            }
            renderer.render(scene, camera);
        }

        update3DTelemetry(latestData);
        updateHeader(latestData);
        
        // Track visual readouts
        headingVal.textContent = `${latestData.heading.toFixed(2)}°`;

        // Update ACU NMEA Command Log Console
        if (latestData.acu.acu_cmd_str) {
            acuSerialLog.textContent = latestData.acu.acu_cmd_str;
        }

        latestData = null;
    }
    requestAnimationFrame(renderLoop);
}

// WebSocket Connection Setup
function connectWebSocket() {
    connectionStatus.textContent = "CONNECTING...";
    connectionStatus.className = "status-value disconnected";

    const host = window.location.hostname || "127.0.0.1";
    ws = new WebSocket("ws://" + host + ":8765");

    ws.onopen = () => {
        connectionStatus.textContent = "CONNECTED";
        connectionStatus.className = "status-value connected";
    };

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "data") {
            latestData = msg;
        } else if (msg.type === "status") {
            simulationRunning = msg.running;
            if (!simulationRunning) {
                seaStateSelect.value = "4";
            } else if (msg.sea_state !== undefined) {
                seaStateSelect.value = msg.sea_state;
            }
            
            if (msg.satellite_name && msg.satellite_longitude_deg) {
                const satLat = msg.satellite_latitude_deg !== undefined ? msg.satellite_latitude_deg : 0.0;
                const satAlt = msg.satellite_altitude_km !== undefined ? msg.satellite_altitude_km : 35786.0;
                satSelect.value = `${msg.satellite_name},${msg.satellite_longitude_deg.toFixed(1)},${satLat.toFixed(1)},${satAlt.toFixed(0)}`;
            }

            if (msg.heading_deg !== undefined) {
                headingSlider.value = Math.round(msg.heading_deg);
                headingSliderVal.textContent = `${Math.round(msg.heading_deg)}°`;
            }

            if (msg.speed_knots !== undefined) {
                speedSlider.value = Math.round(msg.speed_knots);
                speedSliderVal.textContent = `${Math.round(msg.speed_knots)}.0 kts`;
            }
            
            // Adjust buttons & indicators
            if (simulationRunning) {
                startBtn.disabled = true;
                stopBtn.disabled = false;
            } else {
                startBtn.disabled = false;
                stopBtn.disabled = true;
                isAntennaLocked = false;
            }
        }
    };

    ws.onclose = () => {
        connectionStatus.textContent = "OFFLINE";
        connectionStatus.className = "status-value disconnected";
        
        isAntennaLocked = false;
        // Reset tracking indicator
        trackingLed.className = "led led-red";
        trackingStatusText.textContent = "DISCONNECTED";
        trackingStatusText.style.color = "var(--accent-red)";
        
        // Auto-reconnect after 3 seconds
        setTimeout(connectWebSocket, 3000);
    };

    ws.onerror = (err) => {
        console.error("WebSocket Error:", err);
    };
}

// Event Listeners
startBtn.addEventListener('click', () => {
    resetPeaks();
    if (ws && ws.readyState === WebSocket.OPEN) {
        const seaState = parseInt(seaStateSelect.value);
        ws.send(jsonCommand("start", { sea_state: seaState }));
    }
});

seaStateSelect.addEventListener('change', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        const seaState = parseInt(seaStateSelect.value);
        if (simulationRunning) {
            ws.send(jsonCommand("start", { sea_state: seaState }));
        }
    }
});

stopBtn.addEventListener('click', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(jsonCommand("stop"));
    }
});

resetPosBtn.addEventListener('click', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(jsonCommand("reset_position"));
    }
});



satSelect.addEventListener('change', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        const val = satSelect.value.split(',');
        const name = val[0];
        const lon = parseFloat(val[1]);
        const lat = parseFloat(val[2]);
        const alt = parseFloat(val[3]);
        ws.send(jsonCommand("set_satellite", {
            satellite_name: name,
            satellite_longitude_deg: lon,
            satellite_latitude_deg: lat,
            satellite_altitude_km: alt
        }));
    }
});

// Steering Slider Events
headingSlider.addEventListener('input', () => {
    headingSliderVal.textContent = `${headingSlider.value}°`;
});

headingSlider.addEventListener('change', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        const val = parseFloat(headingSlider.value);
        ws.send(jsonCommand("set_heading", {
            heading_deg: val
        }));
    }
});

speedSlider.addEventListener('input', () => {
    speedSliderVal.textContent = `${speedSlider.value}.0 kts`;
});

speedSlider.addEventListener('change', () => {
    if (ws && ws.readyState === WebSocket.OPEN) {
        const val = parseFloat(speedSlider.value);
        ws.send(jsonCommand("set_speed", {
            speed_knots: val
        }));
    }
});

function jsonCommand(action, params = {}) {
    return JSON.stringify({ action, ...params });
}

// Run Initialization
connectWebSocket();
requestAnimationFrame(renderLoop);

// Initial empty draws
drawTiltTarget(0, 0);
drawCompass(0, 136.12, 136.12);
