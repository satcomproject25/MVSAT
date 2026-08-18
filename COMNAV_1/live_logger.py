"""
COMNAV — Real-Time Live NMEA Data Logger
========================================
Captures raw NMEA 0183 & proprietary ComNav data directly from hardware interfaces
(Serial COM port, UDP Network stream, or TCP Socket) and records raw lines exactly 
as received into time-stamped text log files (.txt / .log).

Usage Examples:
---------------
1. List available serial COM ports:
   python live_logger.py --list-ports

2. Log from Serial Port (e.g., COM3 @ 4800 baud):
   python live_logger.py --port COM3 --baud 4800

3. Log from High-Speed Serial Port (e.g., COM4 @ 115200 baud):
   python live_logger.py --port COM4 --baud 115200

4. Log from UDP Network Stream (e.g., port 10110):
   python live_logger.py --udp 10110

5. Specify Custom Log File output:
   python live_logger.py --port COM3 --baud 4800 --output my_custom_log.txt
"""

import sys
import os
import time
import argparse
import socket
import threading
from datetime import datetime

try:
    import serial
    import serial.tools.list_ports
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False

# Try importing NMEAParser if available in the same directory
try:
    from nmea_parser import NMEAParser
    parser_instance = NMEAParser()
except ImportError:
    parser_instance = None


def list_com_ports():
    """List all available serial hardware ports on the system."""
    if not HAS_PYSERIAL:
        print("[!] Error: 'pyserial' package is required for serial port logging.")
        print("    Install it via: pip install pyserial")
        return []
    
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        print("No serial ports found on this system.")
        return []
    
    print("\nAvailable Serial COM Ports:")
    print("---------------------------")
    for p in ports:
        desc = f" - {p.device}: {p.description}"
        if p.hwid and p.hwid != 'n/a':
            desc += f" [{p.hwid}]"
        print(desc)
    print()
    return ports


