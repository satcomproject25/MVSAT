"""
COMNAV — Log File Reader & Live Stream Module
Reads NMEA log files in a background thread or connects to live hardware
(Serial COM port / UDP network socket) with real-time file logging.
"""

import os
import socket
import threading
import time
from datetime import datetime
from nmea_parser import NMEAParser

try:
    import serial
    import serial.tools.list_ports
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False


class LogDataset:
    """Stores a pre-parsed NMEA log file for instant plotting and lag-free scrubbing."""

    def __init__(self, file_path):
        self.file_path = file_path
        self.parser = NMEAParser()
        self.records = []          # list of (line_num, raw_line, sentence_type, data_dict)
        self.heading_times = []    # list of utc_sec for HDT/HPR/THS
        self.headings = []         # list of float headings
        self.total_lines = 0
        
        # Stats after 1st sample
        self.first_hdg = None
        self.min_hdg = None
        self.max_hdg = None
        self.variation = 0.0

        self._parse_file()

    def _parse_file(self):
        last_utc_sec = 0.0
        prev_raw = 0.0
        offset = 0.0
        with open(self.file_path, 'r', errors='ignore') as f:
            for line_num, line in enumerate(f, 1):
                self.total_lines = line_num
                raw = line.strip()
                if not raw:
                    self.records.append((line_num, raw, 'RAW', {'_utc_sec': last_utc_sec}))
                    continue
                res = self.parser.parse(raw)
                if not res:
                    self.records.append((line_num, raw, 'RAW', {'_utc_sec': last_utc_sec}))
                    continue
                stype, data = res
                
                # Track UTC with true midnight rollover detection
                utc_str = data.get('utc_time')
                if utc_str and len(utc_str) >= 6:
                    try:
                        hh = int(utc_str[0:2])
                        mm = int(utc_str[2:4])
                        ss = float(utc_str[4:])
                        if 0 <= hh < 24 and 0 <= mm < 60 and 0 <= ss < 60:
                            raw_sec = hh * 3600 + mm * 60 + ss
                            if raw_sec > 0:
                                if prev_raw > 0 and (prev_raw - raw_sec > 43200.0):
                                    offset += 86400.0
                                prev_raw = raw_sec
                                last_utc_sec = raw_sec + offset
                    except ValueError:
                        pass

                data['_utc_sec'] = last_utc_sec
                self.records.append((line_num, raw, stype, data))

                if stype in ('HDT', 'HPR', 'THS'):
                    h = data.get('heading')
                    if h is not None and isinstance(h, (int, float)) and h > 0:
                        self.heading_times.append(last_utc_sec)
                        self.headings.append(h)

        # Calculate Min / Max / Variation AFTER the first sample
        if len(self.headings) > 0:
            self.first_hdg = self.headings[0]
            if len(self.headings) > 1:
                after_first = self.headings[1:]
                
                # Physical unwrapped variation for north-crossing continuity
                unw = [self.first_hdg]
                for h in after_first:
                    prev = unw[-1]
                    diff = h - (prev % 360)
                    if diff > 180: diff -= 360
                    elif diff < -180: diff += 360
                    unw.append(prev + diff)
                
                unw_after = unw[1:]
                u_min = min(unw_after)
                u_max = max(unw_after)
                
                # Map physical unwrapped min/max back to compass values
                self.min_hdg = after_first[unw_after.index(u_min)]
                self.max_hdg = after_first[unw_after.index(u_max)]
                self.variation = u_max - u_min
            else:
                self.min_hdg = self.first_hdg
                self.max_hdg = self.first_hdg
                self.variation = 0.0


class LogReader:
    """
    Threaded NMEA log reader & playback manager.
    Supports instant dataset loading and smooth timeline scrubbing.
    """

    def __init__(self, callback=None):
        self.parser = NMEAParser()
        self.callback = callback          # fn(sentence_type, data_dict, raw_line)
        self.dataset = None
        self._thread = None
        self._running = False
        self._paused = False
        self._speed = 10.0
        self._lock = threading.Lock()
        self._pause_event = threading.Event()
        self._pause_event.set()
        self.total_lines = 0
        self.current_line = 0
        self.file_path = None

    # ------------------------------------------------------------------ #
    #  File management                                                     #
    # ------------------------------------------------------------------ #

    def load_file(self, file_path):
        """Pre-load entire log file into memory instantly."""
        self.stop()
        self.file_path = file_path
        self.dataset = LogDataset(file_path)
        self.total_lines = self.dataset.total_lines
        self.current_line = 0
        return self.dataset

    # ------------------------------------------------------------------ #
    #  Playback controls                                                   #
    # ------------------------------------------------------------------ #

    def start(self):
        """Begin (or restart) playback from the beginning."""
        if not self.file_path:
            return
        self._running = True
        self._paused = False
        self._pause_event.set()
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def pause(self):
        """Pause playback (can be resumed)."""
        self._paused = True
        self._pause_event.clear()

    def resume(self):
        """Resume after a pause."""
        self._paused = False
        self._pause_event.set()

    def stop(self):
        """Stop playback and reset position."""
        self._running = False
        self._pause_event.set()            # unblock if paused
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        self._thread = None
        self.current_line = 0

    def set_speed(self, speed):
        """Set playback speed multiplier (1 = real-time, 1000 = max)."""
        with self._lock:
            self._speed = max(0.1, speed)

    @property
    def is_running(self):
        return self._running

    @property
    def is_paused(self):
        return self._paused

    # ------------------------------------------------------------------ #
    #  Internal read loop                                                  #
    # ------------------------------------------------------------------ #

    def _read_loop(self):
        """Main reading loop — runs in a background thread."""
        try:
            with open(self.file_path, 'r', errors='ignore') as fh:
                prev_time_sec = None

                for line_num, raw_line in enumerate(fh, 1):
                    if not self._running:
                        break

                    # Block while paused
                    self._pause_event.wait()
                    if not self._running:
                        break

                    self.current_line = line_num
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue

                    # Parse
                    result = self.parser.parse(raw_line)

                    if result and self.callback:
                        stype, data = result
                        self.callback(stype, data, raw_line)

                        # ---- Pacing ----
                        with self._lock:
                            speed = self._speed

                        if speed < 50:            # Normal speed
                            cur_time_sec = self._extract_utc_seconds(stype, data)
                            if cur_time_sec is not None and prev_time_sec is not None:
                                dt = cur_time_sec - prev_time_sec
                                # Handle midnight roll-over
                                if dt < 0:
                                    dt += 86400
                                if 0 < dt < 5:     # cap inter-sentence gap
                                    time.sleep(dt / speed)
                            if cur_time_sec is not None:
                                prev_time_sec = cur_time_sec
                        elif speed < 500:          # 50x speed
                            if line_num % 20 == 0:
                                time.sleep(0.002)
                        else:                      # Max speed
                            if line_num % 50 == 0:
                                time.sleep(0.001)

                    elif self.callback:
                        # Un-parsed line — still show in raw feed
                        self.callback(None, None, raw_line)

        except Exception as exc:
            print(f"[LogReader] Error: {exc}")
        finally:
            self._running = False

    @staticmethod
    def _extract_utc_seconds(stype, data):
        """
        Pull the UTC time string from a sentence and convert to
        seconds-since-midnight for pacing.
        """
        if stype in ('GGA', 'GLL', 'GNS', 'HPR', 'GST', 'ZDA'):
            time_str = data.get('utc_time', '')
        else:
            return None

        if time_str and len(time_str) >= 6:
            try:
                hh = int(time_str[0:2])
                mm = int(time_str[2:4])
                ss = float(time_str[4:])
                return hh * 3600 + mm * 60 + ss
            except ValueError:
                pass
        return None


