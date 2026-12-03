"""Check the existing BMS bench firmware over PS UART."""
import argparse
from time import monotonic

import serial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="CH340 serial port, for example COM9")
    args = parser.parse_args()
    checks = (
        (b"RESET\n", "RESET_OK,0,0"),
        (b"SAMPLE,0,3800,3780,3770,500,2500\n", "RESULT,0,0,1"),
    )
    try:
        with serial.Serial(args.port, 115200, timeout=0.2, write_timeout=1) as port:
            for command, expected in checks:
                port.write(command)
                deadline = monotonic() + 2
                while monotonic() < deadline:
                    line = port.readline().decode("ascii", errors="replace").strip()
                    if line:
                        print(line)
                    if line == expected:
                        break
                else:
                    raise SystemExit(f"No matching board reply: {expected}")
    except serial.SerialException as error:
        raise SystemExit(str(error)) from error
    print("BMS UART PASS")


if __name__ == "__main__":
    main()
