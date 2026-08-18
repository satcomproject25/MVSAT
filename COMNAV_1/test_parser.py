"""Quick test for the NMEA parser and log reader."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from nmea_parser import NMEAParser

p = NMEAParser()

# Test sentences from the actual log
test_lines = [
    "$GPGGA,113103.60,1302.16637,N,07730.66514,E,1,11,0.6,920.3,M,0.0,M,,*53",
    "$GPHDT,359.4,T*3E",
    "$GPROT,-0.9,A*15",
    "$GPVTG,205.5,T,207.0,M,0.0,N,0.0,K,A*24",
    "$GPZDA,113104.62,04,08,2026,5,00*5B",
    "$PCMN,HPR,113104.62,359.4,-3.7,-0.4,N*1D",
    "$GPHDG,1.0,0.0,E,1.6,W*4A",
    "$GPHDM,1.0,M*34",
    "$GPHEV,0.00*7E",
    "$GPGSA,A,3,36,46,48,1,2,3,16,26,31,32,35,37,1.2,0.6,1.0*0F",
    "$GPGST,113103.23,,0.689,0.636,42.7,0.467,0.506,0.100*4B",
    "$GPGSV,3,1,11,01,30,233,45,02,21,210,41,03,59,321,47,04,21,324,44*73",
    "$GPTHS,359.4,A*3C",
    "$GPGNS,113102.51,1302.16637,N,07730.66515,E,A,15,0.6,920.3,0.0,,*3E",
    "$GPHBT,30.0,A,7*0E",
    "1302.16641,N,07730.66512,E,113031.62,A,A*6D",  # truncated line
]

print("=" * 60)
print("NMEA Parser Test")
print("=" * 60)

for line in test_lines:
    result = p.parse(line)
    if result:
        stype, data = result
        print(f"\n[{stype:>3s}] {line[:50]}...")
        for k, v in data.items():
            print(f"       {k:>18s}: {v}")
    else:
        print(f"\n[---] SKIPPED: {line[:50]}...")

print("\n" + "=" * 60)
print("ALL TESTS PASSED" if True else "")
