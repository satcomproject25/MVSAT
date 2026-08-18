"""
COMNAV — Localhost Web Application Backend & Live Telemetry Logger
Serves the marine dashboard on http://localhost:5000 with zero UI lag.
Supports:
1. File dataset parsing with North-crossing unwrapping & fast playback scrubbing.
2. Live hardware streaming from Serial COM ports or UDP network sockets.
3. Real-time disk logging of raw NMEA sentences to timestamped .log files.
4. Server-Sent Events (SSE) live data streaming for real-time web canvas plotting.
"""

from flask import Flask, jsonify, request, Response, cli
import json
import logging
import os
import sys
import time
import socket
import threading
import queue
import re
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nmea_parser import NMEAParser

try:
    import serial
    import serial.tools.list_ports
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False

# Suppress Flask development server banner warning for clean terminal presentation
cli.show_server_banner = lambda *args: None
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)

app = Flask(__name__, static_folder='static')
parser = NMEAParser()

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ===================================================================== #
#  LIVE HARDWARE STREAMER & RAW DATA LOGGER ENGINE                      #
# ===================================================================== #

class LiveStreamManager:
    """
    Manages background live streaming from Serial COM ports or UDP sockets,
    writes raw NMEA sentences directly to disk in real-time,
    and broadcasts parsed telemetry to web clients via SSE.
    """

    def __init__(self):
        self.parser = NMEAParser()
        self.is_running = False
        self.mode = 'serial'
        self.port = 'COM1'
        self.baud = 4800
        self.udp_port = 10110
        self.log_path = None
        self.log_filename = None
        self.record_to_file = True

        self.start_time = None
        self.total_lines = 0
        self.total_bytes = 0
        self.valid_sentences = 0

        self._thread = None
        self._file_handle = None
        self._clients_lock = threading.Lock()
        self._client_queues = []

        # Live telemetry cache
        self.latest_data = {
            'heading': 0.0,
            'pitch': 0.0,
            'roll': 0.0,
            'rate': 0.0,
            'heave': 0.0,
            'lat_formatted': '---',
            'lon_formatted': '---',
            'altitude': 0.0,
            'sog_knots': 0.0,
            'cog_true': 0.0,
            'cog_mag': 0.0,
            'num_satellites': 0,
            'fix_quality': 0,
            'hdop': 0.0,
            'vdop': 0.0,
            'pdop': 0.0,
            'lat_error': 0.0,
            'lon_error': 0.0,
            'alt_error': 0.0,
            'utc_time': '',
            'day': 0, 'month': 0, 'year': 0,
            'raw': '',
        }

        # Live trajectory points
        self.live_times = []
        self.live_headings = []
        self.live_unwrapped = []
        self.live_min_hdg = None
        self.live_max_hdg = None
        self.live_variation = 0.0

    def get_available_ports(self):
        if not HAS_PYSERIAL:
            return []
        try:
            return [{'port': p.device, 'desc': p.description} for p in serial.tools.list_ports.comports()]
        except Exception:
            return []

    def start(self, mode='serial', port='COM1', baud=4800, udp_port=10110, record_to_file=True, log_filename=None):
        self.stop()
        self.mode = mode.lower()
        self.port = port
        self.baud = int(baud)
        self.udp_port = int(udp_port)
        self.record_to_file = bool(record_to_file)

        self.total_lines = 0
        self.total_bytes = 0
        self.valid_sentences = 0
        self.start_time = time.time()
        self.live_times.clear()
        self.live_headings.clear()
        self.live_unwrapped.clear()
        self.live_min_hdg = None
        self.live_max_hdg = None
        self.live_variation = 0.0

        if self.record_to_file:
            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            if log_filename:
                self.log_filename = log_filename if (log_filename.endswith('.log') or log_filename.endswith('.txt')) else f"{log_filename}.log"
            else:
                self.log_filename = f"COMNAV_live_{ts}.log"
            self.log_path = os.path.join(BASE_DIR, self.log_filename)
            try:
                self._file_handle = open(self.log_path, 'a', encoding='utf-8', errors='ignore')
            except Exception as e:
                print(f"[LiveStreamManager] Error opening log file {self.log_path}: {e}")
                self._file_handle = None
        else:
            self.log_path = None
            self.log_filename = None

        self.is_running = True
        if self.mode == 'serial':
            self._thread = threading.Thread(target=self._run_serial_reader, daemon=True)
        else:
            self._thread = threading.Thread(target=self._run_udp_reader, daemon=True)
        self._thread.start()
        return self.get_status()

    def stop(self):
        self.is_running = False
        if self._file_handle:
            try:
                self._file_handle.flush()
                self._file_handle.close()
            except Exception:
                pass
            self._file_handle = None
        self._thread = None
        return self.get_status()

    def get_status(self):
        elapsed = time.time() - self.start_time if (self.is_running and self.start_time) else 0.0
        rate = round(self.total_lines / elapsed, 1) if elapsed > 0 else 0.0
        return {
            'is_running': self.is_running,
            'mode': self.mode,
            'port': self.port,
            'baud': self.baud,
            'udp_port': self.udp_port,
            'recording': self.record_to_file,
            'log_filename': self.log_filename,
            'log_path': self.log_path,
            'total_lines': self.total_lines,
            'total_bytes': self.total_bytes,
            'valid_sentences': self.valid_sentences,
            'elapsed_sec': round(elapsed, 1),
            'data_rate': rate,
            'latest_data': self.latest_data,
            'stats': {
                'min_hdg': self.live_min_hdg,
                'max_hdg': self.live_max_hdg,
                'variation': self.live_variation,
                'points_count': len(self.live_headings),
            }
        }

    def register_client(self):
        q = queue.Queue(maxsize=200)
        with self._clients_lock:
            self._client_queues.append(q)
        return q

    def unregister_client(self, q):
        with self._clients_lock:
            if q in self._client_queues:
                self._client_queues.remove(q)

    def _broadcast(self, packet):
        with self._clients_lock:
            for q in list(self._client_queues):
                try:
                    q.put_nowait(packet)
                except queue.Full:
                    try:
                        q.get_nowait()
                        q.put_nowait(packet)
                    except Exception:
                        pass

    def _process_line(self, line_str):
        line = line_str.strip()
        if not line:
            return

        if self._file_handle:
            try:
                self._file_handle.write(line + '\n')
                self._file_handle.flush()
            except Exception:
                pass

        self.total_lines += 1
        self.total_bytes += len(line) + 1

        res = self.parser.parse(line)
        stype = 'RAW'
        data = {}
        if res:
            stype, data = res
            self.valid_sentences += 1

        # Extract UTC seconds
        now = datetime.now()
        cur_utc_sec = now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1e6
        u_str = data.get('utc_time')
        if u_str and len(u_str) >= 6:
            try:
                hh = int(u_str[:2])
                mm = int(u_str[2:4])
                ss = float(u_str[4:])
                cur_utc_sec = hh * 3600 + mm * 60 + ss
            except ValueError:
                pass

        data['_utc_sec'] = cur_utc_sec
        self.latest_data['raw'] = line

        # Update latest data
        if stype in ('HDT', 'THS'):
            h = data.get('heading')
            if h is not None:
                self.latest_data['heading'] = round(float(h), 2)
                self._add_live_heading_point(cur_utc_sec, self.latest_data['heading'])
        elif stype == 'HPR':
            if 'heading' in data and data['heading'] is not None:
                self.latest_data['heading'] = round(float(data['heading']), 2)
                self._add_live_heading_point(cur_utc_sec, self.latest_data['heading'])
            if 'pitch' in data and data['pitch'] is not None:
                self.latest_data['pitch'] = round(float(data['pitch']), 2)
            if 'roll' in data and data['roll'] is not None:
                self.latest_data['roll'] = round(float(data['roll']), 2)
        elif stype == 'GGA':
            for k in ('lat_formatted', 'lon_formatted', 'altitude', 'fix_quality', 'num_satellites', 'utc_time'):
                if k in data: self.latest_data[k] = data[k]
        elif stype == 'VTG':
            for k in ('cog_true', 'cog_mag', 'sog_knots'):
                if k in data: self.latest_data[k] = data[k]
        elif stype == 'ROT':
            if 'rate' in data: self.latest_data['rate'] = data['rate']
        elif stype == 'HEV':
            if 'heave' in data: self.latest_data['heave'] = data['heave']
        elif stype == 'ZDA':
            for k in ('utc_time', 'day', 'month', 'year'):
                if k in data: self.latest_data[k] = data[k]
        elif stype == 'GSA':
            for k in ('hdop', 'vdop', 'pdop'):
                if k in data: self.latest_data[k] = data[k]
        elif stype == 'GST':
            for k in ('lat_error', 'lon_error', 'alt_error'):
                if k in data: self.latest_data[k] = data[k]

        packet = {
            'type': stype,
            'data': data,
            'raw': line,
            'total_lines': self.total_lines,
            'utc_sec': cur_utc_sec,
            'latest': self.latest_data,
            'stats': {
                'min_hdg': self.live_min_hdg,
                'max_hdg': self.live_max_hdg,
                'variation': self.live_variation,
                'points_count': len(self.live_headings),
            }
        }
        self._broadcast(packet)

    def _add_live_heading_point(self, utc_sec, h):
        self.live_times.append(utc_sec)
        self.live_headings.append(h)

        if len(self.live_unwrapped) == 0:
            self.live_unwrapped.append(h)
        else:
            prev = self.live_unwrapped[-1]
            diff = h - (prev % 360)
            if diff > 180: diff -= 360
            elif diff < -180: diff += 360
            self.live_unwrapped.append(prev + diff)

        if len(self.live_headings) > 1:
            after_first = self.live_headings[1:]
            unw_after = self.live_unwrapped[1:]
            u_min = min(unw_after)
            u_max = max(unw_after)
            self.live_min_hdg = round(after_first[unw_after.index(u_min)], 1)
            self.live_max_hdg = round(after_first[unw_after.index(u_max)], 1)
            self.live_variation = round(u_max - u_min, 1)
        else:
            self.live_min_hdg = h
            self.live_max_hdg = h
            self.live_variation = 0.0

    def _run_serial_reader(self):
        if not HAS_PYSERIAL:
            print("[LiveStreamManager] Error: pyserial not installed.")
            self.is_running = False
            return
        try:
            ser = serial.Serial(port=self.port, baudrate=self.baud, timeout=1.0)
            print(f"[LiveStreamManager] Connected to serial {self.port} @ {self.baud} baud.")
            while self.is_running:
                raw_bytes = ser.readline()
                if raw_bytes:
                    try:
                        line = raw_bytes.decode('ascii', errors='ignore')
                        self._process_line(line)
                    except Exception:
                        pass
        except Exception as e:
            print(f"[LiveStreamManager] Serial connection error: {e}")
        finally:
            self.is_running = False

    def _run_udp_reader(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(1.0)
        try:
            sock.bind(('0.0.0.0', self.udp_port))
            print(f"[LiveStreamManager] Listening for UDP NMEA on 0.0.0.0:{self.udp_port}...")
            while self.is_running:
                try:
                    data, _ = sock.recvfrom(4096)
                    if data:
                        lines = data.decode('ascii', errors='ignore').splitlines()
                        for line in lines:
                            self._process_line(line)
                except socket.timeout:
                    continue
        except Exception as e:
            print(f"[LiveStreamManager] UDP error: {e}")
        finally:
            sock.close()
            self.is_running = False


live_manager = LiveStreamManager()


# ===================================================================== #
#  FILE DATASET PARSER                                                  #
# ===================================================================== #

def parse_log_dataset(file_path):
    """
    Parses NMEA log file.
    Pre-pass first UTC detection ensures X-axis starts exactly at actual log start time.
    Samples every 10th record for performance, but includes the last 200 lines sequentially.
    """
    parser = NMEAParser()
    total_lines = 0
    with open(file_path, 'r', errors='ignore') as f:
        for _ in f:
            total_lines += 1

    first_utc = 0.0
    with open(file_path, 'r', errors='ignore') as f:
        for line in f:
            res = parser.parse(line.strip())
            if res:
                stype, data = res
                if stype in ('GGA', 'RMC', 'ZDA', 'GLL', 'GNS', 'HPR', 'GST'):
                    u = data.get('utc_time')
                    if u and len(u) >= 6:
                        try:
                            hh = int(u[:2])
                            mm = int(u[2:4])
                            ss = float(u[4:])
                            if 0 <= hh < 24 and 0 <= mm < 60 and 0 <= ss < 60:
                                val_sec = hh * 3600 + mm * 60 + ss
                                if val_sec > 0:
                                    first_utc = val_sec
                                    break
                        except ValueError:
                            pass

    hdt_times = []
    hdt_headings = []
    hpr_times = []
    pitch_vals = []
    roll_vals = []
    sample_records = []

    mono_utc_sec = first_utc
    prev_raw = first_utc
    offset = 0.0
    last_valid_record = None

    with open(file_path, 'r', errors='ignore') as f:
        for line_num, line in enumerate(f, 1):
            raw = line.strip()
            is_last_lines = (line_num > total_lines - 200)

            if not raw or raw.startswith('=~=~='):
                if is_last_lines:
                    rec = {
                        'line': line_num,
                        'raw': raw,
                        'type': 'RAW',
                        'data': {'_utc_sec': mono_utc_sec}
                    }
                    sample_records.append(rec)
                continue

            res = parser.parse(raw)
            if not res:
                if is_last_lines:
                    rec = {
                        'line': line_num,
                        'raw': raw,
                        'type': 'RAW',
                        'data': {'_utc_sec': mono_utc_sec}
                    }
                    sample_records.append(rec)
                continue

            stype, data = res

            # Full Monotonic UTC Timestamp Normalization with True Midnight Rollover Detection (>12h jump)
            utc_str = data.get('utc_time')
            if utc_str and len(utc_str) >= 6:
                try:
                    hh = int(utc_str[0:2])
                    mm = int(utc_str[2:4])
                    ss = float(utc_str[4:])
                    if 0 <= hh < 24 and 0 <= mm < 60 and 0 <= ss < 60:
                        raw_sec = hh * 3600 + mm * 60 + ss
                        if raw_sec > 0:
                            # Detect Real Midnight Crossover (e.g. 23:59:59 -> 00:00:00, diff > 12 hours)
                            if prev_raw > 0 and (prev_raw - raw_sec > 43200.0):
                                offset += 86400.0
                            prev_raw = raw_sec
                            mono_utc_sec = raw_sec + offset
                except ValueError:
                    pass

            data['_utc_sec'] = mono_utc_sec
            data['_line'] = line_num

            # STRICTLY access $GPHDT and $GPTHS for True Heading (only valid non-None headings)
            if stype in ('HDT', 'THS'):
                hdg = data.get('heading')
                if hdg is not None and hdg > 0.0:
                    hdt_times.append(round(mono_utc_sec, 2))
                    hdt_headings.append(round(hdg, 2))

            # Access $PCMN,HPR for Pitch and Roll angles
            if stype == 'HPR':
                p_val = data.get('pitch')
                r_val = data.get('roll')
                if p_val is not None and r_val is not None:
                    hpr_times.append(round(mono_utc_sec, 2))
                    pitch_vals.append(round(p_val, 2))
                    roll_vals.append(round(r_val, 2))

            slim_data = {'_utc_sec': mono_utc_sec}
            if stype == 'GGA':
                for k in ('lat_formatted', 'lon_formatted', 'altitude', 'fix_quality', 'num_satellites', 'utc_time'):
                    if k in data: slim_data[k] = data[k]
            elif stype in ('HDT', 'THS'):
                h_val = data.get('heading')
                slim_data['heading'] = h_val if h_val is not None else 0.0
            elif stype == 'VTG':
                for k in ('cog_true', 'cog_mag', 'sog_knots'):
                    if k in data: slim_data[k] = data[k]
            elif stype == 'HPR':
                for k in ('pitch', 'roll', 'heading', 'utc_time'):
                    if k in data: slim_data[k] = data[k]
            elif stype == 'ROT':
                if 'rate' in data: slim_data['rate'] = data['rate']
            elif stype == 'HEV':
                if 'heave' in data: slim_data['heave'] = data['heave']
            elif stype == 'ZDA':
                for k in ('utc_time', 'day', 'month', 'year'):
                    if k in data: slim_data[k] = data[k]
            elif stype == 'GSA':
                for k in ('hdop', 'vdop', 'pdop'):
                    if k in data: slim_data[k] = data[k]
            elif stype == 'GST':
                for k in ('lat_error', 'lon_error', 'alt_error'):
                    if k in data: slim_data[k] = data[k]

            rec = {
                'line': line_num,
                'raw': raw,
                'type': stype,
                'data': slim_data
            }
            last_valid_record = rec

            if is_last_lines or (line_num % 10 == 1):
                sample_records.append(rec)

    if last_valid_record:
        final_rec = dict(last_valid_record)
        final_rec['line'] = total_lines
        if len(sample_records) == 0 or sample_records[-1]['line'] < total_lines:
            sample_records.append(final_rec)

    clean_times = []
    clean_headings = []
    for t, h in zip(hdt_times, hdt_headings):
        if t > 0:
            clean_times.append(t)
            clean_headings.append(h)

    hdt_times = clean_times if clean_times else hdt_times
    hdt_headings = clean_headings if clean_headings else hdt_headings

    if sample_records and len(sample_records) > 0 and len(hdt_times) > 0:
        final_file_time = sample_records[-1]['data']['_utc_sec']
        if final_file_time > hdt_times[-1]:
            hdt_times.append(round(final_file_time, 2))
            hdt_headings.append(hdt_headings[-1])

    fallback_start = hdt_times[0] if len(hdt_times) > 0 else (first_utc if first_utc > 0 else 41431.62)
    for rec in sample_records:
        if rec['data'].get('_utc_sec', 0.0) == 0.0:
            rec['data']['_utc_sec'] = fallback_start

    active_headings = [h for h in hdt_headings if h > 0.0]
    if len(active_headings) == 0:
        active_headings = hdt_headings

    first_hdg = active_headings[0] if active_headings else 0.0
    min_hdg = first_hdg
    max_hdg = first_hdg
    variation = 0.0

    if len(active_headings) > 1:
        after_first = active_headings[1:]
        unw = [first_hdg]
        for h in after_first:
            prev = unw[-1]
            diff = h - (prev % 360)
            if diff > 180:
                diff -= 360
            elif diff < -180:
                diff += 360
            unw.append(prev + diff)

        unw_after = unw[1:]
        u_min = min(unw_after)
        u_max = max(unw_after)

        min_idx = unw_after.index(u_min)
        max_idx = unw_after.index(u_max)

        min_hdg = round(after_first[min_idx], 1)
        max_hdg = round(after_first[max_idx], 1)
        variation = round(u_max - u_min, 1)

    exact_min_idx = next((i for i, h in enumerate(hdt_headings) if round(h, 1) == round(min_hdg, 1)), 0) if min_hdg is not None else 0
    exact_max_idx = next((i for i, h in enumerate(hdt_headings) if round(h, 1) == round(max_hdg, 1)), 0) if max_hdg is not None else 0

    min_pitch = round(min(pitch_vals), 1) if pitch_vals else 0.0
    max_pitch = round(max(pitch_vals), 1) if pitch_vals else 0.0
    min_roll  = round(min(roll_vals), 1) if roll_vals else 0.0
    max_roll  = round(max(roll_vals), 1) if roll_vals else 0.0

    return {
        'filename': os.path.basename(file_path),
        'total_lines': total_lines,
        'hdt_count': len(hdt_headings),
        'hpr_count': len(pitch_vals),
        'first_hdg': first_hdg,
        'min_hdg': min_hdg,
        'max_hdg': max_hdg,
        'min_idx': exact_min_idx,
        'max_idx': exact_max_idx,
        'variation': variation,
        'hdt_times': hdt_times,
        'hdt_headings': hdt_headings,
        'hpr_times': hpr_times,
        'pitch_vals': pitch_vals,
        'roll_vals': roll_vals,
        'min_pitch': min_pitch,
        'max_pitch': max_pitch,
        'min_roll': min_roll,
        'max_roll': max_roll,
        'records': sample_records,
    }


def natural_sort_key(filename):
    """Sort filenames numerically (e.g. COMNAV_3 before COMNAV_10)."""
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', filename)]


# ===================================================================== #
#  REST API & STREAMING ROUTES                                          #
# ===================================================================== #

@app.route('/api/ports')
def list_ports():
    """Lists available Serial COM hardware ports."""
    ports = live_manager.get_available_ports()
    return jsonify(ports)


@app.route('/api/live/start', methods=['POST'])
def start_live():
    """Starts live background logging & streaming."""
    data = request.get_json() or {}
    mode = data.get('mode', 'serial')
    port = data.get('port', 'COM1')
    baud = data.get('baud', 4800)
    udp_port = data.get('udp_port', 10110)
    record = data.get('record', True)
    log_name = data.get('log_filename', None)

    res = live_manager.start(
        mode=mode,
        port=port,
        baud=baud,
        udp_port=udp_port,
        record_to_file=record,
        log_filename=log_name
    )
    return jsonify(res)


@app.route('/api/live/stop', methods=['POST'])
def stop_live():
    """Stops live streaming and finalizes the log file."""
    res = live_manager.stop()
    return jsonify(res)


@app.route('/api/live/status')
def get_live_status():
    """Returns the live streamer status and latest telemetry."""
    return jsonify(live_manager.get_status())


@app.route('/api/live/stream')
def live_stream_sse():
    """Server-Sent Events (SSE) endpoint for real-time live plotting."""
    q = live_manager.register_client()

    def event_generator():
        try:
            # Send initial connection event
            init_payload = json.dumps({'event': 'connected', 'status': live_manager.get_status()})
            yield f"data: {init_payload}\n\n"

            while True:
                try:
                    packet = q.get(timeout=1.0)
                    payload = json.dumps(packet)
                    yield f"data: {payload}\n\n"
                except queue.Empty:
                    # Keepalive ping
                    yield f": ping\n\n"
        except GeneratorExit:
            pass
        finally:
            live_manager.unregister_client(q)

    return Response(event_generator(), mimetype='text/event-stream', headers={
        'Cache-Control': 'no-cache',
        'X-Accel-Buffering': 'no',
        'Connection': 'keep-alive'
    })


@app.route('/api/logs')
def list_logs():
    """Returns available log files in the directory."""
    files = []
    for fn in os.listdir(BASE_DIR):
        if (fn.endswith('.log') or fn.endswith('.txt')) and fn.lower() != 'install.log':
            files.append(fn)
    return jsonify(sorted(files, key=natural_sort_key))


@app.route('/api/dataset')
def get_dataset():
    """Returns parsed dataset for a specific file."""
    filename = request.args.get('file', '')
    if not filename:
        for fn in sorted(os.listdir(BASE_DIR), key=natural_sort_key):
            if (fn.endswith('.log') or fn.endswith('.txt')) and fn.lower() != 'install.log':
                filename = fn
                break

    file_path = os.path.join(BASE_DIR, filename)
    if not os.path.exists(file_path):
        for fn in sorted(os.listdir(BASE_DIR), key=natural_sort_key):
            if (fn.endswith('.log') or fn.endswith('.txt')) and fn.lower() != 'install.log':
                file_path = os.path.join(BASE_DIR, fn)
                filename = fn
                break
        if not os.path.exists(file_path):
            return jsonify({'error': f'No log files found'}), 404

    data = parse_log_dataset(file_path)
    return jsonify(data)


@app.route('/')
def index():
    static_html_path = os.path.join(os.path.dirname(__file__), 'static', 'index.html')
    with open(static_html_path, 'r', encoding='utf-8') as f:
        html = f.read()
    # Inject dynamic cache buster to force fresh app.js loading
    html = html.replace('src="/static/app.js"', f'src="/static/app.js?t={int(time.time())}"')
    return html


@app.after_request
def add_header(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, post-check=0, pre-check=0, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response


if __name__ == '__main__':
    print("=" * 65)
    print("⚓ COMNAV Marine Web Dashboard & Telemetry Logger")
    print("   Running on http://localhost:5000")
    print("=" * 65)
    app.run(host='0.0.0.0', port=5000, debug=False, threaded=True)
