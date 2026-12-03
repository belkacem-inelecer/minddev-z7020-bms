"""Forward HTTPS relay samples to the existing three-cell bench firmware."""
import argparse
import os
from time import monotonic, sleep

import serial

from bms_relay import request


def read_reply(port, prefix):
    deadline = monotonic() + 2
    while monotonic() < deadline:
        line = port.readline().decode("ascii", errors="replace").strip()
        if line.startswith(('BMS_EVENT,', 'TIMEOUT,')):
            print(f'Board event: {line}', flush=True)
        if line.startswith(prefix):
            return line
    raise RuntimeError(f"Board did not return {prefix}")


def wait_for_sample(url, token, previous_id=None):
    deadline = monotonic() + 40
    while monotonic() < deadline:
        sample = request(url, token, "sample")
        if sample is not None and sample["id"] != previous_id:
            break
        sleep(0.1)
    else:
        raise RuntimeError("No sample arrived from MATLAB")

    return sample


def reset_board(port):
    port.write(b"RESET\n")
    if read_reply(port, "RESET_OK,") != "RESET_OK,0,0":
        raise RuntimeError("Unexpected reset acknowledgment")

def send_sample(url, token, port, sample, sequence, ntc_axi=False):
    # Simulink models one cell. Keep two additional bench cells fixed.
    prefix = "BMS_SAMPLE" if ntc_axi else "SAMPLE"
    thermal_input = sample["ntc_uv"] if ntc_axi else 2500
    frame = (
        f"{prefix},{sequence},{sample['battery_mv']},3780,3770,"
        f"{sample['current_ma']},{thermal_input}\n"
    )
    port.write(frame.encode("ascii"))
    result_prefix = "BMS_RESULT" if ntc_axi else "RESULT"
    reply = read_reply(port, f"{result_prefix},{sequence},")
    _, _, mask, discharge, *telemetry = reply.split(",")
    ack = {
        "id": sample["id"],
        "status": "received",
        "board_reply": reply,
        "fault_mask": int(mask),
        "discharge_enable": int(discharge),
    }
    if ntc_axi:
        adc, state, soc, balance, *warnings = map(int, telemetry)
        if warnings:
            ack['warning_mask'] = warnings[0]
        ack.update(adc_count=adc, pack_state=state, soc_permille=soc,
                   balance_mask=balance)
    request(url, token, "ack", ack)
    fault_mask = ack["fault_mask"]
    fault_labels = (
        (1, "low cell voltage"), (2, "sample timeout"),
        (4, "high cell voltage"), (8, "overcurrent"),
        (16, "overtemperature"), (32, "NTC sensor fault"),
    )
    labels = [label for bit, label in fault_labels if fault_mask & bit]
    if fault_mask & ~63:
        labels.append("unknown fault bit")
    fault = " + ".join(labels) if labels else "no fault"
    discharge = "enabled" if ack["discharge_enable"] else "disabled"
    print(
        f"Simulink sample ID {sample['id']} | Board sequence {sequence} | "
        f"Fault {fault_mask}: {fault} | Virtual discharge "
        f"{ack['discharge_enable']}: {discharge} | Raw reply: {reply}",
        flush=True,
    )
    return ack


def forward_sample(url, token, port, ntc_axi=False):
    sample = wait_for_sample(url, token)
    reset_board(port)
    return send_sample(url, token, port, sample, 0, ntc_axi)


def stream_samples(url, token, port, ntc_axi=False, stop=None, suite_handler=None):
    previous_id = None
    sequence = 0
    while stop is None or not stop.is_set():
        if stop is None:
            sample = wait_for_sample(url, token, previous_id)
        else:
            sample = request(url, token, "sample")
            if sample is None or sample["id"] == previous_id:
                stop.wait(0.1)
                continue
        if "suite_phases" in sample and suite_handler is not None:
            request(url, token, "ack", {"id": sample["id"], "status": "received",
                                        "suite_queued": True})
            suite_handler(port, sample["suite_phases"])
            previous_id = sample["id"]
            sequence = 0
            continue
        if sequence == 0:
            reset_board(port)
        send_sample(url, token, port, sample, sequence, ntc_axi)
        previous_id = sample["id"]
        sequence += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port")
    parser.add_argument("--url", required=True)
    parser.add_argument('--stream', action='store_true')
    parser.add_argument('--ntc-axi', action='store_true')
    args = parser.parse_args()
    if not args.url.startswith("https://"):
        parser.error("Use the relay's HTTPS URL.")
    token = os.getenv("BMS_RELAY_TOKEN")
    if not token:
        parser.error("Set BMS_RELAY_TOKEN.")
    try:
        with serial.Serial(args.port, 115200, timeout=0.2, write_timeout=1) as port:
            send = stream_samples if args.stream else forward_sample
            send(args.url, token, port, args.ntc_axi)
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from error


if __name__ == "__main__":
    main()
