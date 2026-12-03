"""Standalone Windows monitor for the local BMS relay."""
import argparse
from collections import deque
import csv
import json
import os
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BG = "#101923"
PANEL = "#192734"
TEXT = "#eef5fc"
MUTED = "#a9bed0"
ACCENT = "#68e1cc"
COLORS = (ACCENT, "#ffc47f", "#bba8ff")
STATES = ("Off", "Self-test", "Run", "Fault")
FAULTS = (
    (1, "Undervoltage"), (2, "Sample timeout"), (4, "Overvoltage"),
    (8, "Overcurrent"), (16, "Overtemperature"), (32, "NTC sensor fault"),
)

CHARTS = (
    ("Cell voltages (V)", (
        ("Cell 1", lambda row: row["sample"]["battery_mv"] / 1000),
        ("Cell 2", lambda row: row["sample"].get("cell2_mv", 3780) / 1000),
        ("Cell 3", lambda row: row["sample"].get("cell3_mv", 3770) / 1000),
    )),
    ("Load current (A)", (("Current", lambda row: row["sample"]["current_ma"] / 1000),)),
    ("Requested NTC voltage (V)", (("Voltage", lambda row: row["sample"]["ntc_uv"] / 1e6),)),
    ("FPGA ADC count", (("ADC", lambda row: row["reply"].get("adc_count")),)),
    ("Estimated state of charge (%)", (("SOC", lambda row: (
        row["reply"]["soc_permille"] / 10 if "soc_permille" in row["reply"] else None
    )),)),
    ("Time between board replies (s)", (("Relay interval", lambda row: row.get("interval")),)),
)


def fault_text(mask):
    if mask is None:
        return "--"
    labels = [label for bit, label in FAULTS if mask & bit]
    if mask & ~63:
        labels.append("Unknown fault bit")
    return ", ".join(labels) if labels else "No fault"


def warning_text(mask):
    if mask is None:
        return "--"
    names = ((1, "Low voltage"), (4, "High voltage"),
             (8, "High current"), (16, "Temperature"))
    return ", ".join(label for bit, label in names if mask & bit) or "No warning"


def state_text(state):
    return STATES[state] if isinstance(state, int) and 0 <= state < len(STATES) else "--"


def poll(base, token, stop, messages):
    url = base + "/telemetry"
    while not stop.is_set():
        try:
            request = Request(url, headers={"Authorization": "Bearer " + token})
            with urlopen(request, timeout=3) as response:
                payload = json.load(response)
            messages.put(("data", payload))
        except HTTPError as error:
            if error.code == 401:
                messages.put(("status", "Token rejected. Check the relay token."))
                return
            messages.put(("status", f"Relay returned HTTP {error.code}. Retrying."))
        except (OSError, ValueError):
            messages.put(("status", "Relay unavailable. Retrying."))
        stop.wait(1)


class Chart(tk.Canvas):
    def __init__(self, parent, title, series):
        super().__init__(parent, bg=PANEL, height=118, highlightthickness=0)
        self.title = title
        self.series = series
        self.rows = []
        self.bind("<Configure>", self.draw)

    def draw(self, _event=None):
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        self.create_text(12, 11, text=self.title, fill=TEXT, anchor="nw", font=("Segoe UI", 10, "bold"))
        traces = [
            (label, [
                (row["seconds"], value) for row in self.rows
                if (value := read(row)) is not None
            ])
            for label, read in self.series
        ]
        values = [value for _, points in traces for _, value in points]
        if not values or width < 130 or height < 75:
            self.create_text(12, 35, text="Waiting for telemetry", fill=MUTED, anchor="nw")
            return
        start, end = self.rows[0]["seconds"], self.rows[-1]["seconds"]
        lower, upper = min(values), max(values)
        pad = (upper - lower or max(abs(upper) * 0.06, 0.05)) * 0.12
        lower, upper = lower - pad, upper + pad
        left, right, top, bottom = 57, width - 14, 33, height - 38
        self.create_line(left, top, left, bottom, right, bottom, fill="#50657a")
        self.create_text(left - 5, top, text=f"{upper:.2f}", fill=MUTED, anchor="e")
        self.create_text(left - 5, bottom, text=f"{lower:.2f}", fill=MUTED, anchor="e")
        self.create_text(left, bottom + 10, text=f"{start:.1f}s", fill=MUTED, anchor="w")
        self.create_text(right, bottom + 10, text=f"{end:.1f}s", fill=MUTED, anchor="e")
        legend_x = 12
        for index, (label, points) in enumerate(traces):
            if not points:
                continue
            coords = [
                (left + (second - start) / (end - start or 1) * (right - left),
                 bottom - (value - lower) / (upper - lower) * (bottom - top))
                for second, value in points
            ]
            color = COLORS[index]
            if len(coords) > 1:
                self.create_line(*[axis for point in coords for axis in point], fill=color, width=2)
            x, y = coords[-1]
            self.create_oval(x - 2, y - 2, x + 2, y + 2, fill=color, outline=color)
            item = self.create_text(
                legend_x, height - 9, text=f"{label} {points[-1][1]:.3g}", fill=color, anchor="w"
            )
            legend_x = self.bbox(item)[2] + 12