class NMEALiveLogger:
    """Handles raw logging from Serial, UDP, or TCP interfaces to text log files."""

    def __init__(self, mode='serial', port='COM1', baud=4800, udp_port=10110, tcp_host='127.0.0.1', tcp_port=10110, output_path=None, verbose=True):
        self.mode = mode.lower()
        self.port = port
        self.baud = baud
        self.udp_port = udp_port
        self.tcp_host = tcp_host
        self.tcp_port = tcp_port
        self.verbose = verbose
        
        # Setup output log file path
        if not output_path:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            log_dir = os.path.dirname(os.path.abspath(__file__))
            parent_dir = os.path.dirname(log_dir)
            self.output_path = os.path.join(parent_dir, f"COMNAV_live_{timestamp}.log")
        else:
            self.output_path = os.path.abspath(output_path)
            
        self.is_running = False
        self.total_lines = 0
        self.total_bytes = 0
        self.valid_sentences = 0
        self.start_time = None
        self._file_handle = None

    def start(self):
        """Start the live logging loop."""
        self.is_running = True
        self.start_time = time.time()
        
        print("\n=======================================================")
        print("⚓ COMNAV LIVE RAW DATA LOGGER")
        print("=======================================================")
        print(f" Mode:            {self.mode.upper()}")
        if self.mode == 'serial':
            print(f" Serial Port:     {self.port}")
            print(f" Baud Rate:       {self.baud} baud")
        elif self.mode == 'udp':
            print(f" UDP Listening:   0.0.0.0:{self.udp_port}")
        elif self.mode == 'tcp':
            print(f" TCP Target:      {self.tcp_host}:{self.tcp_port}")
            
        print(f" Target Log File: {self.output_path}")
        print(" Status:          LOGGING RAW DATA AS RECEIVED...")
        print(" Press Ctrl+C to stop logging at any time.")
        print("=======================================================\n")

        # Open log file for append / write
        try:
            self._file_handle = open(self.output_path, 'a', encoding='utf-8', errors='ignore')
        except Exception as e:
            print(f"[!] Error opening log file '{self.output_path}': {e}")
            return

        try:
            if self.mode == 'serial':
                self._run_serial_logger()
            elif self.mode == 'udp':
                self._run_udp_logger()
            elif self.mode == 'tcp':
                self._run_tcp_logger()
            else:
                print(f"[!] Unknown mode: {self.mode}")
        except KeyboardInterrupt:
            print("\n[!] Logging stopped by user (Ctrl+C).")
        finally:
            self.stop()

    def stop(self):
        """Close connections and finalize log file."""
        self.is_running = False
        if self._file_handle:
            try:
                self._file_handle.flush()
                self._file_handle.close()
            except Exception:
                pass
            self._file_handle = None
            
        elapsed = time.time() - self.start_time if self.start_time else 0.0
        rate = self.total_lines / elapsed if elapsed > 0 else 0.0
        
        print("\n=======================================================")
        print("📊 LIVE LOGGING SUMMARY")
        print("=======================================================")
        print(f" Total Elapsed Time:   {elapsed:.1f} seconds")
        print(f" Total Raw Lines Saved:{self.total_lines:,}")
        print(f" Total Data Volume:    {self.total_bytes / 1024:.2f} KB ({self.total_bytes:,} bytes)")
        print(f" Average Data Rate:    {rate:.1f} lines/sec")
        print(f" Saved File:           {self.output_path}")
        print("=======================================================\n")

    def _log_line(self, line_str):
        """Write raw line to log file and update counters."""
        line_str = line_str.rstrip('\r\n')
        if not line_str:
            return
            
        # Write exact raw line with standard CRLF newline
        self._file_handle.write(line_str + '\n')
        self._file_handle.flush() # Ensure real-time persistence
        
        self.total_lines += 1
        self.total_bytes += len(line_str) + 1
        
        # Real-time console preview
        if self.verbose:
            stype = "NMEA"
            if parser_instance:
                res = parser_instance.parse(line_str)
                if res:
                    stype = res[0]
                    self.valid_sentences += 1
                    
            print(f"\r[{datetime.now().strftime('%H:%M:%S')}] Saved #{self.total_lines:06d} | [{stype:5s}] | {line_str[:70]}", end='', flush=True)

    def _run_serial_logger(self):
        """Log raw data from a Serial COM port."""
        if not HAS_PYSERIAL:
            print("[!] Error: 'pyserial' package is not installed.")
            return
            
        try:
            ser = serial.Serial(
                port=self.port,
                baudrate=self.baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1.0
            )
        except serial.SerialException as exc:
            print(f"[!] Serial Port Error ({self.port}): {exc}")
            return
            
        print(f"[+] Successfully opened serial port {self.port} at {self.baud} baud.\n")
        
        try:
            while self.is_running:
                raw_bytes = ser.readline()
                if raw_bytes:
                    try:
                        line_str = raw_bytes.decode('ascii', errors='ignore')
                        self._log_line(line_str)
                    except Exception:
                        pass
        finally:
            if ser.is_open:
                ser.close()

    def _run_udp_logger(self):
        """Log raw data from a UDP network port."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(('0.0.0.0', self.udp_port))
        sock.settimeout(1.0)
        
        print(f"[+] Listening for raw NMEA UDP data on port {self.udp_port}...\n")
        
        try:
            while self.is_running:
                try:
                    data, addr = sock.recvfrom(4096)
                    if data:
                        lines = data.decode('ascii', errors='ignore').splitlines()
                        for line in lines:
                            self._log_line(line)
                except socket.timeout:
                    continue
        finally:
            sock.close()

    def _run_tcp_logger(self):
        """Log raw data from a TCP network socket."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5.0)
        
        print(f"[+] Connecting to TCP server {self.tcp_host}:{self.tcp_port}...")
        try:
            sock.connect((self.tcp_host, self.tcp_port))
            print(f"[+] Connected to {self.tcp_host}:{self.tcp_port}.\n")
        except Exception as exc:
            print(f"[!] TCP Connection Error: {exc}")
            sock.close()
            return

        sock.settimeout(1.0)
        buffer = ""
        
        try:
            while self.is_running:
                try:
                    data = sock.recv(4096)
                    if not data:
                        print("\n[!] TCP connection closed by remote server.")
                        break
                    buffer += data.decode('ascii', errors='ignore')
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        self._log_line(line)
                except socket.timeout:
                    continue
        finally:
            sock.close()


def main():
    arg_parser = argparse.ArgumentParser(description="COMNAV — Real-Time Live NMEA Data Logger")
    arg_parser.add_argument('--list-ports', action='store_true', help="List available hardware serial COM ports on this machine")
    arg_parser.add_argument('--mode', choices=['serial', 'udp', 'tcp'], default='serial', help="Data source mode (serial, udp, or tcp)")
    arg_parser.add_argument('--port', type=str, default='COM1', help="Serial COM port name (e.g. COM3 or /dev/ttyUSB0)")
    arg_parser.add_argument('--baud', type=int, default=4800, help="Serial port baud rate (4800, 9600, 115200, etc.)")
    arg_parser.add_argument('--udp', type=int, default=10110, help="UDP listening port number")
    arg_parser.add_argument('--tcp-host', type=str, default='127.0.0.1', help="TCP server hostname/IP")
    arg_parser.add_argument('--tcp-port', type=int, default=10110, help="TCP server port number")
    arg_parser.add_argument('--output', '-o', type=str, default=None, help="Custom output log file path")
    arg_parser.add_argument('--quiet', '-q', action='store_true', help="Disable live console sentence preview")
    
    args = arg_parser.parse_args()
    
    if args.list_ports:
        list_com_ports()
        return

    logger = NMEALiveLogger(
        mode=args.mode,
        port=args.port,
        baud=args.baud,
        udp_port=args.udp,
        tcp_host=args.tcp_host,
        tcp_port=args.tcp_port,
        output_path=args.output,
        verbose=not args.quiet
    )
    
    logger.start()


if __name__ == '__main__':
    main()
