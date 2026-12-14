# Laptop pouring controller

These are standalone laptop versions of the Pi scripts. The original files are
unchanged. Python runs on your laptop and sends the existing Marlin-style G-code
directly to the motor controller over USB serial. No Pi, GPIO, or SSH is needed.
The controller must still run compatible firmware; this does not drive bare
stepper motors directly from USB.

## Set up on Windows

Open PowerShell in this folder and run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe list_ports.py
```

Connect the motor controller, IMU and load-cell microcontroller by USB. Edit
`config.json` with the ports shown by `list_ports.py`, for example:

```json
"motor_port": "COM3",
"imu_port": "COM4",
"load_port": "COM5"
```

These are examples, not detected ports. Port settings start empty deliberately;
the scripts will ask you to configure them rather than guess which device is the
motor. Recheck ports after reconnecting devices. Close other serial monitors
before running a script. Install the USB device's driver if Windows does not
show its COM port.

The default baud rates preserve the Pi setup: motor 115200, IMU 9600, load cell
115200. Linux/macOS serial device names also work in the same config.
Optional environment overrides are `POUR_MOTOR_PORT`, `POUR_IMU_PORT` and
`POUR_LOAD_PORT`. Settings and output paths are relative to this folder,
regardless of your terminal's working directory.

## Move from the laptop

```powershell
.\.venv\Scripts\python.exe read_postion.py
.\.venv\Scripts\python.exe move_xyze.py
```

The original misspelling `read_postion.py` is preserved. The movement prompt
follows the original script: select `x`, `y`, `z` or `e`, then enter repeated
values. Use `back` to change axes, `home` to return all axes, or `quit` to exit.
Speeds stay fixed at X/Y 300, Z 60 and E 30, with no extra speed prompt. X/Y/Z use relative distances in mm; E uses an absolute angle in
degrees. These two commands also accept `--port COM3` to override the motor port.
Only the motor port is required for movement; sensors are needed for recording.

For your own script in this folder:

```python
from movement_func import connect, move_x, move_e_to_angle, disconnect

try:
    connect()  # configured motor port; connect("COM3") also works
    move_x(5, speed=300)
    move_e_to_angle(30, speed=20)
finally:
    disconnect()
