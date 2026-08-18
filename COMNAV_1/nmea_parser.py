"""
COMNAV — NMEA 0183 Parser Module
Parses all relevant NMEA sentence types from ComNav gyrocompass/GPS.
Supports: GGA, GLL, GNS, HDT, HDG, HDM, THS, HPR, ROT, VTG, HEV,
          ZDA, GSA, GST, GSV, HBT, ALC, Truncated GLL
"""

from typing import List, Tuple, Dict, Any, Optional

class NMEAParser:
    """Parses NMEA 0183 sentences into structured data dictionaries."""

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    @staticmethod
    def validate_checksum(sentence: str) -> bool:
        """Validate the NMEA checksum (*XX) at the end of a sentence."""
        if '*' not in sentence:
            return False
        data, checksum = sentence.rsplit('*', 1)
        if data.startswith('$'):
            data = data[1:]
        calculated = 0
        for char in data:
            calculated ^= ord(char)
        try:
            return calculated == int(checksum[:2], 16)
        except ValueError:
            return False

    @staticmethod
    def nmea_to_decimal(value: str, direction: str) -> Optional[float]:
        """Convert NMEA lat/lon (DDMM.MMMMM) to decimal degrees."""
        if not value:
            return None
        try:
            deg_digits = 2 if direction in ('N', 'S') else 3
            degrees = float(value[:deg_digits])
            minutes = float(value[deg_digits:])
            decimal = degrees + minutes / 60.0
            if direction in ('S', 'W'):
                decimal = -decimal
            return decimal
        except (ValueError, IndexError):
            return None

    @staticmethod
    def format_lat_lon(value: str, direction: str) -> str:
        """Format NMEA lat/lon as degrees and decimal-minutes string."""
        if not value:
            return "---"
        try:
            deg_digits = 2 if direction in ('N', 'S') else 3
            degrees = int(value[:deg_digits])
            minutes = float(value[deg_digits:])
            return f"{degrees:>3d}° {minutes:08.5f}' {direction}"
        except (ValueError, IndexError):
            return "---"

    def parse(self, sentence: str) -> Optional[Tuple[str, Dict[str, Any]]]:
        """
        Parse a single NMEA sentence.

        Returns
        -------
        tuple (sentence_type: str, data: dict)  on success
        None                                     on failure / unrecognised
        """
        sentence = sentence.strip()
        if not sentence:
            return None

        # Handle truncated lines missing leading sentence ID (e.g. 1302.16641,N,07730.66512,E,113031.62,A,A*6D)
        if not sentence.startswith('$'):
            fields = sentence.split('*')[0].split(',')
            if len(fields) >= 5 and len(fields[4]) >= 6 and fields[4].replace('.', '', 1).isdigit():
                try:
                    mm = int(fields[4][2:4])
                    if mm < 60:
                        lat_raw = fields[0]
                        lat_dir = fields[1]
                        lon_raw = fields[2]
                        lon_dir = fields[3]
                        return ('GLL', {
                            'latitude':      lat_raw,
                            'lat_dir':       lat_dir,
                            'longitude':     lon_raw,
                            'lon_dir':       lon_dir,
                            'utc_time':      fields[4],
                            'lat_formatted': NMEAParser.format_lat_lon(lat_raw, lat_dir),
                            'lon_formatted': NMEAParser.format_lat_lon(lon_raw, lon_dir),
                            'lat_decimal':   NMEAParser.nmea_to_decimal(lat_raw, lat_dir),
                            'lon_decimal':   NMEAParser.nmea_to_decimal(lon_raw, lon_dir),
                        })
                except (ValueError, IndexError):
                    pass
            return None

        # Strip checksum for field splitting
        data_part = sentence.split('*')[0] if '*' in sentence else sentence
        fields = data_part.split(',')
        msg_id = fields[0]

        try:
            handler = self._DISPATCH.get(msg_id)
            if handler:
                return handler(self, fields)
            # Proprietary ComNav HPR
            if msg_id == '$PCMN' and len(fields) > 1 and fields[1] == 'HPR':
                return self._parse_hpr(fields)
        except (IndexError, ValueError):
            return None
        return None

    # ------------------------------------------------------------------ #
    #  Private parsers                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _safe_float(fields, idx, default=None):
        """Safely extract a float from *fields[idx]*. Returns None for empty strings."""
        try:
            val = fields[idx] if len(fields) > idx else ''
            return float(val) if val != '' else default
        except (ValueError, IndexError):
            return default

    @staticmethod
    def _safe_int(fields, idx, default=None):
        """Safely extract an int from *fields[idx]*. Returns None for empty strings."""
        try:
            val = fields[idx] if len(fields) > idx else ''
            return int(val) if val != '' else default
        except (ValueError, IndexError):
            return default

    @staticmethod
    def _safe_str(fields, idx, default=''):
        return fields[idx] if len(fields) > idx else default

    # --- GGA ------------------------------------------------------------- #
    def _parse_gga(self, f):
        """$GPGGA — GPS Fix Data."""
        lat_raw = self._safe_str(f, 2)
        lat_dir = self._safe_str(f, 3, 'N')
        lon_raw = self._safe_str(f, 4)
        lon_dir = self._safe_str(f, 5, 'E')
        return ('GGA', {
            'utc_time':       self._safe_str(f, 1),
            'latitude':       lat_raw,
            'lat_dir':        lat_dir,
            'longitude':      lon_raw,
            'lon_dir':        lon_dir,
            'fix_quality':    self._safe_int(f, 6, 0),
            'num_satellites': self._safe_int(f, 7, 0),
            'hdop':           self._safe_float(f, 8, 0.0),
            'altitude':       self._safe_float(f, 9, 0.0),
            'alt_unit':       self._safe_str(f, 10, 'M'),
            'geoid_sep':      self._safe_float(f, 11, 0.0),
            'lat_formatted':  NMEAParser.format_lat_lon(lat_raw, lat_dir),
            'lon_formatted':  NMEAParser.format_lat_lon(lon_raw, lon_dir),
            'lat_decimal':    NMEAParser.nmea_to_decimal(lat_raw, lat_dir),
            'lon_decimal':    NMEAParser.nmea_to_decimal(lon_raw, lon_dir),
        })

    # --- GLL ------------------------------------------------------------- #
    def _parse_gll(self, f):
        """$GPGLL — Geographic Position."""
        lat_raw = self._safe_str(f, 1)
        lat_dir = self._safe_str(f, 2, 'N')
        lon_raw = self._safe_str(f, 3)
        lon_dir = self._safe_str(f, 4, 'E')
        return ('GLL', {
            'latitude':      lat_raw,
            'lat_dir':       lat_dir,
            'longitude':     lon_raw,
            'lon_dir':       lon_dir,
            'utc_time':      self._safe_str(f, 5),
            'status':        self._safe_str(f, 6),
            'lat_formatted': NMEAParser.format_lat_lon(lat_raw, lat_dir),
            'lon_formatted': NMEAParser.format_lat_lon(lon_raw, lon_dir),
            'lat_decimal':   NMEAParser.nmea_to_decimal(lat_raw, lat_dir),
            'lon_decimal':   NMEAParser.nmea_to_decimal(lon_raw, lon_dir),
        })

    # --- GNS ------------------------------------------------------------- #
    def _parse_gns(self, f):
        """$GPGNS — GNSS Fix Data."""
        return ('GNS', {
            'utc_time':       self._safe_str(f, 1),
            'latitude':       self._safe_str(f, 2),
            'lat_dir':        self._safe_str(f, 3),
            'longitude':      self._safe_str(f, 4),
            'lon_dir':        self._safe_str(f, 5),
            'mode':           self._safe_str(f, 6),
            'num_satellites': self._safe_int(f, 7, 0),
            'hdop':           self._safe_float(f, 8, 0.0),
            'altitude':       self._safe_float(f, 9, 0.0),
            'geoid_sep':      self._safe_float(f, 10, 0.0),
        })

    # --- HDT ------------------------------------------------------------- #
    def _parse_hdt(self, f):
        """$GPHDT — True Heading."""
        val = self._safe_str(f, 1)
        heading = float(val) if val != '' else None
        return ('HDT', {
            'heading': heading,
            'true':    self._safe_str(f, 2, 'T'),
        })

    # --- HDG ------------------------------------------------------------- #
    def _parse_hdg(self, f):
        """$GPHDG — Heading, Deviation & Variation."""
        val = self._safe_str(f, 1)
        heading = float(val) if val != '' else None
        return ('HDG', {
            'heading':   heading,
            'deviation': self._safe_float(f, 2, 0.0),
            'dev_dir':   self._safe_str(f, 3),
            'variation': self._safe_float(f, 4, 0.0),
            'var_dir':   self._safe_str(f, 5),
        })

    # --- HDM ------------------------------------------------------------- #
    def _parse_hdm(self, f):
        """$GPHDM — Magnetic Heading."""
        val = self._safe_str(f, 1)
        heading = float(val) if val != '' else None
        return ('HDM', {
            'heading':  heading,
            'magnetic': self._safe_str(f, 2, 'M'),
        })

    # --- THS ------------------------------------------------------------- #
    def _parse_ths(self, f):
        """$GPTHS — True Heading with Status."""
        val = self._safe_str(f, 1)
        heading = float(val) if val != '' else None
        return ('THS', {
            'heading': heading,
            'mode':    self._safe_str(f, 2, 'A'),
            'status':  self._safe_str(f, 2, 'A'),
        })

    # --- Proprietary $PCMN,HPR -------------------------------------------- #
    def _parse_hpr(self, f):
        """$PCMN,HPR — ComNav Heading, Pitch, Roll."""
        val_hdg = self._safe_str(f, 3)
        heading = float(val_hdg) if val_hdg != '' else None
        return ('HPR', {
            'utc_time': self._safe_str(f, 2),
            'heading':  heading,
            'pitch':    self._safe_float(f, 4, 0.0),
            'roll':     self._safe_float(f, 5, 0.0),
            'status':   self._safe_str(f, 6, 'G'),
        })

    # --- ROT ------------------------------------------------------------- #
    def _parse_rot(self, f):
        """$GPROT — Rate of Turn."""
        return ('ROT', {
            'rate':   self._safe_float(f, 1, 0.0),
            'status': self._safe_str(f, 2, 'A'),
        })

    # --- VTG ------------------------------------------------------------- #
    def _parse_vtg(self, f):
        """$GPVTG — Course Over Ground and Ground Speed."""
        return ('VTG', {
            'cog_true':  self._safe_float(f, 1, 0.0),
            'cog_mag':   self._safe_float(f, 3, 0.0),
            'sog_knots': self._safe_float(f, 5, 0.0),
            'sog_kph':   self._safe_float(f, 7, 0.0),
            'mode':      self._safe_str(f, 9, 'A'),
        })

    # --- HEV ------------------------------------------------------------- #
    def _parse_hev(self, f):
        """$GPHEV / $PCMN,HEV — Heave."""
        return ('HEV', {
            'heave': self._safe_float(f, 1, 0.0),
        })

    # --- ZDA ------------------------------------------------------------- #
    def _parse_zda(self, f):
        """$GPZDA — Time & Date."""
        return ('ZDA', {
            'utc_time': self._safe_str(f, 1),
            'day':      self._safe_int(f, 2, 0),
            'month':    self._safe_int(f, 3, 0),
            'year':     self._safe_int(f, 4, 0),
            'tz_hours': self._safe_int(f, 5, 0),
            'tz_mins':  self._safe_int(f, 6, 0),
        })

    # --- GSA ------------------------------------------------------------- #
    def _parse_gsa(self, f):
        """$GPGSA — GPS DOP and Active Satellites."""
        active_prns = []
        for i in range(3, min(15, len(f))):
            prn_str = self._safe_str(f, i)
            if prn_str and prn_str.isdigit():
                active_prns.append(int(prn_str))

        fix_mode_map = {1: 'No Fix', 2: '2D Fix', 3: '3D Fix'}
        mode_int = self._safe_int(f, 2, 1)

        return ('GSA', {
            'mode_auto':   self._safe_str(f, 1, 'A'),
            'mode_fix':    mode_int,
            'fix_str':     fix_mode_map.get(mode_int, '3D Fix'),
            'active_prns': active_prns,
            'pdop':        self._safe_float(f, 15, 0.0),
            'hdop':        self._safe_float(f, 16, 0.0),
            'vdop':        self._safe_float(f, 17, 0.0),
        })

    # --- GST ------------------------------------------------------------- #
    def _parse_gst(self, f):
        """$GPGST — GPS Pseudorange Noise Statistics."""
        return ('GST', {
            'utc_time':  self._safe_str(f, 1),
            'lat_error': self._safe_float(f, 6, 0.0),
            'lon_error': self._safe_float(f, 7, 0.0),
            'alt_error': self._safe_float(f, 8, 0.0),
        })

    # --- GSV ------------------------------------------------------------- #
    def _parse_gsv(self, f):
        """$GPGSV / $GLGSV / $GNGSV — Satellites in View."""
        sats_info = []
        num_fields = len(f)
        for i in range(4, num_fields - 3, 4):
            prn = self._safe_str(f, i)
            if prn and prn.isdigit():
                elev = self._safe_float(f, i + 1, 0)
                azim = self._safe_float(f, i + 2, 0)
                snr = self._safe_float(f, i + 3, 0)
                sats_info.append({
                    'prn': int(prn),
                    'elev': elev,
                    'azim': azim,
                    'snr': snr
                })

        return ('GSV', {
            'total_msgs': self._safe_int(f, 1, 1),
            'msg_num':    self._safe_int(f, 2, 1),
            'sats_in_vw': self._safe_int(f, 3, 0),
            'satellites': sats_info,
        })

    # --- RMC ------------------------------------------------------------- #
    def _parse_rmc(self, f):
        """$GPRMC / $GNRMC — Recommended Minimum Specific GNSS Data."""
        lat_raw = self._safe_str(f, 3)
        lat_dir = self._safe_str(f, 4, 'N')
        lon_raw = self._safe_str(f, 5)
        lon_dir = self._safe_str(f, 6, 'E')
        return ('RMC', {
            'utc_time':      self._safe_str(f, 1),
            'status':        self._safe_str(f, 2, 'V'),
            'latitude':      lat_raw,
            'lat_dir':       lat_dir,
            'longitude':     lon_raw,
            'lon_dir':       lon_dir,
            'sog_knots':     self._safe_float(f, 7, 0.0),
            'cog_true':      self._safe_float(f, 8, 0.0),
            'date':          self._safe_str(f, 9),
            'mag_var':       self._safe_float(f, 10, 0.0),
            'mag_var_dir':   self._safe_str(f, 11),
            'lat_formatted': NMEAParser.format_lat_lon(lat_raw, lat_dir),
            'lon_formatted': NMEAParser.format_lat_lon(lon_raw, lon_dir),
            'lat_decimal':   NMEAParser.nmea_to_decimal(lat_raw, lat_dir),
            'lon_decimal':   NMEAParser.nmea_to_decimal(lon_raw, lon_dir),
        })

    # --- DTM ------------------------------------------------------------- #
    def _parse_dtm(self, f):
        """$GPDTM / $GNDTM — Datum Reference."""
        return ('DTM', {
            'local_datum':  self._safe_str(f, 1),
            'lat_offset':   self._safe_float(f, 3, 0.0),
            'lat_offset_ns': self._safe_str(f, 4),
            'lon_offset':   self._safe_float(f, 5, 0.0),
            'lon_offset_ew': self._safe_str(f, 6),
            'alt_offset':   self._safe_float(f, 7, 0.0),
            'ref_datum':    self._safe_str(f, 8),
        })

    # --- HBT ------------------------------------------------------------- #
    def _parse_hbt(self, f):
        """$GPHBT — Heartbeat Supervision Sentence."""
        return ('HBT', {
            'interval': self._safe_float(f, 1, 0.0),
            'status':   self._safe_str(f, 2, 'A'),
            'seq_id':   self._safe_str(f, 3),
        })

    # --- ALC ------------------------------------------------------------- #
    def _parse_alc(self, f):
        """$GPALC — Cyclic Alert Command."""
        return ('ALC', {
            'num_sentences': self._safe_int(f, 1, 0),
            'sentence_num':  self._safe_int(f, 2, 0),
            'raw_fields':    f[3:] if len(f) > 3 else [],
        })

    # --- ALF ------------------------------------------------------------- #
    def _parse_alf(self, f):
        """$GPALF — Alert Sentence (GNSS HDG fault, etc.)."""
        return ('ALF', {
            'total_sentences': self._safe_int(f, 1, 0),
            'sentence_num':    self._safe_int(f, 2, 0),
            'seq_id':          self._safe_int(f, 3, 0),
            'utc_time':        self._safe_str(f, 4),
            'category':        self._safe_str(f, 5),
            'priority':        self._safe_str(f, 6),
            'state':           self._safe_str(f, 7),
            'manufacturer_id': self._safe_str(f, 9),
            'alert_id':        self._safe_int(f, 10, 0),
            'alert_instance':  self._safe_int(f, 11, 0),
            'revision':        self._safe_int(f, 12, 0),
            'escalation':      self._safe_int(f, 13, 0),
            'text':            self._safe_str(f, 14) if len(f) > 14 else '',
        })

    # Dispatch Table
    _DISPATCH = {
        '$GPGGA': _parse_gga,
        '$GNGGA': _parse_gga,
        '$GPGLL': _parse_gll,
        '$GNGLL': _parse_gll,
        '$GPGNS': _parse_gns,
        '$GNGNS': _parse_gns,
        '$GPHDT': _parse_hdt,
        '$GNHDT': _parse_hdt,
        '$GPHDG': _parse_hdg,
        '$GPHDM': _parse_hdm,
        '$GPTHS': _parse_ths,
        '$GNTHS': _parse_ths,
        '$GPROT': _parse_rot,
        '$GPVTG': _parse_vtg,
        '$GNVTG': _parse_vtg,
        '$GPHEV': _parse_hev,
        '$GPZDA': _parse_zda,
        '$GNZDA': _parse_zda,
        '$GPGSA': _parse_gsa,
        '$GNGSA': _parse_gsa,
        '$GLGSA': _parse_gsa,
        '$GPGST': _parse_gst,
        '$GPGSV': _parse_gsv,
        '$GLGSV': _parse_gsv,
        '$GNGSV': _parse_gsv,
        '$GPRMC': _parse_rmc,
        '$GNRMC': _parse_rmc,
        '$GPDTM': _parse_dtm,
        '$GNDTM': _parse_dtm,
        '$GPHBT': _parse_hbt,
        '$GPALC': _parse_alc,
        '$GPALF': _parse_alf,
    }

