"""
COMNAV — Gyrocompass Data Viewer GUI
A professional dark-themed marine instrument dashboard built with pure Tkinter.
Displays all NMEA 0183 data fields from a ComNav gyrocompass / GNSS receiver.
Supports real-time live serial / UDP streaming, raw data logging, and interactive plotting.
"""

import tkinter as tk
from tkinter import filedialog, ttk, messagebox
import math
import queue
import os
from datetime import datetime
from log_reader import LiveStreamReader


# ===================================================================== #
#  DESIGN TOKENS                                                         #
# ===================================================================== #

COLORS = {
    'bg':           '#0a0e1a',
    'card':         '#111827',
    'card_header':  '#162036',
    'card_border':  '#1e2a45',
    'accent':       '#00d4ff',
    'green':        '#00e676',
    'amber':        '#ffab00',
    'red':          '#ff4444',
    'text':         '#e8eaed',
    'text_dim':     '#8b95a5',
    'text_label':   '#5a6a7a',
    'compass_ring': '#1e3a5f',
    'compass_tick': '#4a6fa5',
    'compass_minor':'#2a3a4a',
}

FONT_FAMILY      = 'Consolas'
FONT_FAMILY_UI   = 'Segoe UI'
FONT_TITLE       = (FONT_FAMILY_UI, 13, 'bold')
FONT_SECTION     = (FONT_FAMILY_UI, 10, 'bold')
FONT_LABEL       = (FONT_FAMILY_UI, 9)
FONT_VALUE       = (FONT_FAMILY, 13)
FONT_VALUE_BIG   = (FONT_FAMILY, 22, 'bold')
FONT_VALUE_MED   = (FONT_FAMILY, 15, 'bold')
FONT_RAW         = (FONT_FAMILY, 9)
FONT_COMPASS_LBL = (FONT_FAMILY, 11, 'bold')
FONT_COMPASS_DEG = (FONT_FAMILY, 7)
FONT_COMPASS_HDG = (FONT_FAMILY, 18, 'bold')


# ===================================================================== #
#  COMPASS WIDGET                                                        #
# ===================================================================== #

class CompassWidget(tk.Canvas):
    """Custom rotating-card heading compass indicator."""

    def __init__(self, parent, size=210, **kwargs):
        super().__init__(
            parent, width=size, height=size + 35,
            bg=COLORS['card'], highlightthickness=0, **kwargs,
        )
        self.size = size
        self.cx = size / 2
        self.cy = size / 2
        self.r  = size / 2 - 18
        self._heading = 0.0
        self._draw()

    # ---- public ------------------------------------------------------ #
    def set_heading(self, heading):
        h = heading % 360
        if abs(h - self._heading) > 0.05:
            self._heading = h
            self._draw()

    # ---- drawing ----------------------------------------------------- #
    def _draw(self):
        self.delete('all')
        cx, cy, r = self.cx, self.cy, self.r
        hdg = self._heading

        # Outer glow ring
        self.create_oval(cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4,
                         outline=COLORS['compass_ring'], width=1)
        # Main ring
        self.create_oval(cx - r, cy - r, cx + r, cy + r,
                         outline=COLORS['compass_tick'], width=2)

        # Rotating tick marks & labels
        for deg in range(0, 360, 5):
            a = math.radians(deg - hdg - 90)
            cos_a, sin_a = math.cos(a), math.sin(a)

            if deg % 30 == 0:
                # Major tick
                self.create_line(
                    cx + r * cos_a,       cy + r * sin_a,
                    cx + (r - 16) * cos_a, cy + (r - 16) * sin_a,
                    fill=COLORS['compass_tick'], width=2,
                )
                # Cardinal / degree labels
                lr = r - 28
                lx = cx + lr * cos_a
                ly = cy + lr * sin_a
                lbl = {0: 'N', 90: 'E', 180: 'S', 270: 'W'}.get(deg, f"{deg:03d}")
                color = COLORS['red'] if deg == 0 else (
                    COLORS['accent'] if deg in (90, 180, 270) else COLORS['text_dim'])
                font = FONT_COMPASS_LBL if deg % 90 == 0 else FONT_COMPASS_DEG
                self.create_text(lx, ly, text=lbl, fill=color, font=font)

            elif deg % 10 == 0:
                # Medium tick
                self.create_line(
                    cx + r * cos_a,       cy + r * sin_a,
                    cx + (r - 10) * cos_a, cy + (r - 10) * sin_a,
                    fill=COLORS['compass_tick'], width=1.5,
                )
            else:
                # Minor tick
                self.create_line(
                    cx + r * cos_a,      cy + r * sin_a,
                    cx + (r - 5) * cos_a, cy + (r - 5) * sin_a,
                    fill=COLORS['compass_minor'], width=1,
                )

        # Top fixed lubber line (orange-red triangle pointing down to card)
        self.create_polygon(
            cx, cy - r - 2,
            cx - 7, cy - r - 14,
            cx + 7, cy - r - 14,
            fill=COLORS['red'], outline=COLORS['red'],
        )

        # Center dot
        self.create_oval(cx - 3, cy - 3, cx + 3, cy + 3,
                         fill=COLORS['accent'], outline='')

        # Digital readout at bottom
        self.create_text(cx, self.size + 15,
                         text=f"{hdg:05.1f}\u00b0",
                         fill=COLORS['accent'], font=FONT_COMPASS_HDG)


# ===================================================================== #
#  HEADING CHART                                                        #
# ===================================================================== #

