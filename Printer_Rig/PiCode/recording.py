"""Shared sensor acquisition and CSV recording for terminal and web use."""
import csv
from datetime import datetime
import re
import threading
import time

import serial
import movement_func as motor
from settings import BASE_DIR, CONFIG, device_port, number, validate_ports

NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)"
IMU_RE = re.compile(
    rf"Angle X:\s*({NUMBER})\s*\|\s*GY:\s*({NUMBER})\s*\|\s*"
    rf"GX:\s*({NUMBER})\s*\|\s*GZ:\s*({NUMBER})\s*\|\s*"
    rf"Acc X:\s*({NUMBER})\s*\|\s*Acc mag:\s*({NUMBER})", re.I)
LOAD_RE = re.compile(rf"Weight:\s*({NUMBER})\s*g\s*Pouring Rate:\s*({NUMBER})\s*g/s", re.I)
IMU_FIELDS = ("angle_x_deg", "gy_deg_s", "gx_deg_s", "gz_deg_s", "acc_x", "acc_mag")
LOAD_FIELDS = ("weight_g", "pouring_rate_g_s")
COLUMNS = ("timestamp", "elapsed_s", "angle_y_deg", "gy_deg_s", "gx_deg_s", "gz_deg_s",
           "acc_y", "acc_mag", "angle_x_deg", "angle_z_deg", "acc_x", *LOAD_FIELDS,
           "imu_age_ms", "loadcell_age_ms", "motor_command",
           "motor_angle_command_deg", "motor_state", "motor_event")