class LiveStreamReader:
    """
    Live Serial Port / UDP socket reader.
    Streams live NMEA sentences directly to the GUI via callback
    and optionally logs raw data as-is to a timestamped log file.
    """

    def __init__(self, callback=None):
        self.parser = NMEAParser()
        self.callback = callback
        self._thread = None
        self._running = False
        self._file_handle = None
        self.log_path = None
        self.total_lines = 0

    @staticmethod
    def get_com_ports():
        if not HAS_PYSERIAL:
            return []
        try:
            return [p.device for p in serial.tools.list_ports.comports()]
        except Exception:
            return []

    def start_serial(self, port='COM1', baud=4800, log_path=None):
        self.stop()
        self._running = True
        self.log_path = log_path
        if log_path:
            try:
                self._file_handle = open(log_path, 'a', encoding='utf-8', errors='ignore')
            except Exception as e:
                print(f"[LiveStreamReader] Error opening log file: {e}")
        self._thread = threading.Thread(
            target=self._read_serial_loop,
            args=(port, baud),
            daemon=True
        )
        self._thread.start()

    def start_udp(self, udp_port=10110, log_path=None):
        self.stop()
        self._running = True
        self.log_path = log_path
        if log_path:
            try:
                self._file_handle = open(log_path, 'a', encoding='utf-8', errors='ignore')
            except Exception as e:
                print(f"[LiveStreamReader] Error opening log file: {e}")
        self._thread = threading.Thread(
            target=self._read_udp_loop,
            args=(udp_port,),
            daemon=True
        )
        self._thread.start()

    def stop(self):
        self._running = False
        if self._file_handle:
            try:
                self._file_handle.flush()
                self._file_handle.close()
            except Exception:
                pass
            self._file_handle = None
        self._thread = None

    @property
    def is_running(self):
        return self._running

    def _read_serial_loop(self, port, baud):
        if not HAS_PYSERIAL:
            print("[LiveStreamReader] pyserial is missing")
            self._running = False
            return
        try:
            ser = serial.Serial(port=port, baudrate=baud, timeout=1.0)
            print(f"[LiveStreamReader] Connected to {port} @ {baud} baud.")
            while self._running:
                raw_bytes = ser.readline()
                if raw_bytes:
                    line = raw_bytes.decode('ascii', errors='ignore').strip()
                    if not line:
                        continue
                    if self._file_handle:
                        self._file_handle.write(line + '\n')
                        self._file_handle.flush()
                    self.total_lines += 1
                    res = self.parser.parse(line)
                    if self.callback:
                        if res:
                            stype, data = res
                            self.callback(stype, data, line)
                        else:
                            self.callback(None, None, line)
        except Exception as e:
            print(f"[LiveStreamReader] Serial error: {e}")
        finally:
            self._running = False

    def _read_udp_loop(self, udp_port):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.settimeout(1.0)
        try:
            sock.bind(('0.0.0.0', udp_port))
            print(f"[LiveStreamReader] Listening on UDP port {udp_port}.")
            while self._running:
                try:
                    data, _ = sock.recvfrom(4096)
                    if data:
                        lines = data.decode('ascii', errors='ignore').splitlines()
                        for line in lines:
                            line = line.strip()
                            if not line:
                                continue
                            if self._file_handle:
                                self._file_handle.write(line + '\n')
                                self._file_handle.flush()
                            self.total_lines += 1
                            res = self.parser.parse(line)
                            if self.callback:
                                if res:
                                    stype, data = res
                                    self.callback(stype, data, line)
                                else:
                                    self.callback(None, None, line)
                except socket.timeout:
                    continue
        except Exception as e:
            print(f"[LiveStreamReader] UDP error: {e}")
        finally:
            sock.close()
            self._running = False