```

Other preserved functions: `move_y`, `move_z`, `move_e` (relative E units),
`move_e_angle` (relative degrees), `set_home`, `set_e_home`, `go_home`,
`go_e_home`, `go_to_preset` and `home`.

Feed rates are **mm/minute for XYZ** and **E-units/minute for E**, not mm/second
or degrees/second. For example `move_x(5, 300)` requests 5 mm at 5 mm/s.

## Establish the zero and calibration

Place the mechanism at your intended reference, then call `set_home()` and
`set_e_home()` from `movement_func.py` (or use `sethome` and `setehome` in the
terminal recorder) to label that position/orientation zero. These commands do not move
the mechanism. `home` moves to configured XYZ coordinates in Z, X, Y order and
then returns E to zero; it does not perform endstop homing (`G28`). Zero must
be established again if the controller loses its reference or resets, including
on USB reconnection if your board resets when its port opens. Keep the same
serial connection open while establishing and using a zero.

`degrees_per_e_unit` defaults to **40.38**, matching the original
`movement_func.py`. The original `move_xyze.py` used **45.38**, so verify your
measured calibration before using absolute angles. All new scripts share one
value. Positive requested angles still command negative E coordinates, matching
the original direction. `M302 P1` retains the original cold-extrusion setting
because the E driver turns the beaker.

The example sequences run only when explicitly selected:

```powershell
.\.venv\Scripts\python.exe test_moving.py xyz
.\.venv\Scripts\python.exe test_moving.py pour
```

`xyz` moves XYZ out and back and rotates to 30 degrees and back. `pour` preserves
the original 100-degree target at speed 20, waits three seconds and returns only
E to zero. It does not automatically move XYZ to a presumed home.

## Record experiments

For terminal recording with manual motor commands:

```powershell
.\.venv\Scripts\python.exe record_experiment.py
```

For the browser dashboard:

```powershell
.\.venv\Scripts\python.exe web_pouring_recorder.py
```

Open http://127.0.0.1:5000 on the laptop. Run only one control/recording program
at a time. The web server binds to localhost and must run as a single process
without the Flask reloader. `web_pouring_recorder.py` in the original folder
contained Markdown documentation rather than executable Python; this folder
supplies an actual server for its dashboard.

The dashboard now combines Bluetooth sensor monitoring and experiment recording.
In Chrome or Edge on Windows, select **Browser Bluetooth**, click **Connect IMU**
and choose `IMUArduino`, then click **Connect load cell** and choose
`LoadCellArduino`. Reset the IMU angle and tare the load cell as needed before
starting. You do not need to run `combined_imu_load.html` or a second HTTP server.
Keep the dashboard tab open and active throughout the run. Only the motor needs
a configured COM port in Bluetooth mode. Choose **USB serial** to use the original
three-port recording workflow.

Bluetooth uses the same service, data and command UUIDs as the standalone monitor.
It expects `angleX,angularVelocityX` from the IMU and `weight,pouringRate` from the
load cell, and sends `RESET` / `TARE` commands. Readings are forwarded to Flask in
batches about every 100 ms; the CSV still samples at the configured rate (20 Hz by
default). Age columns include time waiting in the browser before upload, but do
not include transport latency or the sensor's internal delay. Bluetooth provides
only X angle and X angular velocity, so Y/Z angle, GY, GZ and accelerometer columns
stay blank.
Upload `firmware/imu_x/imu_x.ino` to the IMU Arduino, then reconnect and reset at
the starting orientation. This sketch calculates the X angle and transmits X angular velocity. The
two-number BLE packet does not identify its axis: replace any Y/Z firmware
before using the X dashboard. USB serial also requires this X-axis sketch and
expects `Angle X` / `Acc X` lines; old Y-angle lines are rejected before motion.
USB sensor readings appear on the dashboard while recording.
The X sketch streams USB serial even when no Bluetooth device is connected.

If Bluetooth readings become older than `stale_after_s`, the recorder reports an
error and does not request further automatic motion. A motor move already sent
may still complete. Closing or refreshing the tab loses its sensor connections;
reconnect both sensors before another run. Reset, tare and connection controls
are disabled during a run. Hardware pairing and actual motion must be checked
with the rig; software checks do not establish calibration or physical position.

The web run waits for fresh sensor readings, starts a CSV, moves E to the target,
holds, returns E to zero and records one second of settling. Height and initial
volume are recorded metadata; they do not position XYZ or dispense a set volume.
Web CSVs and `metadata.json` are saved together under `data/` in an experiment
folder. Terminal CSVs go directly into `data/`.

Both recorders preserve the original CSV columns and sensor formats:

```text
Angle X: 1 | GY: 2 | GX: 3 | GZ: 4 | Acc X: 5 | Acc mag: 6
Weight: 10 g Pouring Rate: 2 g/s
```

The CSV uses the latest readings at 20 Hz, with age columns. Values older than
one second are blank. Both sensors must report fresh data within 15 seconds;
these values are configurable. A sensor disconnection or file error ends the
run and is reported. Terminal `e` means relative degrees; `t` means absolute
degrees. Motor events are logged in the same process as the commands.

Stop / return is a controlled return after the current blocking move finishes,
not an emergency stop. Errors do not trigger further automatic motion.
Closing a serial connection or stopping Python does not cancel queued movement.
Test direction, calibration and clear travel paths with the hardware attended
before a liquid run. The scripts have no knowledge of your machine's physical
travel limits. Firmware may reject G-code or clamp movement; an `ok` reply is
not independent confirmation of physical position.

## Offline verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests simulate serial devices. They do not open real COM ports or move
hardware. Actual device communication, calibration and travel remain to be
verified with your hardware.
