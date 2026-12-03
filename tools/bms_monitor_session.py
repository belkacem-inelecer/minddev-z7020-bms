"""Start the relay, temporary HTTPS tunnel and NTC UART bridge for the monitor."""
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess
import threading
import time

from bms_relay import serve

TUNNEL_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def cloudflared_path():
    candidates = (
        os.getenv("BMS_CLOUDFLARED"),
        shutil.which("cloudflared"),
        Path(__file__).with_name("cloudflared.exe"),
        Path.home() / "Documents" / "Codex" / "2026-12-01" / "h" / "cloudflared.exe",
    )
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    raise FileNotFoundError("cloudflared.exe is missing. Set BMS_CLOUDFLARED to its path.")


def matlab_setup(url, token, mode="live"):
    return (
        f'setenv("BMS_RELAY_URL", "{url}"); '
        f'setenv("BMS_RELAY_TOKEN", "{token}"); '
        f'setenv("BMS_RUN_MODE", "{mode}"); '
        'disp("BMS relay configured");' 
    )


class TunnelRateLimited(RuntimeError):
    pass


class LocalSession:
    def __init__(self, notify, suite_handler=None):
        self.notify = notify
        self.suite_handler = suite_handler
        self.stop = threading.Event()
        self.token = secrets.token_urlsafe(32)
        self.port = os.getenv("BMS_SERIAL_PORT", "COM9")
        self.child = None
        self.lock = threading.Lock()
        self.worker = threading.Thread(target=self.run, daemon=True)

    def start(self):
        self.worker.start()

    def close(self):
        self.stop.set()
        with self.lock:
            if self.child is not None and self.child.poll() is None:
                self.child.terminate()

    def tunnel_url(self, base):
        for delay in (10, 25, None):
            try:
                return self.start_tunnel(base)
            except TunnelRateLimited:
                if delay is None:
                    raise RuntimeError(
                        "Cloudflare is rate-limiting new tunnels (429). Reopen BMS Monitor in a few minutes."
                    ) from None
                self.notify(("startup", f"Cloudflare is busy (429). Retrying in {delay} seconds..."))
                if self.stop.wait(delay):
                    return None

    def start_tunnel(self, base):
        lines = queue.Queue()
        connected = threading.Event()
        with self.lock:
            if self.stop.is_set():
                return None
            self.child = subprocess.Popen(
                [cloudflared_path(), "tunnel", "--url", base, "--protocol", "http2", "--no-autoupdate"],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
            )
        child = self.child

        def collect():
            with child.stdout:
                for line in child.stdout:
                    if not connected.is_set():
                        lines.put(line)
            lines.put(None)

        threading.Thread(target=collect, daemon=True).start()
        deadline = time.monotonic() + 30
        url = None
        failure = None
        while not self.stop.is_set() and time.monotonic() < deadline:
            try:
                line = lines.get(timeout=0.2)
            except queue.Empty:
                continue
            if line is None:
                if failure and "status 429" in failure:
                    raise TunnelRateLimited(failure)
                detail = f" {failure}" if failure else ""
                raise RuntimeError("Cloudflare stopped before the tunnel connected." + detail)
            if "provisioning failed" in line or " ERR " in line:
                failure = line.strip()
            match = TUNNEL_URL.search(line)
            if match:
                url = match[0]
            if url and "Registered tunnel connection" in line:
                connected.set()
                return url
        if not self.stop.is_set():
            raise RuntimeError("Cloudflare tunnel did not connect within 30 seconds.")
        return None

    def run(self):
        try:
            import serial
            from bms_uart_bridge import stream_samples

            with serve("127.0.0.1", 0, self.token) as relay:
                server = threading.Thread(target=relay.serve_forever, daemon=True)
                server.start()
                try:
                    base = f"http://127.0.0.1:{relay.server_port}"
                    self.notify(("local", (base, self.token)))
                    self.notify(("startup", "Starting the HTTPS tunnel..."))
                    url = self.tunnel_url(base)
                    if not url or self.stop.is_set():
                        return
                    try:
                        with serial.Serial(self.port, 115200, timeout=0.2, write_timeout=1) as port:
                            self.notify(("ready", (url, self.token, self.port)))
                            stream_samples(base, self.token, port, ntc_axi=True, stop=self.stop,
                                           suite_handler=self.suite_handler)
                    except serial.SerialException as error:
                        raise RuntimeError(
                            f"Could not use {self.port}. Close the previous bridge or serial monitor. {error}"
                        ) from error
                finally:
                    relay.shutdown()
                    server.join()
        except (ImportError, OSError, RuntimeError, ValueError) as error:
            if not self.stop.is_set():
                self.notify(("startup_error", str(error)))
        finally:
            self.close()