class HeadingChart(tk.Canvas):
    """
    Time-series line chart for True Heading history with interactive hover crosshairs.
    Supports instant full-dataset plotting and real-time live streaming point additions.
    """

    MARGIN = {'top': 25, 'bottom': 35, 'left': 65, 'right': 25}

    def __init__(self, parent, height=250, stats_callback=None, **kwargs):
        super().__init__(
            parent, height=height, bg=COLORS['card'],
            highlightthickness=0, **kwargs,
        )
        self._height = height
        self._times = []         # UTC seconds
        self._headings = []      # raw degrees (0-360)
        self._unwrapped = []     # unwrapped continuous values
        self.stats_callback = stats_callback

        self.min_hdg = None
        self.max_hdg = None
        self.var_hdg = 0.0

        # Hover state
        self._hover_x = None
        self._redraw_pending = False

        self.bind('<Configure>', lambda e: self._request_draw())
        self.bind('<Motion>', self._on_mouse_move)
        self.bind('<Leave>', self._on_mouse_leave)

    def _on_mouse_move(self, event):
        self._hover_x = event.x
        self._request_draw()

    def _on_mouse_leave(self, event):
        self._hover_x = None
        self._request_draw()

    # ---- public ------------------------------------------------------ #
    def clear(self):
        self._times.clear()
        self._headings.clear()
        self._unwrapped.clear()
        self.min_hdg = None
        self.max_hdg = None
        self.var_hdg = 0.0
        self._hover_x = None
        self.delete('all')

    def load_dataset(self, times, headings, min_hdg, max_hdg, variation):
        """Loads complete dataset and plots history graph."""
        self._times = list(times)
        self._headings = list(headings)
        
        self._unwrapped = []
        if self._headings:
            unw = [self._headings[0]]
            for h in self._headings[1:]:
                prev = unw[-1]
                diff = h - (prev % 360)
                if diff > 180: diff -= 360
                elif diff < -180: diff += 360
                unw.append(prev + diff)
            self._unwrapped = unw

        self.min_hdg = min_hdg
        self.max_hdg = max_hdg
        self.var_hdg = variation

        if self.stats_callback:
            self.stats_callback(min_hdg, max_hdg, variation)

        self._do_draw()

    def add_point(self, utc_sec, heading):
        """Append a (utc_seconds, heading) sample in real-time second-by-second."""
        self._times.append(utc_sec)
        self._headings.append(heading)

        # Unwrap to avoid 360/0 jumps
        if len(self._unwrapped) == 0:
            self._unwrapped.append(heading)
        else:
            prev = self._unwrapped[-1]
            diff = heading - (prev % 360)
            if diff > 180:
                diff -= 360
            elif diff < -180:
                diff += 360
            self._unwrapped.append(prev + diff)

        # Calculate Min / Max / Variation AFTER the first sample
        if len(self._headings) > 1:
            after_first = self._headings[1:]
            unw_after = self._unwrapped[1:]
            u_min = min(unw_after)
            u_max = max(unw_after)
            
            self.min_hdg = after_first[unw_after.index(u_min)]
            self.max_hdg = after_first[unw_after.index(u_max)]
            self.var_hdg = u_max - u_min
        else:
            self.min_hdg = self._headings[0]
            self.max_hdg = self._headings[0]
            self.var_hdg = 0.0

        if self.stats_callback:
            self.stats_callback(self.min_hdg, self.max_hdg, self.var_hdg)

        self._request_draw()

    def _request_draw(self):
        if not self._redraw_pending:
            self._redraw_pending = True
            self.after(200, self._do_draw)

    def _do_draw(self):
        self._redraw_pending = False
        self._draw()

    # ---- helpers ----------------------------------------------------- #
    @staticmethod
    def _sec_to_hms(sec):
        """Convert seconds-since-midnight to HH:MM string."""
        sec = sec % 86400
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        return f"{h:02d}:{m:02d}"

    @staticmethod
    def _sec_to_hms_sec(sec):
        """Convert seconds-since-midnight to HH:MM:SS string."""
        sec = sec % 86400
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = int(sec % 60)
        return f"{h:02d}:{m:02d}:{s:02d}"

    def _downsample(self, times, values, max_px):
        """Reduce to at most *max_px* points using min-max per bucket."""
        n = len(values)
        if n <= max_px or max_px < 4:
            return times, values
        bucket = n / max_px
        out_t, out_v = [], []
        i = 0
        while i < n:
            end = min(int(i + bucket), n)
            chunk = values[int(i):end]
            chunk_t = times[int(i):end]
            if not chunk:
                break
            # Keep min & max from each bucket to preserve peaks
            mn_idx = chunk.index(min(chunk))
            mx_idx = chunk.index(max(chunk))
            for idx in sorted({mn_idx, mx_idx}):
                out_t.append(chunk_t[idx])
                out_v.append(chunk[idx])
            i = end
        return out_t, out_v

    # ---- drawing ----------------------------------------------------- #
    def _draw(self):
        self.delete('all')
        W = self.winfo_width()
        H = self._height
        m = self.MARGIN
        pw = W - m['left'] - m['right']
        ph = H - m['top']  - m['bottom']

        if pw < 40 or ph < 20:
            return

        n = len(self._unwrapped)

        # ---- empty state ---- #
        if n < 2:
            self.create_text(W / 2, H / 2,
                             text='Waiting for heading data\u2026',
                             fill=COLORS['accent'], font=(FONT_FAMILY_UI, 11, 'bold'))
            return

        # ---- X-range (UTC seconds) ---- #
        t_min, t_max = self._times[0], self._times[-1]
        # Handle midnight rollover
        if t_max < t_min:
            t_max += 86400
        t_span = t_max - t_min
        if t_span == 0:
            t_span = 1

        def t_to_px(t):
            t_adj = t if t >= t_min else t + 86400
            return m['left'] + (t_adj - t_min) / t_span * pw

        # ---- Y-range (auto-scale) ---- #
        y_min = min(self._unwrapped) - 1.5
        y_max = max(self._unwrapped) + 1.5
        span_y = y_max - y_min
        if span_y < 5:
            mid = (y_max + y_min) / 2
            y_min, y_max = mid - 2.5, mid + 2.5
            span_y = 5

        def y_to_py(v):
            return m['top'] + ph - (v - y_min) / span_y * ph

        # ---- Y grid ---- #
        if span_y <= 5:    ystep = 1
        elif span_y <= 15: ystep = 2
        elif span_y <= 50: ystep = 5
        else:              ystep = 30

        g = int(y_min // ystep) * ystep
        while g <= y_max + ystep:
            if y_min <= g <= y_max:
                py = y_to_py(g)
                self.create_line(m['left'], py, W - m['right'], py,
                                 fill=COLORS['card_border'], width=1, dash=(3, 3))
                self.create_text(m['left'] - 10, py,
                                 text=f"{g % 360:.0f}\u00b0",
                                 fill=COLORS['text'],
                                 font=(FONT_FAMILY, 9, 'bold'), anchor='e')
            g += ystep

        # ---- X grid & UTC time labels ---- #
        if t_span <= 300:       xstep = 60        # every 1 min
        elif t_span <= 1800:    xstep = 300       # every 5 min
        elif t_span <= 7200:    xstep = 600       # every 10 min
        elif t_span <= 14400:   xstep = 1800      # every 30 min
        else:                   xstep = 3600      # every 1 h

        gt = int(t_min // xstep + 1) * xstep
        while gt <= t_max:
            px = t_to_px(gt)
            self.create_line(px, m['top'], px, H - m['bottom'],
                             fill=COLORS['card_border'], width=1, dash=(2, 4))
            self.create_text(px, H - m['bottom'] + 15,
                             text=self._sec_to_hms(gt),
                             fill=COLORS['accent'],
                             font=(FONT_FAMILY, 9, 'bold'))
            gt += xstep

        # ---- axes ---- #
        self.create_line(m['left'], m['top'], m['left'], H - m['bottom'],
                         fill=COLORS['compass_tick'], width=1.5)
        self.create_line(m['left'], H - m['bottom'],
                         W - m['right'], H - m['bottom'],
                         fill=COLORS['compass_tick'], width=1.5)

        # X-axis label (UTC TIME)
        self.create_text(W / 2, H - 10, text='UTC TIME',
                         fill=COLORS['text_dim'], font=(FONT_FAMILY_UI, 9, 'bold'))

        # ---- downsample & draw trace ---- #
        ds_t, ds_v = self._downsample(self._times, self._unwrapped, pw)

        points = []
        for t, v in zip(ds_t, ds_v):
            points.extend([t_to_px(t), y_to_py(v)])

        if len(points) >= 4:
            self.create_line(*points, fill=COLORS['accent'], width=2,
                             smooth=True, joinstyle=tk.ROUND)

        # ---- latest value badge ---- #
        last_val = self._headings[-1]
        last_px = t_to_px(self._times[-1])
        last_py = y_to_py(self._unwrapped[-1])
        self.create_oval(last_px - 4, last_py - 4, last_px + 4, last_py + 4,
                         fill=COLORS['accent'], outline=COLORS['accent'])
        self.create_text(last_px - 10, last_py - 14,
                         text=f"{last_val:.1f}\u00b0", anchor='e',
                         fill=COLORS['accent'],
                         font=(FONT_FAMILY, 9, 'bold'))

        # ---- data count label ---- #
        self.create_text(W - m['right'] - 5, m['top'] + 5,
                         text=f"{len(self._headings):,} pts",
                         fill=COLORS['text_label'],
                         font=FONT_COMPASS_DEG, anchor='ne')

        # ---- INTERACTIVE HOVER OVERLAY ---- #
        if self._hover_x is not None and m['left'] <= self._hover_x <= W - m['right']:
            # Find closest data index by time ratio
            target_t = t_min + (self._hover_x - m['left']) / pw * t_span
            
            idx = 0
            if len(self._times) > 1:
                fraction = (target_t - t_min) / t_span
                approx_i = int(fraction * (len(self._times) - 1))
                approx_i = max(0, min(len(self._times) - 1, approx_i))
                
                best_i = approx_i
                best_diff = abs(self._times[approx_i] - target_t)
                for i in range(max(0, approx_i - 50), min(len(self._times), approx_i + 50)):
                    diff = abs(self._times[i] - target_t)
                    if diff < best_diff:
                        best_diff = diff
                        best_i = i
                idx = best_i

            hov_t = self._times[idx]
            hov_hdg = self._headings[idx]
            hov_u = self._unwrapped[idx]

            hov_px = t_to_px(hov_t)
            hov_py = y_to_py(hov_u)

            # 1. Vertical crosshair line
            self.create_line(hov_px, m['top'], hov_px, H - m['bottom'],
                             fill=COLORS['amber'], width=1.5, dash=(4, 3))
            
            # 2. Horizontal crosshair line
            self.create_line(m['left'], hov_py, W - m['right'], hov_py,
                             fill=COLORS['amber'], width=1, dash=(2, 4))

            # 3. Highlighted marker dot
            self.create_oval(hov_px - 6, hov_py - 6, hov_px + 6, hov_py + 6,
                             fill=COLORS['amber'], outline=COLORS['text'], width=2)

            # 4. Tooltip box
            time_str = self._sec_to_hms_sec(hov_t)
            hdg_str = f"HDG: {hov_hdg:.1f}°"

            # Positioning tooltip near cursor
            bx = hov_px + 15
            by = hov_py - 35
            if bx + 130 > W - m['right']:
                bx = hov_px - 145
            if by < m['top']:
                by = hov_py + 15

            # Tooltip background card
            self.create_rectangle(bx, by, bx + 135, by + 40,
                                   fill=COLORS['card_header'],
                                   outline=COLORS['amber'], width=1.5)

            self.create_text(bx + 10, by + 12, text=f"UTC: {time_str}",
                             fill=COLORS['text'], font=(FONT_FAMILY, 8, 'bold'), anchor='w')
            self.create_text(bx + 10, by + 28, text=hdg_str,
                             fill=COLORS['amber'], font=(FONT_FAMILY, 9, 'bold'), anchor='w')


# ===================================================================== #
#  LIVE HARDWARE DIALOG                                                 #
# ===================================================================== #

class LiveHardwareDialog(tk.Toplevel):
    """Dialog for connecting to live hardware via Serial COM port or UDP stream."""

    def __init__(self, parent, live_reader, on_connect_cb, on_disconnect_cb):
        super().__init__(parent)
        self.title("📡 Live Hardware Connection")
        self.configure(bg=COLORS['bg'])
        self.geometry("460x390")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.live_reader = live_reader
        self.on_connect_cb = on_connect_cb
        self.on_disconnect_cb = on_disconnect_cb

        self._build_ui()

    def _build_ui(self):
        # Header
        hdr = tk.Frame(self, bg=COLORS['card_header'], height=40)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        tk.Label(hdr, text="📡 CONNECT TO LIVE COMNAV HARDWARE", bg=COLORS['card_header'],
                 fg=COLORS['accent'], font=(FONT_FAMILY_UI, 11, 'bold')).pack(side=tk.LEFT, padx=15)

        body = tk.Frame(self, bg=COLORS['card'], padx=20, pady=15)
        body.pack(fill=tk.BOTH, expand=True)

        # Mode Selector
        tk.Label(body, text="INTERFACE MODE:", bg=COLORS['card'], fg=COLORS['text_label'],
                 font=FONT_LABEL).grid(row=0, column=0, sticky='w', pady=6)
        
        self.mode_var = tk.StringVar(value="serial")
        mode_frame = tk.Frame(body, bg=COLORS['card'])
        mode_frame.grid(row=0, column=1, sticky='w', pady=6)
        
        tk.Radiobutton(mode_frame, text="Serial Port (COM)", variable=self.mode_var, value="serial",
                       bg=COLORS['card'], fg=COLORS['text'], selectcolor=COLORS['card_header'],
                       activebackground=COLORS['card'], command=self._on_mode_change).pack(side=tk.LEFT, padx=(0, 10))
        tk.Radiobutton(mode_frame, text="UDP Stream", variable=self.mode_var, value="udp",
                       bg=COLORS['card'], fg=COLORS['text'], selectcolor=COLORS['card_header'],
                       activebackground=COLORS['card'], command=self._on_mode_change).pack(side=tk.LEFT)

        # COM Port Dropdown
        tk.Label(body, text="SERIAL PORT:", bg=COLORS['card'], fg=COLORS['text_label'],
                 font=FONT_LABEL).grid(row=1, column=0, sticky='w', pady=6)
        
        ports = self.live_reader.get_com_ports()
        if not ports:
            ports = ['COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6']
            
        self.port_var = tk.StringVar(value=ports[0] if ports else 'COM1')
        self.port_cb = ttk.Combobox(body, textvariable=self.port_var, values=ports, width=15)
        self.port_cb.grid(row=1, column=1, sticky='w', pady=6)

        # Baud Rate Dropdown
        tk.Label(body, text="BAUD RATE:", bg=COLORS['card'], fg=COLORS['text_label'],
                 font=FONT_LABEL).grid(row=2, column=0, sticky='w', pady=6)
        
        bauds = ['4800', '9600', '19200', '38400', '57600', '115200', '460800', '921600']
        self.baud_var = tk.StringVar(value='4800')
        self.baud_cb = ttk.Combobox(body, textvariable=self.baud_var, values=bauds, width=15)
        self.baud_cb.grid(row=2, column=1, sticky='w', pady=6)

        # UDP Port Entry
        tk.Label(body, text="UDP PORT:", bg=COLORS['card'], fg=COLORS['text_label'],
                 font=FONT_LABEL).grid(row=3, column=0, sticky='w', pady=6)
        self.udp_var = tk.StringVar(value='10110')
        self.udp_entry = tk.Entry(body, textvariable=self.udp_var, bg=COLORS['card_header'],
                                  fg=COLORS['accent'], bd=1, width=17, font=FONT_VALUE)
        self.udp_entry.grid(row=3, column=1, sticky='w', pady=6)

        # Record Checkbox
        self.record_var = tk.BooleanVar(value=True)
        rc_cb = tk.Checkbutton(body, text="Record live raw NMEA stream to .log file",
                               variable=self.record_var, bg=COLORS['card'], fg=COLORS['accent'],
                               selectcolor=COLORS['card_header'], activebackground=COLORS['card'])
        rc_cb.grid(row=4, column=0, columnspan=2, sticky='w', pady=(12, 6))

        # Status
        status_txt = "Status: Currently Streaming Live" if self.live_reader.is_running else "Status: Ready to connect"
        status_clr = COLORS['green'] if self.live_reader.is_running else COLORS['text_dim']
        self.status_lbl = tk.Label(body, text=status_txt, bg=COLORS['card'],
                                   fg=status_clr, font=FONT_LABEL)
        self.status_lbl.grid(row=5, column=0, columnspan=2, pady=6)

        # Buttons
        btn_frame = tk.Frame(body, bg=COLORS['card'])
        btn_frame.grid(row=6, column=0, columnspan=2, pady=(15, 0))

        if self.live_reader.is_running:
            tk.Button(btn_frame, text="⏹ Stop Live Stream", bg=COLORS['card_header'], fg=COLORS['red'],
                      font=(FONT_FAMILY_UI, 10, 'bold'), bd=0, padx=15, pady=6, cursor='hand2',
                      command=self._do_disconnect).pack(side=tk.LEFT, padx=5)
        else:
            tk.Button(btn_frame, text="▶ Connect Live Stream", bg=COLORS['card_header'], fg=COLORS['green'],
                      font=(FONT_FAMILY_UI, 10, 'bold'), bd=0, padx=15, pady=6, cursor='hand2',
                      command=self._do_connect).pack(side=tk.LEFT, padx=5)

        tk.Button(btn_frame, text="Close", bg=COLORS['card_header'], fg=COLORS['text_dim'],
                  font=(FONT_FAMILY_UI, 10), bd=0, padx=12, pady=6, cursor='hand2',
                  command=self.destroy).pack(side=tk.LEFT, padx=5)

        self._on_mode_change()

    def _on_mode_change(self):
        mode = self.mode_var.get()
        if mode == 'serial':
            self.port_cb.config(state='normal')
            self.baud_cb.config(state='normal')
            self.udp_entry.config(state='disabled')
        else:
            self.port_cb.config(state='disabled')
            self.baud_cb.config(state='disabled')
            self.udp_entry.config(state='normal')

    def _do_connect(self):
        mode = self.mode_var.get()
        log_path = None
        if self.record_var.get():
            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            log_path = os.path.join(parent_dir, f"COMNAV_live_{ts}.log")

        if mode == 'serial':
            port = self.port_var.get().strip()
            baud = int(self.baud_var.get().strip())
            self.live_reader.start_serial(port=port, baud=baud, log_path=log_path)
            src_str = f"LIVE ({port} @ {baud})"
        else:
            udp_p = int(self.udp_var.get().strip())
            self.live_reader.start_udp(udp_port=udp_p, log_path=log_path)
            src_str = f"LIVE (UDP:{udp_p})"

        if self.on_connect_cb:
            self.on_connect_cb(src_str, log_path)
        self.destroy()

    def _do_disconnect(self):
        self.live_reader.stop()
        if self.on_disconnect_cb:
            self.on_disconnect_cb()
        self.destroy()


# ===================================================================== #
#  MAIN APPLICATION                                                      #
# ===================================================================== #

class COMNAVApp(tk.Tk):
    """COMNAV Gyrocompass Data Viewer — main window."""

    def __init__(self, log_reader=None, live_reader=None):
        super().__init__()
        self.title('COMNAV — Gyrocompass Data Viewer')
        self.configure(bg=COLORS['bg'])
        self.geometry('1280x750')
        self.minsize(900, 500)

        # Thread-safe data queue & playback state
        self.data_queue = queue.Queue()
        self.log_reader = log_reader
        self.live_reader = live_reader if live_reader is not None else LiveStreamReader(callback=self.update_data)

        self._last_utc_sec = 0.0     # track last known UTC for chart X-axis
        self._is_playing = False
        self._current_rec_idx = 0
        self._playback_speed_mult = 10

        self._is_manual_recording = False
        self._manual_record_handle = None
        self._manual_record_file = None
        self._manual_record_lines = 0

        self._build_ui()
        self._poll_queue()

    # ================================================================= #
    #  UI Construction                                                    #
    # ================================================================= #

    def _build_ui(self):
        # Container frame for Canvas + Scrollbar
        container = tk.Frame(self, bg=COLORS['bg'])
        container.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(container, bg=COLORS['bg'], highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=self.canvas.yview)
        
        root = tk.Frame(self.canvas, bg=COLORS['bg'])
        
        root.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        
        window_id = self.canvas.create_window((0, 0), window=root, anchor="nw")

        def _on_canvas_configure(event):
            self.canvas.itemconfig(window_id, width=event.width)

        self.canvas.bind('<Configure>', _on_canvas_configure)
        self.canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Mousewheel binding
        def _on_mousewheel(event):
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        self.bind_all("<MouseWheel>", _on_mousewheel)

        self._build_header(root)

        # 2 × 2 content grid
        grid = tk.Frame(root, bg=COLORS['bg'])
        grid.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        grid.columnconfigure(0, weight=1, uniform='col')
        grid.columnconfigure(1, weight=1, uniform='col')
        grid.rowconfigure(0, weight=1, uniform='row')
        grid.rowconfigure(1, weight=1, uniform='row')

        self._build_position_panel(grid)
        self._build_heading_panel(grid)
        self._build_gps_panel(grid)
        self._build_time_controls_panel(grid)

        self._build_heading_chart(root)
        self._build_raw_feed(root)

    # ---- header ------------------------------------------------------ #
    def _build_header(self, parent):
        bar = tk.Frame(parent, bg=COLORS['card'], height=44)
        bar.pack(fill=tk.X)
        bar.pack_propagate(False)

        tk.Label(bar, text='⚓  COMNAV  GYROCOMPASS DATA VIEWER',
                 bg=COLORS['card'], fg=COLORS['text'],
                 font=FONT_TITLE).pack(side=tk.LEFT, padx=15)

        self.source_label = tk.Label(
            bar, text='SOURCE: —', bg=COLORS['card'],
            fg=COLORS['amber'], font=(FONT_FAMILY, 9, 'bold'))
        self.source_label.pack(side=tk.RIGHT, padx=15)

        self.rec_status_label = tk.Label(
            bar, text='', bg=COLORS['card'],
            fg=COLORS['red'], font=(FONT_FAMILY, 9, 'bold'))
        self.rec_status_label.pack(side=tk.RIGHT, padx=10)

        self.status_dot = tk.Label(
            bar, text='●', bg=COLORS['card'],
            fg=COLORS['green'], font=(FONT_FAMILY, 14))
        self.status_dot.pack(side=tk.RIGHT, padx=(0, 5))

    # ---- card helper ------------------------------------------------- #
    def _card(self, parent, title, row, col):
        card = tk.Frame(parent, bg=COLORS['card'],
                        highlightthickness=1,
                        highlightbackground=COLORS['card_border'])
        card.grid(row=row, column=col, padx=4, pady=4, sticky='nsew')

        hdr = tk.Frame(card, bg=COLORS['card_header'], height=28)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        tk.Label(hdr, text=title, bg=COLORS['card_header'],
                 fg=COLORS['accent'], font=FONT_SECTION).pack(
                     side=tk.LEFT, padx=10)
        return card

    def _val_row(self, parent, label, row):
        r = tk.Frame(parent, bg=COLORS['card'])
        r.grid(row=row, column=0, sticky='ew', padx=10, pady=2)
        r.columnconfigure(0, weight=1)
        tk.Label(r, text=label, bg=COLORS['card'],
                 fg=COLORS['text_label'], font=FONT_LABEL,
                 anchor='w').grid(row=0, column=0, sticky='w')
        w = tk.Label(r, text='---', bg=COLORS['card'],
                     fg=COLORS['text'], font=FONT_VALUE, anchor='e')
        w.grid(row=0, column=1, sticky='e')
        return w

    def _sep(self, parent, row, span=1):
        s = tk.Frame(parent, bg=COLORS['card_border'], height=1)
        s.grid(row=row, column=0, columnspan=span,
               sticky='ew', padx=8, pady=3)

    # ---- position panel (0,0) ---------------------------------------- #
    def _build_position_panel(self, grid):
        c = self._card(grid, '📍  POSITION & NAVIGATION', 0, 0)
        c.columnconfigure(0, weight=1)

        self.v_lat = self._val_row(c, 'LATITUDE',  0)
        self.v_lon = self._val_row(c, 'LONGITUDE', 1)
        self.v_alt = self._val_row(c, 'ALTITUDE',  2)
        self._sep(c, 3)
        self.v_cog     = self._val_row(c, 'COG (TRUE)', 4)
        self.v_cog_m   = self._val_row(c, 'COG (MAG)',  5)
        self.v_sog_kn  = self._val_row(c, 'SOG',        6)
        self.v_sog_kmh = self._val_row(c, 'SOG (km/h)', 7)
        self._sep(c, 8)
        self.v_fix     = self._val_row(c, 'FIX TYPE',   9)
        self.v_sats    = self._val_row(c, 'SATELLITES', 10)

    # ---- heading & attitude panel (0,1) ------------------------------ #
    def _build_heading_panel(self, grid):
        c = self._card(grid, '🧭  HEADING & ATTITUDE', 0, 1)
        c.columnconfigure(0, weight=1)
        c.columnconfigure(1, weight=1)

        # Compass
        cf = tk.Frame(c, bg=COLORS['card'])
        cf.grid(row=0, column=0, columnspan=2, pady=(5, 0))
        self.compass = CompassWidget(cf, size=200)
        self.compass.pack()

        # Heading values
        hf = tk.Frame(c, bg=COLORS['card'])
        hf.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(2, 0))
        hf.columnconfigure(0, weight=1); hf.columnconfigure(1, weight=1)

        for col, (lbl, attr, clr) in enumerate([
            ('HDG (TRUE)', 'v_hdg_t', COLORS['accent']),
            ('HDG (MAG)',  'v_hdg_m', COLORS['text_dim']),
        ]):
            f = tk.Frame(hf, bg=COLORS['card'])
            f.grid(row=0, column=col, padx=10, pady=2)
            tk.Label(f, text=lbl, bg=COLORS['card'],
                     fg=COLORS['text_label'], font=FONT_LABEL).pack()
            w = tk.Label(f, text='---°', bg=COLORS['card'],
                         fg=clr, font=FONT_VALUE_MED)
            w.pack()
            setattr(self, attr, w)

        self._sep(c, 2, 2)

        # Attitude row
        af = tk.Frame(c, bg=COLORS['card'])
        af.grid(row=3, column=0, columnspan=2, sticky='ew')
        for i in range(4):
            af.columnconfigure(i, weight=1)

        items = [
            ('PITCH',  'v_pitch', '---°',     COLORS['amber']),
            ('ROLL',   'v_roll',  '---°',     COLORS['amber']),
            ('ROT',    'v_rot',   '---°/min', COLORS['accent']),
            ('HEAVE',  'v_heave', '--- m',    COLORS['accent']),
        ]
        for i, (lbl, attr, default, clr) in enumerate(items):
            f = tk.Frame(af, bg=COLORS['card'])
            f.grid(row=0, column=i, padx=5, pady=4)
            tk.Label(f, text=lbl, bg=COLORS['card'],
                     fg=COLORS['text_label'], font=FONT_LABEL).pack()
            w = tk.Label(f, text=default, bg=COLORS['card'],
                         fg=clr, font=FONT_VALUE)
            w.pack()
            setattr(self, attr, w)

    # ---- GPS status panel (1,0) -------------------------------------- #
    def _build_gps_panel(self, grid):
        c = self._card(grid, '📡  GPS STATUS', 1, 0)
        c.columnconfigure(0, weight=1)

        # DOP gauges
        df = tk.Frame(c, bg=COLORS['card'])
        df.grid(row=0, column=0, sticky='ew')
        for i in range(3):
            df.columnconfigure(i, weight=1)

        for i, (lbl, attr) in enumerate([
            ('HDOP', 'v_hdop'), ('VDOP', 'v_vdop'), ('PDOP', 'v_pdop'),
        ]):
            f = tk.Frame(df, bg=COLORS['card'])
            f.grid(row=0, column=i, padx=10, pady=6)
            tk.Label(f, text=lbl, bg=COLORS['card'],
                     fg=COLORS['text_label'], font=FONT_LABEL).pack()
            w = tk.Label(f, text='---', bg=COLORS['card'],
                         fg=COLORS['green'], font=FONT_VALUE_MED)
            w.pack()
            setattr(self, attr, w)

        self._sep(c, 1)
        self.v_lat_err = self._val_row(c, 'LAT ERROR', 2)
        self.v_lon_err = self._val_row(c, 'LON ERROR', 3)
        self.v_alt_err = self._val_row(c, 'ALT ERROR', 4)
        self._sep(c, 5)
        self.v_prns    = self._val_row(c, 'ACTIVE PRNs', 6)
        self.v_in_view = self._val_row(c, 'IN VIEW',     7)

    # ---- time & controls panel (1,1) --------------------------------- #
    def _build_time_controls_panel(self, grid):
        c = self._card(grid, '⏱  TIME & CONTROLS', 1, 1)
        c.columnconfigure(0, weight=1)

        # UTC time
        tf = tk.Frame(c, bg=COLORS['card'])
        tf.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 0))
        tk.Label(tf, text='UTC TIME', bg=COLORS['card'],
                 fg=COLORS['text_label'], font=FONT_LABEL).pack()
        self.v_utc = tk.Label(tf, text='--:--:--.--', bg=COLORS['card'],
                              fg=COLORS['accent'], font=FONT_VALUE_BIG)
        self.v_utc.pack(pady=(2, 0))

        tk.Label(tf, text='DATE', bg=COLORS['card'],
                 fg=COLORS['text_label'], font=FONT_LABEL).pack(pady=(8, 0))
        self.v_date = tk.Label(tf, text='--/--/----', bg=COLORS['card'],
                               fg=COLORS['accent'], font=FONT_VALUE_MED)
        self.v_date.pack()

        # Variation / deviation
        self.v_var = self._val_row(c, 'VARIATION', 1)
        self.v_dev = self._val_row(c, 'DEVIATION', 2)

        self._sep(c, 3)

        # Playback buttons
        bf = tk.Frame(c, bg=COLORS['card'])
        bf.grid(row=4, column=0, sticky='ew', padx=10, pady=4)
        btn_box = tk.Frame(bf, bg=COLORS['card'])
        btn_box.pack()

        for text, color, cmd in [
            ('▶ Play',   COLORS['green'], self._on_play),
            ('⏸ Pause',  COLORS['amber'], self._on_pause),
            ('⏹ Stop',   COLORS['red'],   self._on_stop),
        ]:
            tk.Button(btn_box, text=text, bg=COLORS['card_header'], fg=color,
                      font=(FONT_FAMILY_UI, 10), bd=0, padx=12, pady=4,
                      activebackground=COLORS['card_border'],
                      activeforeground=color, cursor='hand2',
                      command=cmd).pack(side=tk.LEFT, padx=3)

        # Speed selector
        sf = tk.Frame(bf, bg=COLORS['card'])
        sf.pack(pady=(8, 0))
        tk.Label(sf, text='SPEED:', bg=COLORS['card'],
                 fg=COLORS['text_label'], font=FONT_LABEL).pack(side=tk.LEFT)
        for spd in ('1x', '2x', '5x', '10x', '50x', 'Max'):
            tk.Button(sf, text=spd, bg=COLORS['card_header'],
                       fg=COLORS['accent'], font=(FONT_FAMILY, 9),
                       bd=0, padx=6, pady=2, cursor='hand2',
                       activebackground=COLORS['accent'],
                       activeforeground=COLORS['bg'],
                       command=lambda s=spd: self._on_speed(s),
                       ).pack(side=tk.LEFT, padx=2)

        # Open file & Live Hardware Connection & Record buttons
        btn_bar = tk.Frame(bf, bg=COLORS['card'])
        btn_bar.pack(pady=(10, 4))

        tk.Button(btn_bar, text='📡  Live Connect',
                  bg=COLORS['card_header'], fg=COLORS['green'],
                  font=(FONT_FAMILY_UI, 10, 'bold'), bd=0, padx=10, pady=5,
                  activebackground=COLORS['card_border'], cursor='hand2',
                  command=self._on_live_hardware_connect).pack(side=tk.LEFT, padx=2)

        self.btn_rec = tk.Button(btn_bar, text='⏺  Start Logging',
                                 bg=COLORS['card_header'], fg=COLORS['amber'],
                                 font=(FONT_FAMILY_UI, 10, 'bold'), bd=0, padx=10, pady=5,
                                 activebackground=COLORS['card_border'], cursor='hand2',
                                 command=self._toggle_manual_recording)
        self.btn_rec.pack(side=tk.LEFT, padx=2)

        tk.Button(btn_bar, text='📂  Open Log File',
                  bg=COLORS['card_header'], fg=COLORS['text'],
                  font=(FONT_FAMILY_UI, 10), bd=0, padx=10, pady=5,
                  activebackground=COLORS['card_border'], cursor='hand2',
                  command=self._on_open_file).pack(side=tk.LEFT, padx=2)

        # Progress
        self.v_progress = tk.Label(bf, text='Lines: 0 / 0',
                                   bg=COLORS['card'], fg=COLORS['text_dim'],
                                   font=FONT_LABEL)
        self.v_progress.pack()

    # ---- heading chart strip ------------------------------------------ #
    def _build_heading_chart(self, parent):
        outer = tk.Frame(parent, bg=COLORS['card_border'],
                         highlightthickness=1,
                         highlightbackground=COLORS['card_border'])
        outer.pack(fill=tk.X, pady=(8, 0))

        hdr = tk.Frame(outer, bg=COLORS['card_header'], height=28)
        hdr.pack(fill=tk.X); hdr.pack_propagate(False)
        tk.Label(hdr, text='📈  TRUE HEADING HISTORY', bg=COLORS['card_header'],
                 fg=COLORS['accent'],
                 font=(FONT_FAMILY_UI, 9, 'bold')).pack(side=tk.LEFT, padx=10)

        # Stat badges on the right side of header
        stats_frame = tk.Frame(hdr, bg=COLORS['card_header'])
        stats_frame.pack(side=tk.RIGHT, padx=10)

        self.v_chart_min = tk.Label(stats_frame, text='MIN: ---°', bg=COLORS['card_header'],
                                    fg=COLORS['green'], font=(FONT_FAMILY, 9, 'bold'))
        self.v_chart_min.pack(side=tk.LEFT, padx=8)

        self.v_chart_max = tk.Label(stats_frame, text='MAX: ---°', bg=COLORS['card_header'],
                                    fg=COLORS['amber'], font=(FONT_FAMILY, 9, 'bold'))
        self.v_chart_max.pack(side=tk.LEFT, padx=8)

        self.v_chart_var = tk.Label(stats_frame, text='VARIATION: ---°', bg=COLORS['card_header'],
                                    fg=COLORS['accent'], font=(FONT_FAMILY, 9, 'bold'))
        self.v_chart_var.pack(side=tk.LEFT, padx=8)

        def update_stats(mn, mx, var):
            if mn is not None:
                self.v_chart_min.config(text=f'MIN: {mn:.1f}°')
            if mx is not None:
                self.v_chart_max.config(text=f'MAX: {mx:.1f}°')
            self.v_chart_var.config(text=f'VARIATION: {var:.1f}°')

        self.heading_chart = HeadingChart(outer, height=250, stats_callback=update_stats)
        self.heading_chart.pack(fill=tk.X, padx=5, pady=3)

    # ---- raw feed strip ---------------------------------------------- #
    def _build_raw_feed(self, parent):
        outer = tk.Frame(parent, bg=COLORS['card_border'],
                         highlightthickness=1,
                         highlightbackground=COLORS['card_border'])
        outer.pack(fill=tk.X, pady=(8, 0))

        hdr = tk.Frame(outer, bg=COLORS['card_header'], height=25)
        hdr.pack(fill=tk.X); hdr.pack_propagate(False)
        tk.Label(hdr, text='📜  RAW NMEA FEED', bg=COLORS['card_header'],
                 fg=COLORS['accent'],
                 font=(FONT_FAMILY_UI, 9, 'bold')).pack(side=tk.LEFT, padx=10)

        self.raw_text = tk.Text(
            outer, height=4, bg=COLORS['card'], fg=COLORS['text_dim'],
            font=FONT_RAW, bd=0, highlightthickness=0, wrap=tk.NONE,
            state=tk.DISABLED, insertbackground=COLORS['accent'],
        )
        self.raw_text.pack(fill=tk.X, padx=5, pady=3)

    # ================================================================= #
    #  Thread-safe data pipeline                                          #
    # ================================================================= #

    def update_data(self, sentence_type, data, raw_line):
        """Called from the reader thread — puts data in the queue."""
        self.data_queue.put((sentence_type, data, raw_line))

    def _poll_queue(self):
        """Drain items efficiently from the queue (runs on main thread)."""
        n = 0
        qsize = self.data_queue.qsize()
        # Adapt batch size based on backlog so high-speed mode never lags or hangs
        max_batch = 500 if qsize > 300 else 120
        
        try:
            while n < max_batch:
                stype, data, raw = self.data_queue.get_nowait()
                self._dispatch(stype, data, raw)
                n += 1
        except queue.Empty:
            pass

        self._flush_raw_buffer(qsize)
        self.after(40, self._poll_queue)

    def _dispatch(self, stype, data, raw):
        if raw:
            self._push_raw(raw)
        if stype is None or data is None:
            return

        handler = {
            'GGA': self._on_gga,
            'GLL': self._on_gll,
            'GNS': self._on_gns,
            'RMC': self._on_rmc,
            'HDT': self._on_hdt,
            'THS': self._on_ths,
            'HDG': self._on_hdg,
            'HDM': self._on_hdm,
            'ROT': self._on_rot,
            'VTG': self._on_vtg,
            'ZDA': self._on_zda,
            'HPR': self._on_hpr,
            'HEV': self._on_hev,
            'GSA': self._on_gsa,
            'GST': self._on_gst,
            'GSV': self._on_gsv,
        }.get(stype)
        if handler:
            handler(data)

    # ================================================================= #
    #  Per-sentence display updaters                                      #
    # ================================================================= #

    _FIX_MAP = {0: 'No Fix', 1: 'GPS', 2: 'DGPS', 4: 'RTK Fixed',
                5: 'RTK Float', 6: 'Estimated'}

    def _update_utc_sec(self, time_str):
        if time_str and len(time_str) >= 6:
            try:
                hh = int(time_str[0:2])
                mm = int(time_str[2:4])
                ss = float(time_str[4:])
                self._last_utc_sec = hh * 3600 + mm * 60 + ss
            except ValueError:
                pass

    def _update_heading(self, h):
        if h is None or not isinstance(h, (int, float)):
            return
        self.compass.set_heading(h)
        self.v_hdg_t.config(text=f"{h:.1f}°")
        
        utc_sec = self._last_utc_sec
        if utc_sec <= 0.0:
            now = datetime.now()
            utc_sec = now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1e6
        self.heading_chart.add_point(utc_sec, h)

    def _on_gga(self, d):
        self.v_lat.config(text=d.get('lat_formatted', '---'))
        self.v_lon.config(text=d.get('lon_formatted', '---'))
        self.v_alt.config(text=f"{d.get('altitude', 0):.1f} m")
        fq = d.get('fix_quality', 0)
        self.v_fix.config(text=self._FIX_MAP.get(fq, f'Type {fq}'))
        self.v_sats.config(text=str(d.get('num_satellites', 0)))
        # Track UTC for chart X-axis
        self._update_utc_sec(d.get('utc_time', ''))

    def _on_gll(self, d):
        if 'lat_formatted' in d:
            self.v_lat.config(text=d['lat_formatted'])
        if 'lon_formatted' in d:
            self.v_lon.config(text=d['lon_formatted'])
        if 'utc_time' in d:
            self._update_utc_sec(d['utc_time'])

    def _on_gns(self, d):
        if 'num_satellites' in d:
            self.v_sats.config(text=str(d.get('num_satellites', 0)))
        if 'utc_time' in d:
            self._update_utc_sec(d['utc_time'])

    def _on_rmc(self, d):
        if 'lat_formatted' in d:
            self.v_lat.config(text=d['lat_formatted'])
        if 'lon_formatted' in d:
            self.v_lon.config(text=d['lon_formatted'])
        if 'sog_knots' in d and d['sog_knots'] is not None:
            self.v_sog_kn.config(text=f"{d['sog_knots']:.1f} kn")
            self.v_sog_kmh.config(text=f"{d['sog_knots'] * 1.852:.1f} km/h")
        if 'cog_true' in d and d['cog_true'] is not None:
            self.v_cog.config(text=f"{d['cog_true']:.1f}°")
        if 'utc_time' in d:
            self._update_utc_sec(d['utc_time'])

    def _on_hdt(self, d):
        h = d.get('heading')
        if h is not None:
            self._update_heading(h)

    def _on_ths(self, d):
        h = d.get('heading')
        if h is not None:
            self._update_heading(h)

    def _on_hdg(self, d):
        dev = d.get('deviation', 0)
        var = d.get('variation', 0)
        self.v_dev.config(text=f"{dev:.1f}° {d.get('dev_dir', '')}")
        self.v_var.config(text=f"{var:.1f}° {d.get('var_dir', '')}")

    def _on_hdm(self, d):
        self.v_hdg_m.config(text=f"{d.get('heading', 0):.1f}°")

    def _on_rot(self, d):
        r = d.get('rate', 0)
        clr = COLORS['amber'] if abs(r) > 2 else COLORS['accent']
        self.v_rot.config(text=f"{r:+.1f} °/min", fg=clr)

    def _on_vtg(self, d):
        self.v_cog.config(text=f"{d.get('cog_true', 0):.1f}°")
        self.v_cog_m.config(text=f"{d.get('cog_mag', 0):.1f}°")
        self.v_sog_kn.config(text=f"{d.get('sog_knots', 0):.1f} kn")
        self.v_sog_kmh.config(text=f"{d.get('sog_kmh', 0):.1f} km/h")

    def _on_zda(self, d):
        utc = d.get('utc_time', '')
        self._update_utc_sec(utc)
        if len(utc) >= 6:
            try:
                self.v_utc.config(
                    text=f"{utc[0:2]}:{utc[2:4]}:{float(utc[4:]):05.2f}")
            except ValueError:
                self.v_utc.config(text=utc)
        day, mon, yr = d.get('day', 0), d.get('month', 0), d.get('year', 0)
        if yr:
            self.v_date.config(text=f"{day:02d}-{mon:02d}-{yr}")

    def _on_hpr(self, d):
        if 'pitch' in d and d['pitch'] is not None:
            self.v_pitch.config(text=f"{d['pitch']:+.1f}°")
        if 'roll' in d and d['roll'] is not None:
            self.v_roll.config(text=f"{d['roll']:+.1f}°")
        if 'heading' in d and d['heading'] is not None:
            self._update_heading(d['heading'])
        if 'utc_time' in d and d['utc_time']:
            self._update_utc_sec(d['utc_time'])

    def _on_hev(self, d):
        self.v_heave.config(text=f"{d.get('heave', 0):.2f} m")

    def _on_gsa(self, d):
        self.v_hdop.config(text=f"{d.get('hdop', 0):.1f}")
        self.v_vdop.config(text=f"{d.get('vdop', 0):.1f}")
        self.v_pdop.config(text=f"{d.get('pdop', 0):.1f}")
        prns = d.get('active_prns', d.get('prns', []))
        self.v_prns.config(text=', '.join(str(p) for p in prns) if prns else '---')

        # Color-code DOP quality
        for attr, key in [('v_hdop', 'hdop'), ('v_vdop', 'vdop'), ('v_pdop', 'pdop')]:
            val = d.get(key, 0)
            if val <= 1:
                clr = COLORS['green']
            elif val <= 2:
                clr = COLORS['accent']
            elif val <= 5:
                clr = COLORS['amber']
            else:
                clr = COLORS['red']
            getattr(self, attr).config(fg=clr)

    def _on_gst(self, d):
        self.v_lat_err.config(text=f"±{d.get('lat_error', 0):.3f} m")
        self.v_lon_err.config(text=f"±{d.get('lon_error', 0):.3f} m")
        self.v_alt_err.config(text=f"±{d.get('alt_error', 0):.3f} m")

    def _on_gsv(self, d):
        self.v_in_view.config(text=str(d.get('sats_in_vw', d.get('total_satellites', 0))))

    def _push_raw(self, line):
        if not hasattr(self, '_raw_buffer'):
            self._raw_buffer = []
        self._raw_buffer.append(line)
        if len(self._raw_buffer) > 20:
            self._raw_buffer = self._raw_buffer[-20:]

        if hasattr(self, '_is_manual_recording') and self._is_manual_recording and hasattr(self, '_manual_record_handle') and self._manual_record_handle:
            try:
                self._manual_record_handle.write(line + '\n')
                self._manual_record_handle.flush()
                self._manual_record_lines += 1
                if hasattr(self, 'rec_status_label'):
                    self.rec_status_label.config(text=f"🔴 REC: {os.path.basename(self._manual_record_file)} ({self._manual_record_lines:,} lines)")
            except Exception:
                pass

    def _toggle_manual_recording(self):
        if not hasattr(self, '_is_manual_recording') or not self._is_manual_recording:
            ts = datetime.now().strftime('%Y%m%d_%H%M%S')
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            self._manual_record_file = os.path.join(parent_dir, f"COMNAV_gui_log_{ts}.log")
            try:
                self._manual_record_handle = open(self._manual_record_file, 'a', encoding='utf-8', errors='ignore')
                self._is_manual_recording = True
                self._manual_record_lines = 0
                if hasattr(self, 'btn_rec'):
                    self.btn_rec.config(text='🔴 Recording ON', fg=COLORS['red'])
                if hasattr(self, 'rec_status_label'):
                    self.rec_status_label.config(text=f"🔴 REC: {os.path.basename(self._manual_record_file)}")
                messagebox.showinfo("Logging Started", f"Raw data logging started!\n\nSaving raw stream to:\n{self._manual_record_file}")
            except Exception as e:
                messagebox.showerror("Logging Error", f"Could not open file for logging: {e}")
        else:
            self._is_manual_recording = False
            if hasattr(self, '_manual_record_handle') and self._manual_record_handle:
                try:
                    self._manual_record_handle.flush()
                    self._manual_record_handle.close()
                except Exception:
                    pass
                self._manual_record_handle = None
            if hasattr(self, 'btn_rec'):
                self.btn_rec.config(text='⏺  Start Logging', fg=COLORS['amber'])
            if hasattr(self, 'rec_status_label'):
                self.rec_status_label.config(text="")
            messagebox.showinfo("Logging Stopped", f"Saved {self._manual_record_lines:,} raw lines to:\n{self._manual_record_file}")

    def _flush_raw_buffer(self, qsize=0):
        if not hasattr(self, '_raw_buffer') or not self._raw_buffer:
            return

        lines = self._raw_buffer[-10:]
        self._raw_buffer.clear()

        text_block = '\n'.join(lines) + '\n'
        self.raw_text.config(state=tk.NORMAL)
        self.raw_text.insert(tk.END, text_block)

        try:
            line_count = int(self.raw_text.index('end-1c').split('.')[0])
            if line_count > 60:
                self.raw_text.delete('1.0', f'{line_count - 40}.0')
        except ValueError:
            pass

        self.raw_text.see(tk.END)
        self.raw_text.config(state=tk.DISABLED)

    # ================================================================= #
    #  Full History Plot & Fast Lag-Free Playback Controls              #
    # ================================================================= #

    def load_dataset_file(self, file_path):
        """Pre-loads entire log dataset and plots full history chart at once."""
        if not self.log_reader:
            return
        self._on_stop()
        
        self.dataset = self.log_reader.load_file(file_path)
        self.source_label.config(text=f"SOURCE: {os.path.basename(file_path)}")

        # Plot entire dataset at once!
        if self.dataset and self.dataset.heading_times:
            self.heading_chart.load_dataset(
                self.dataset.heading_times,
                self.dataset.headings,
                self.dataset.min_hdg,
                self.dataset.max_hdg,
                self.dataset.variation,
            )

        # Update stats badges in header (calculated across samples AFTER first data point)
        if self.dataset and self.dataset.min_hdg is not None:
            self.v_chart_min.config(text=f"MIN: {self.dataset.min_hdg:.1f}°")
            self.v_chart_max.config(text=f"MAX: {self.dataset.max_hdg:.1f}°")
            self.v_chart_var.config(text=f"VARIATION: {self.dataset.variation:.1f}°")

        if self.dataset:
            self.v_progress.config(text=f"Lines: {self.dataset.total_lines:,} | Samples: {len(self.dataset.headings):,}")
            if self.dataset.records:
                line_num, raw, stype, data = self.dataset.records[0]
                self._dispatch(stype, data, raw)
                self._flush_raw_buffer()

    def _on_play(self):
        if not hasattr(self, 'dataset') or not self.dataset or not self.dataset.records:
            return
        if self._is_playing:
            return
        
        self._is_playing = True
        self.status_dot.config(fg=COLORS['green'])
        self._step_playback_frame()

    def _on_pause(self):
        self._is_playing = False
        self.status_dot.config(fg=COLORS['amber'])

    def _on_stop(self):
        self._is_playing = False
        self._current_rec_idx = 0
        self.status_dot.config(fg=COLORS['red'])
        if hasattr(self, 'heading_chart'):
            self.heading_chart.clear()
        if hasattr(self, 'dataset') and self.dataset and self.dataset.records:
            line_num, raw, stype, data = self.dataset.records[0]
            self._dispatch(stype, data, raw)
            self._flush_raw_buffer()
            self.v_progress.config(text=f"Lines: 0 / {self.dataset.total_lines:,}")

    _SPEED_MAP = {'1x': 1, '2x': 2, '5x': 5, '10x': 10, '50x': 50, 'Max': 300}

    def _on_speed(self, label):
        self._playback_speed_mult = self._SPEED_MAP.get(label, 10)

    def _step_playback_frame(self):
        if not self._is_playing or not hasattr(self, 'dataset') or not self.dataset:
            return

        step = max(1, self._playback_speed_mult)
        self._current_rec_idx += step

        if self._current_rec_idx >= len(self.dataset.records):
            self._current_rec_idx = len(self.dataset.records) - 1
            self._is_playing = False
            self.status_dot.config(fg=COLORS['text_label'])

        rec = self.dataset.records[self._current_rec_idx]
        line_num, raw, stype, data = rec
        
        # Single frame dispatch for ultra-fast lag-free rendering
        self._dispatch(stype, data, raw)
        self._flush_raw_buffer()
        self.v_progress.config(text=f"Lines: {line_num:,} / {self.dataset.total_lines:,}")

        if self._is_playing:
            self.after(35, self._step_playback_frame)

    def _on_open_file(self):
        path = filedialog.askopenfilename(
            title='Open NMEA Log File',
            filetypes=[('Text files', '*.txt'), ('Log files', '*.log'),
                       ('NMEA files', '*.nmea'), ('All files', '*.*')],
            initialdir=os.path.dirname(os.path.abspath(__file__)),
        )
        if path:
            self.load_dataset_file(path)

    def _on_live_hardware_connect(self):
        """Open live hardware connection dialog."""
        LiveHardwareDialog(
            parent=self,
            live_reader=self.live_reader,
            on_connect_cb=self._on_live_connected,
            on_disconnect_cb=self._on_live_disconnected
        )

    def _on_live_connected(self, src_str, log_path=None):
        self._on_stop()
        self.source_label.config(text=f"SOURCE: {src_str}")
        self.status_dot.config(fg=COLORS['green'])
        msg = f"LIVE STREAM ACTIVE: {src_str}"
        if log_path:
            msg += f" | Logging to {os.path.basename(log_path)}"
        self.v_progress.config(text=msg)

    def _on_live_disconnected(self):
        self.status_dot.config(fg=COLORS['red'])
        self.source_label.config(text="SOURCE: DISCONNECTED")
        self.v_progress.config(text="Live stream stopped.")