class Recorder:
    def __init__(self, sensor_source=None):
        self.sensor_source = sensor_source
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.ports = []
        self.readers = []
        self.writer_thread = None
        self.latest = {"imu": None, "load": None}
        self.sensor_lines = {"imu": "", "load": ""}
        self.motor = {"motor_command": "", "motor_angle_command_deg": "",
                      "motor_state": "idle", "motor_event": ""}
        self.rows = 0
        self.error = ""
        self.output = None
        self.start_time = None
        self.end_time = None
        self.hz = number(CONFIG["record_hz"], "Recording frequency", positive=True)
        self.stale_s = number(CONFIG["stale_after_s"], "Stale interval", positive=True)

    def _read(self, port, device, pattern, fields):
        try:
            while not self.stop_event.is_set():
                line = port.readline().decode("utf-8", errors="replace").strip()
                if line:
                    with self.lock:
                        self.sensor_lines[device] = line[:250]
                match = pattern.search(line)
                if match:
                    values = tuple(number(value, "Sensor value") for value in match.groups())
                    with self.lock:
                        self.latest[device] = (time.monotonic(), dict(zip(fields, values)))
        except (serial.SerialException, OSError, ValueError) as exc:
            with self.lock:
                self.error = f"{device} reader: {exc}"
            self.stop_event.set()

    def _motor_event(self, command, state, detail):
        with self.lock:
            self.motor["motor_command"] = command
            self.motor["motor_event"] = detail or f"{command} {state}"
            if state == "error":
                self.motor["motor_state"] = "error"
            elif command.startswith("G1 ") and state == "sending":
                self.motor["motor_state"] = "moving"
            elif command == "M400":
                self.motor["motor_state"] = "idle" if state == "completed" else "waiting_for_motion"

    def set_angle_command(self, angle):
        with self.lock:
            self.motor["motor_angle_command_deg"] = number(angle, "Angle")

    def start(self, title="experiment", output_dir=None, cancel_event=None):
        """Open sensors and wait for both formats before starting a CSV."""
        validate_ports(*(("motor",) if self.sensor_source else ("motor", "imu", "load")))
        ready_timeout = number(CONFIG["sensor_ready_timeout_s"], "Sensor timeout", positive=True)
        try:
            devices = () if self.sensor_source else (("imu", IMU_RE, IMU_FIELDS), ("load", LOAD_RE, LOAD_FIELDS))
            for device, pattern, fields in devices:
                port = serial.Serial(device_port(device), int(CONFIG[f"{device}_baud"]), timeout=0.2)
                self.ports.append(port)
                reader = threading.Thread(target=self._read, args=(port, device, pattern, fields), daemon=True)
                self.readers.append(reader)
                reader.start()
            deadline = time.monotonic() + ready_timeout
            while True:
                self._refresh_sensors()
                if cancel_event is not None and cancel_event.is_set():
                    raise InterruptedError("Run cancelled while waiting for sensors.")
                with self.lock:
                    now = time.monotonic()
                    ready = all(sample is not None and now - sample[0] <= self.stale_s
                                for sample in self.latest.values())
                    error = self.error
                if self.stop_event.is_set():
                    raise RuntimeError(error or "Recording stopped.")
                if ready:
                    break
                if time.monotonic() >= deadline:
                    details = []
                    with self.lock:
                        for device, sample in self.latest.items():
                            label = (f"{device.upper()} (browser Bluetooth)" if self.sensor_source else
                                     f"{device.upper()} ({device_port(device)}, {CONFIG[f'{device}_baud']} baud)")
                            if sample is not None and now - sample[0] <= self.stale_s:
                                details.append(f"{label}: OK")
                            elif sample is not None:
                                details.append(f"{label}: last valid reading {now - sample[0]:.1f}s ago")
                            elif self.sensor_lines[device]:
                                details.append(f"{label}: unrecognized data {self.sensor_lines[device]!r}")
                            else:
                                details.append(f"{label}: no data received")
                    raise TimeoutError("Sensor startup timed out. " + "; ".join(details) +
                                       ". USB IMU requires the X-axis sketch firmware/imu_x/imu_x.ino.")
                time.sleep(0.05)
            folder = output_dir or BASE_DIR / "data"
            folder.mkdir(parents=True, exist_ok=True)
            safe_title = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_")[:80] or "experiment"
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            self.output = folder / f"{safe_title}_{stamp}.csv"
            # Create and write header synchronously, so errors surface before motion.
            with self.output.open("x", newline="", encoding="utf-8") as file:
                csv.DictWriter(file, fieldnames=COLUMNS).writeheader()
            motor.set_command_listener(self._motor_event)
            self.start_time = time.monotonic()
            self.writer_thread = threading.Thread(target=self._write, daemon=True)
            self.writer_thread.start()
        except BaseException:
            self.close()
            raise

    def _refresh_sensors(self):
        if self.sensor_source:
            samples = self.sensor_source()
            with self.lock:
                self.latest = samples

    def _write(self):
        period = 1 / self.hz
        tick = self.start_time
        try:
            with self.output.open("a", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, fieldnames=COLUMNS)
                while not self.stop_event.is_set():
                    self._refresh_sensors()
                    now = time.monotonic()
                    with self.lock:
                        row = dict(self.motor)
                        samples = dict(self.latest)
                    if self.sensor_source and any(sample is None or now - sample[0] > self.stale_s
                                                  for sample in samples.values()):
                        raise ValueError("Browser Bluetooth data stopped or became stale. Keep the sensor tab open.")
                    row.update(timestamp=datetime.now().isoformat(timespec="milliseconds"),
                               elapsed_s=f"{now - self.start_time:.3f}")
                    for device, age_key in (("imu", "imu_age_ms"), ("load", "loadcell_age_ms")):
                        sample = samples[device]
                        if sample:
                            received, values = sample
                            age = now - received
                            row[age_key] = f"{age * 1000:.3f}"
                            if age <= self.stale_s:
                                row.update(values)
                    writer.writerow(row)
                    file.flush()
                    with self.lock:
                        self.rows += 1
                    tick += period
                    if tick < now:
                        tick = now + period
                    self.stop_event.wait(max(0, tick - time.monotonic()))
        except (OSError, ValueError) as exc:
            with self.lock:
                self.error = f"CSV writer: {exc}"
            self.stop_event.set()

    def snapshot(self):
        with self.lock:
            elapsed = (self.end_time or time.monotonic()) - self.start_time if self.start_time else 0
            now = time.monotonic()
            sensors = {device: (dict(sample[1]) if sample and now - sample[0] <= self.stale_s else None)
                       for device, sample in self.latest.items()}
            return {"elapsed_s": elapsed, "rows": self.rows,
                    "error": self.error, "last_file": str(self.output or ""), "sensors": sensors}

    def close(self):
        self.stop_event.set()
        if self.writer_thread is not None:
            self.writer_thread.join()
        for reader in self.readers:
            reader.join(timeout=1)
        for port in self.ports:
            port.close()
        self.ports.clear()
        motor.set_command_listener(None)
        if self.start_time and self.end_time is None:
            self.end_time = time.monotonic()
