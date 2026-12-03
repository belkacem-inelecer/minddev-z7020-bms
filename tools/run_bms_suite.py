"""Replay a MATLAB-generated bench schedule over the board's local USB UART."""
import argparse
import csv
from pathlib import Path
from time import monotonic
from threading import Event

import serial

from bms_uart_bridge import read_reply, reset_board


def expand_phases(phases):
    """Expand the 12-minute Simulink schedule received in one HTTPS request."""
    if not isinstance(phases, list) or not 1 <= len(phases) <= 40:
        raise ValueError("Invalid test phases.")
    fields = ("cell1_mv", "cell2_mv", "cell3_mv", "current_ma", "ntc_uv",
              "expected_fault", "expected_warning", "expected_discharge", "expected_balance")
    bounds = ((0, 6000), (0, 6000), (0, 6000), (-1000000, 1000000),
              (0, 4194303), (0, 63), (0, 63), (0, 1), (0, 7))
    rows = []
    for i, phase in enumerate(phases):
        start = phase["time_s"]
        end = phases[i + 1]["time_s"] if i + 1 < len(phases) else 720
        name = phase["case_name"]
        if (type(start) is not int or type(end) is not int or
                not 0 <= start < end <= 720 or (i == 0 and start != 0) or
                not isinstance(name, str) or not 1 <= len(name) <= 100 or
                type(phase["timeout"]) is not int or phase["timeout"] not in (0, 1) or
                type(phase["reset"]) is not int or phase["reset"] not in (0, 1)):
            raise ValueError("Invalid test phase.")
        for key, (lower, upper) in zip(fields, bounds):
            if type(phase[key]) is not int or not lower <= phase[key] <= upper:
                raise ValueError(f"Invalid test value for {key}.")
        for tick in range(1 if phase["timeout"] else (end - start) * 5):
            row = {key: str(phase[key]) for key in (*fields, "timeout")}
            row.update(time_s=str(start + tick / 5), case_name=name,
                       reset=str(phase["reset"] if tick == 0 else 0))
            rows.append(row)
    return rows


def run(port, schedule, output, *, stop=None, on_result=None):
    stop = stop if stop is not None else Event()
    columns = ["time_s", "case_name", "fault", "warning", "discharge", "balance",
               "adc", "state", "soc_permille", "lateness_s", "reply_s",
               "timing_ok", "raw_reply"]
    passed = True
    start = monotonic()
    last_sequence = None
    last_send = None
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        for sequence, row in enumerate(schedule):
            target = start + float(row["time_s"])
            if stop.wait(max(0, target - monotonic())):
                return None
            lateness = monotonic() - target
            if row["reset"] == "1":
                reset_board(port)
            sent = monotonic()
            if row["timeout"] == "1":
                reply = read_reply(port, f"TIMEOUT,{last_sequence},")
                _, _, fault, discharge = reply.split(",")
                warning = balance = 0
                adc = state = soc = ""
                duration = monotonic() - last_send
                timing_ok = lateness < 0.15 and 0.9 <= duration <= 1.4
            else:
                values = [int(row[key]) for key in
                          ("cell1_mv", "cell2_mv", "cell3_mv", "current_ma", "ntc_uv")]
                frame = ",".join(map(str, [sequence, *values]))
                port.write(f"BMS_SAMPLE,{frame}\n".encode("ascii"))
                reply = read_reply(port, f"BMS_RESULT,{sequence},")
                fields = reply.split(",")
                if len(fields) != 9:
                    raise RuntimeError("Load the pack FPGA bitstream and protection_pack.elf.")
                fault, discharge, adc, state, soc, balance, warning = map(int, fields[2:])
                duration = monotonic() - sent
                timing_ok = lateness < 0.15 and duration < 0.18
                last_sequence, last_send = sequence, sent
            observed = tuple(map(int, (fault, warning, discharge, balance)))
            expected = tuple(int(row[f"expected_{key}"]) for key in
                             ("fault", "warning", "discharge", "balance"))
            row_passed = timing_ok and observed == expected
            passed &= row_passed
            result = dict(time_s=row["time_s"], case_name=row["case_name"],
                                 fault=fault, warning=warning, discharge=discharge,
                                 balance=balance, adc=adc, state=state, soc_permille=soc,
                                 lateness_s=f"{lateness:.4f}", reply_s=f"{duration:.4f}",
                                 timing_ok=int(timing_ok), raw_reply=reply)
            writer.writerow(result)
            if on_result is not None:
                on_result(row, result, row_passed)
            if sequence == 0 or schedule[sequence - 1]["case_name"] != row["case_name"]:
                print(f"{target - start:6.1f}s  {row['case_name']}  {observed}", flush=True)
                stream.flush()
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("schedule", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    if args.schedule.resolve() == args.results.resolve():
        parser.error("Use a separate results file.")
    with args.schedule.open(newline="", encoding="utf-8-sig") as stream:
        schedule = list(csv.DictReader(stream))
    if not schedule:
        parser.error("Schedule is empty.")
    with serial.Serial(args.port, 115200, timeout=0.05, write_timeout=0.1) as port:
        passed = run(port, schedule, args.results)
    print(f"BMS suite {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
