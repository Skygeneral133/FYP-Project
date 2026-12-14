"""Local-only Flask dashboard. Run one process without debug/reloader."""
from datetime import datetime
import json
import re
import threading
import time

from flask import Flask, jsonify, render_template, request
import movement_func as motor
from recording import Recorder
from settings import BASE_DIR, CONFIG, device_port, number, validate_ports

app = Flask(__name__)
run_lock = threading.Lock()
stop_request = threading.Event()
state = {"running": False, "status": "Ready", "error": ""}
active_recorder = None
browser_stream = None
browser_samples = {"imu": None, "load": None}


def _browser_snapshot(stream):
    with run_lock:
        return dict(browser_samples) if browser_stream == stream else {"imu": None, "load": None}


@app.post("/api/sensors")
def sensors():
    global browser_stream, browser_samples
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("stream"), str) or not 1 <= len(data["stream"]) <= 100:
        return jsonify(error="Expected a browser sensor stream."), 400
    updates = {}
    try:
        for device, fields in (("imu", ("angle_x_deg", "gx_deg_s")),
                               ("load", ("weight_g", "pouring_rate_g_s"))):
            if device not in data:
                continue
            sample = data[device]
            if sample is None:
                updates[device] = None
            else:
                age = number(sample["age_ms"], "Sample age", nonnegative=True) / 1000
                updates[device] = (time.monotonic() - age,
                                   {key: number(sample[key], key) for key in fields})
    except (KeyError, TypeError, ValueError) as exc:
        return jsonify(error=f"Invalid sensor reading: {exc}"), 400
    with run_lock:
        if state["running"] and state.get("sensor_stream") != data["stream"]:
            return jsonify(error="Another recording owns the sensors."), 409
        if browser_stream != data["stream"]:
            browser_stream = data["stream"]
            browser_samples = {"imu": None, "load": None}
        browser_samples.update(updates)
    return jsonify(ok=True)


def _status(message):
    with run_lock:
        state["status"] = message


def _wait(seconds, recorder):
    if recorder.stop_event.is_set():
        raise RuntimeError(recorder.error or "Recorder stopped unexpectedly.")
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if recorder.stop_event.is_set():
            raise RuntimeError(recorder.error or "Recorder stopped unexpectedly.")
        if stop_request.wait(min(0.1, max(0, deadline - time.monotonic()))):
            return


def _run(params):
    global active_recorder
    recorder = None
    try:
        recorder = Recorder(sensor_source=(lambda: _browser_snapshot(params["sensor_stream"]))
                            if params["sensor_mode"] == "bluetooth" else None)
        with run_lock:
            active_recorder = recorder
        label = re.sub(r"[^A-Za-z0-9_-]+", "_", params["name"]).strip("_")[:50] or "experiment"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        folder = BASE_DIR / "data" / (
            f"{label}_h{params['height_cm']:g}_v{params['initial_volume_ml']:g}"
            f"_a{params['angle_deg']:g}_s{params['speed']:g}_{stamp}")
        folder.mkdir(parents=True, exist_ok=False)
        metadata = dict(params, started_at=datetime.now().isoformat(), imu_axis="x",
                        degrees_per_e_unit=motor.DEGREES_PER_E_UNIT,
                        ports={d: device_port(d) for d in
                               (("motor",) if params["sensor_mode"] == "bluetooth" else ("motor", "imu", "load"))})
        (folder / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        _status("Waiting for sensors")
        recorder.start(label, folder, cancel_event=stop_request)
        _wait(0, recorder)
        if not stop_request.is_set():
            _status("Moving to target angle")
            recorder.set_angle_command(params["angle_deg"])
            motor.move_e_to_angle(params["angle_deg"], params["speed"])
            _status("Holding")
            _wait(params["hold_seconds"], recorder)
            _status("Returning to 0 degrees")
            recorder.set_angle_command(0)
            motor.go_e_home(params["speed"])
            _wait(1, recorder)
        _status("Stopped" if stop_request.is_set() else "Completed")
    except InterruptedError:
        _status("Stopped before movement")
    except Exception as exc:
        with run_lock:
            state.update(status="ERROR", error=str(exc))
        # A failed serial exchange leaves position and acknowledgements uncertain.
        # Do not issue further automatic movement after an error.
    finally:
        try:
            if recorder is not None:
                recorder.close()
        finally:
            try:
                motor.disconnect()
            finally:
                with run_lock:
                    state["running"] = False


@app.get("/")
def index():
    return render_template("index.html", default_hold=5)


@app.get("/api/status")
def status():
    with run_lock:
        result = dict(state)
        recorder = active_recorder
    if recorder:
        snapshot = recorder.snapshot()
        if result["error"]:
            snapshot.pop("error")
        result.update(snapshot)
    return jsonify(result)


@app.post("/api/start")
def start():
    global active_recorder
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Expected JSON experiment settings."), 400
    try:
        params = {"name": str(data.get("name", "experiment"))[:80]}
        params["sensor_mode"] = data.get("sensor_mode", "serial")
        if params["sensor_mode"] not in ("serial", "bluetooth"):
            raise ValueError("Choose serial or bluetooth sensors.")
        params["sensor_stream"] = data.get("sensor_stream") if params["sensor_mode"] == "bluetooth" else None
        if params["sensor_mode"] == "bluetooth":
            if not isinstance(params["sensor_stream"], str):
                raise ValueError("Connect both Bluetooth sensors on this page first.")
            samples = _browser_snapshot(params["sensor_stream"])
            if any(s is None or time.monotonic() - s[0] > float(CONFIG["stale_after_s"])
                   for s in samples.values()):
                raise ValueError("Both Bluetooth sensors must be sending fresh readings before starting.")
        for key in ("height_cm", "initial_volume_ml", "angle_deg", "speed", "hold_seconds"):
            value = data.get(key, 5 if key == "hold_seconds" else None)
            params[key] = number(value, key, positive=key in ("height_cm", "angle_deg", "speed"),
                                 nonnegative=key in ("initial_volume_ml", "hold_seconds"))
        if params["angle_deg"] > 120:
            raise ValueError("Target angle cannot exceed 120 degrees.")
        validate_ports(*(("motor",) if params["sensor_mode"] == "bluetooth" else ("motor", "imu", "load")))
    except (TypeError, ValueError) as exc:
        return jsonify(error=str(exc)), 400
    with run_lock:
        if state["running"]:
            return jsonify(error="An experiment is already running."), 409
        stop_request.clear()
        active_recorder = None
        state.update(running=True, status="Starting", error="", sensor_stream=params["sensor_stream"])
        threading.Thread(target=_run, args=(params,), daemon=True).start()
    return jsonify(ok=True), 202


@app.post("/api/stop")
def stop():
    stop_request.set()
    return jsonify(ok=True)


if __name__ == "__main__":
    # A reloader or multiple worker processes could open the same hardware twice.
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