class Monitor:
    def __init__(self, window, auto=False, suite=False):
        self.window = window
        self.stop = threading.Event()
        self.messages = queue.SimpleQueue()
        self.rows = []
        self.session = None
        self.session_messages = queue.SimpleQueue()
        self.setup_command = ''
        self.full_setup_command = ''
        self.suite_stop = threading.Event()
        self.suite_messages = queue.SimpleQueue()
        self.suite_rows = deque(maxlen=300)
        self.suite_cases = {}
        self.suite_checks = 0
        self.suite_active = False
        window.title('BMS Monitor')
        window.geometry("1140x810")
        window.minsize(820, 700)
        window.configure(bg=BG)
        window.protocol("WM_DELETE_WINDOW", self.close)
        frame = tk.Frame(window, bg=BG, padx=20, pady=15)
        frame.pack(fill="both", expand=True)
        tk.Label(frame, text="BMS Monitor", bg=BG, fg=TEXT, font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(frame, text="Mind-Dev-Z7020  |  Live bench telemetry", bg=BG, fg=MUTED).pack(anchor="w")
        controls = tk.Frame(frame, bg=BG)
        controls.pack(fill="x", pady=10)
        self.token = tk.StringVar(value=os.getenv("BMS_RELAY_TOKEN", ""))
        if auto:
            self.setup_button = ttk.Button(controls, text="Copy MATLAB setup",
                                           command=self.copy_setup, state="disabled")
            self.setup_button.pack(side="left")
            self.full_setup_button = ttk.Button(controls, text="Copy full-test setup",
                                                command=lambda: self.copy_setup(full=True),
                                                state="disabled")
            self.full_setup_button.pack(side="left", padx=(6, 0))
            self.startup = tk.StringVar(value="Starting local services...")
            tk.Label(frame, textvariable=self.startup, bg=BG, fg=ACCENT,
                     wraplength=1000, justify="left").pack(anchor="w")
        elif not suite:
            tk.Label(controls, text="Relay token", bg=BG, fg=TEXT).pack(side="left")
            entry = ttk.Entry(controls, textvariable=self.token, show="*", width=30)
            entry.pack(side="left", padx=8)
            entry.bind("<Return>", lambda _event: self.connect())
            ttk.Button(controls, text="Connect", command=self.connect).pack(side="left")
        self.suite_button = ttk.Button(controls, text="Run full suite", command=self.start_suite)
        self.suite_button.pack(side="left", padx=6)
        self.cancel_button = ttk.Button(controls, text="Stop test", command=self.suite_stop.set,
                                        state="disabled")
        self.cancel_button.pack(side="left")
        self.status = tk.StringVar(value="Choose a Simulink schedule CSV" if suite else "Disconnected")
        tk.Label(controls, textvariable=self.status, bg=BG, fg=MUTED).pack(side="right")
        cards = tk.Frame(frame, bg=BG)
        cards.pack(fill="x")
        self.values = []
        for title in ("Pack state", "Faults", "Virtual discharge", "Virtual balancing", "Warnings"):
            card = tk.Frame(cards, bg=PANEL, padx=10, pady=9)
            card.pack(side="left", fill="both", expand=True, padx=3)
            tk.Label(card, text=title, bg=PANEL, fg=MUTED).pack(anchor="w")
            value = tk.Label(card, text="--", bg=PANEL, fg=TEXT, font=("Segoe UI", 12, "bold"))
            value.pack(anchor="w")
            self.values.append(value)
        graph = tk.Frame(frame, bg=BG)
        graph.pack(fill="both", expand=True, pady=8)
        for index in range(3):
            graph.rowconfigure(index, weight=1)
        for index in range(2):
            graph.columnconfigure(index, weight=1)
        self.charts = []
        for index, (title, series) in enumerate(CHARTS):
            chart = Chart(graph, title, series)
            chart.grid(row=index // 2, column=index % 2, sticky="nsew", padx=3, pady=3)
            self.charts.append(chart)
        tk.Label(frame, text="Board state and fault history", bg=BG, fg=TEXT,
                 font=("Segoe UI", 12, "bold")).pack(anchor="w")
        columns = ("Time", "Sample ID", "Pack state", "Faults", "Raw board reply")
        self.events = ttk.Treeview(frame, columns=columns, show="headings", height=4)
        for column, width in zip(columns, (60, 110, 90, 225, 320)):
            self.events.heading(column, text=column)
            self.events.column(column, width=width, stretch=column in ("Faults", "Raw board reply"))
        self.events.pack(fill="x", pady=(4, 0))
        self.suite_panel = tk.Frame(frame, bg=BG)
        self.suite_status = tk.StringVar()
        tk.Label(self.suite_panel, textvariable=self.suite_status, bg=BG, fg=ACCENT,
                 anchor="w").pack(fill="x")
        self.progress = ttk.Progressbar(self.suite_panel, mode="determinate")
        self.progress.pack(fill="x", pady=3)
        case_columns = ("Case", "Status", "Checks", "Expected", "Observed")
        self.case_view = ttk.Treeview(self.suite_panel, columns=case_columns, show="headings", height=6)
        for name, width in zip(case_columns, (185, 80, 75, 170, 170)):
            self.case_view.heading(name, text=name)
            self.case_view.column(name, width=width, stretch=name in ("Case", "Expected", "Observed"))
        self.case_view.tag_configure("PASS", foreground="#146354")
        self.case_view.tag_configure("FAIL", foreground="#ac311f")
        scroll = ttk.Scrollbar(self.suite_panel, orient="vertical", command=self.case_view.yview)
        self.case_view.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.case_view.pack(side="left", fill="both", expand=True)
        if auto:
            from bms_monitor_session import LocalSession
            self.session = LocalSession(self.session_messages.put, suite_handler=self.run_https_suite)
            self.session.start()
        window.after(150, self.refresh)

    def start_suite(self):
        schedule = filedialog.askopenfilename(title="Select Simulink BMS schedule",
                                               filetypes=[("CSV schedule", "*.csv")])
        if not schedule:
            return
        output = filedialog.asksaveasfilename(title="Save physical board results",
                                              initialfile="bms_suite_board_results.csv",
                                              defaultextension=".csv",
                                              filetypes=[("CSV results", "*.csv")])
        if not output:
            return
        if Path(schedule).resolve() == Path(output).resolve():
            self.status.set("Choose a different path for board results.")
            return
        self.suite_active = True
        self.stop.set()
        previous_session = self.session
        if previous_session is not None:
            previous_session.close()
            self.setup_button.configure(state="disabled")
            self.full_setup_button.configure(state="disabled")
        self.suite_stop.clear()
        self.suite_rows.clear()
        self.suite_cases.clear()
        self.suite_checks = 0
        self.case_view.delete(*self.case_view.get_children())
        self.suite_panel.pack(fill="x", pady=(6, 0))
        self.progress.configure(value=0)
        self.suite_button.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.suite_status.set("Opening the board serial port...")
        self.status.set("Full suite")
        self.render([])
        threading.Thread(target=self.run_suite, args=(schedule, output, previous_session),
                         daemon=True).start()

    def run_suite(self, schedule, output, previous_session):
        try:
            import serial
            from run_bms_suite import run

            if previous_session is not None:
                previous_session.worker.join(timeout=8)
                if previous_session.worker.is_alive():
                    raise RuntimeError("Live relay is still closing. Retry the suite.")
            with open(schedule, newline="", encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            if not rows:
                raise ValueError("The schedule CSV is empty.")
            totals = {}
            for row in rows:
                name = row["case_name"]
                totals[name] = totals.get(name, 0) + 1
            self.suite_messages.put(("start", (len(rows), totals)))
            port_name = os.getenv("BMS_SERIAL_PORT", "COM9")
            with serial.Serial(port_name, 115200, timeout=0.05, write_timeout=0.1) as port:
                outcome = run(port, rows, Path(output), stop=self.suite_stop,
                              on_result=lambda *sample: self.suite_messages.put(("sample", sample)))
            message = {None: "Stopped", True: "PASS", False: "FAIL"}[outcome]
            self.suite_messages.put(("end", f"{message} | Saved {output}"))
        except (ImportError, OSError, RuntimeError, ValueError, KeyError) as error:
            self.suite_messages.put(("end", f"Test stopped | {error}"))

    def run_https_suite(self, port, phases):
        from run_bms_suite import expand_phases, run

        try:
            rows = expand_phases(phases)
            output_dir = Path(__file__).resolve().parents[1] / "build"
            output_dir.mkdir(exist_ok=True)
            output = output_dir / f"bms_live_suite_{time.time_ns()}.csv"
            totals = {}
            for row in rows:
                name = row["case_name"]
                totals[name] = totals.get(name, 0) + 1
            self.suite_stop.clear()
            self.suite_messages.put(("https_start", (len(rows), totals)))
            outcome = run(port, rows, output, stop=self.suite_stop,
                          on_result=lambda *sample: self.suite_messages.put(("sample", sample)))
            message = {None: "Stopped", True: "PASS", False: "FAIL"}[outcome]
            self.suite_messages.put(("end", f"{message} | Saved {output}"))
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            self.suite_messages.put(("end", f"Test stopped | {error}"))

    def update_suite(self):
        dirty = False
        while not self.suite_messages.empty():
            kind, data = self.suite_messages.get()
            if kind == "https_start":
                self.suite_active = True
                self.suite_checks = 0
                self.suite_cases.clear()
                self.suite_rows.clear()
                self.case_view.delete(*self.case_view.get_children())
                self.suite_panel.pack(fill="x", pady=(6, 0))
                self.progress.configure(value=0)
                self.suite_button.configure(state="disabled")
                self.cancel_button.configure(state="normal")
                self.suite_status.set("Started by Simulink | FPGA test running")
            if kind in ("start", "https_start"):
                length, totals = data
                self.progress.configure(maximum=length)
                for case, count in totals.items():
                    self.suite_cases[case] = [count, 0, True]
                    self.case_view.insert("", "end", iid=case, values=(case, "Pending", f"0/{count}", "", ""))
            elif kind == "sample":
                sample, reply, passed = data
                name = sample["case_name"]
                case = self.suite_cases[name]
                case[1] += 1
                case[2] &= passed
                result = "FAIL" if not case[2] else ("PASS" if case[1] == case[0] else "Running")
                keys = ("fault", "warning", "discharge", "balance")
                expected = "/".join(sample[f"expected_{key}"] for key in keys)
                observed = "/".join(str(reply[key]) for key in keys)
                self.case_view.item(name, values=(name, result, f"{case[1]}/{case[0]}", expected, observed),
                                    tags=(result,))
                self.case_view.see(name)
                self.suite_checks += 1
                self.progress.configure(value=self.suite_checks)
                self.suite_status.set(f"{reply['time_s']} s | {name} | Fault / Warning / Discharge / Balance")
                inputs = {key: int(sample[key]) for key in ("cell2_mv", "cell3_mv", "current_ma", "ntc_uv")}
                inputs.update(id=self.suite_checks,
                              battery_mv=int(sample["cell1_mv"]))
                telemetry = dict(board_reply=reply["raw_reply"], fault_mask=int(reply["fault"]),
                                 warning_mask=int(reply["warning"]), discharge_enable=int(reply["discharge"]),
                                 balance_mask=int(reply["balance"]), pack_state=reply["state"] or 3)
                for field, key in (("adc_count", "adc"), ("soc_permille", "soc_permille")):
                    if reply[key] != "":
                        telemetry[field] = int(reply[key])
                self.suite_rows.append(dict(seconds=float(reply["time_s"]), received_at=time.time(),
                                            sample=inputs, reply=telemetry))
                dirty = True
            elif kind == "end":
                self.suite_status.set(data)
                self.suite_active = False
                self.suite_button.configure(state="normal")
                self.cancel_button.configure(state="disabled")
        if dirty:
            self.render(list(self.suite_rows))

    def copy_setup(self, full=False):
        if self.suite_active:
            self.startup.set("Wait for the current board test to finish or click Stop test.")
            return
        if not full:
            self.suite_cases.clear()
            self.suite_panel.pack_forget()
        self.window.clipboard_clear()
        self.window.clipboard_append(self.full_setup_command if full else self.setup_command)
        self.startup.set("Copied. Paste into the MATLAB Command Window, then run Simulink.")

    def connect(self, base="http://127.0.0.1:8080", token=None):
        token = token or self.token.get().strip()
        if not token:
            self.status.set("Enter the relay token first.")
            return
        self.stop.set()
        self.stop = threading.Event()
        self.messages = queue.SimpleQueue()
        self.status.set("Connecting")
        threading.Thread(target=poll, args=(base, token, self.stop, self.messages), daemon=True).start()

    def refresh(self):
        while not self.session_messages.empty():
            event, value = self.session_messages.get()
            if self.suite_active or self.suite_cases:
                continue
            if event == "local":
                self.connect(*value)
            elif event == "ready":
                from bms_monitor_session import matlab_setup
                url, token, port = value
                self.setup_command = matlab_setup(url, token)
                self.full_setup_command = matlab_setup(url, token, "full_suite")
                self.setup_button.configure(state="normal")
                self.full_setup_button.configure(state="normal")
                self.startup.set(f"{port} ready. Copy MATLAB setup to start sending samples.")
            else:
                self.startup.set(value)
                if event == "startup_error":
                    self.setup_button.configure(state="disabled")
                    self.full_setup_button.configure(state="disabled")
        while not self.messages.empty():
            kind, value = self.messages.get()
            if self.suite_active or self.suite_cases:
                continue
            if kind == "status":
                self.status.set(value)
            else:
                self.render(value["samples"])
        self.update_suite()
        self.window.after(150, self.refresh)

    def render(self, rows):
        if not rows:
            self.status.set("Connected. Waiting for board replies.")
        else:
            age = max(0, time.time() - rows[-1]["received_at"])
            self.status.set(f"Last board reply {age:.1f} s ago")
        if rows == self.rows:
            return
        self.rows = rows
        rows = [dict(row) for row in rows]
        for index, row in enumerate(rows):
            if index:
                row["interval"] = row["seconds"] - rows[index - 1]["seconds"]
        for chart in self.charts:
            chart.rows = rows
            chart.draw()
        reply = rows[-1]["reply"] if rows else {}
        enable, balance = reply.get("discharge_enable"), reply.get("balance_mask")
        balancing = "--" if balance is None else ", ".join(
            f"Cell {i + 1}" for i in range(3) if balance & (1 << i)
        ) or "None"
        for label, text in zip(self.values, (
            state_text(reply.get("pack_state")), fault_text(reply.get("fault_mask")),
            {0: "Disabled", 1: "Enabled"}.get(enable, "--"), balancing,
            warning_text(reply.get("warning_mask")),
        )):
            label.configure(text=text)
        self.values[1].configure(fg="#ffad96" if reply.get("fault_mask") else TEXT)
        self.events.delete(*self.events.get_children())
        previous = None
        for row in rows:
            ack = row["reply"]
            status = (ack.get("pack_state"), ack.get("fault_mask"))
            if status != previous:
                self.events.insert("", 0, values=(
                    f"{row['seconds']:.1f}s", row["sample"]["id"], state_text(status[0]),
                    fault_text(status[1]), ack["board_reply"],
                ))
                previous = status

    def close(self):
        self.stop.set()
        self.suite_stop.set()
        if self.session is not None:
            self.session.close()
        self.window.destroy()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--auto', action='store_true')
    parser.add_argument('--suite', action='store_true', help='Open without starting the live relay')
    args = parser.parse_args()
    root = tk.Tk()
    Monitor(root, auto=args.auto and not args.suite, suite=args.suite)
    root.mainloop()
