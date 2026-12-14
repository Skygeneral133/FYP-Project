"""Laptop USB serial movement. Speeds are G-code feed rates in units/minute.

Importing this module never connects or moves hardware. Uses the same
Marlin-style G-code and E-axis direction as the original Pi implementation.
"""
from functools import wraps
import threading
import time

import serial
from settings import CONFIG, device_port, number

_ser = None
_lock = threading.RLock()
_listener = None
DEGREES_PER_E_UNIT = number(CONFIG["degrees_per_e_unit"], "Calibration", positive=True)
HOME_X, HOME_Y, HOME_Z = (number(CONFIG[f"home_{axis}"], f"Home {axis}") for axis in "xyz")


def _locked(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        with _lock:
            return function(*args, **kwargs)
    return wrapped


@_locked
def connect(port=None, baudrate=None):
    """Open configured COM port, or an explicit port. Does not send movement."""
    global _ser
    if port is None and baudrate is None and _ser is not None and _ser.is_open:
        return
    selected = device_port("motor", port)
    baud = int(number(baudrate if baudrate is not None else CONFIG["motor_baud"], "Baud", positive=True))
    if _ser is not None and _ser.is_open:
        if _ser.port != selected or _ser.baudrate != baud:
            raise RuntimeError("Disconnect before changing the motor port or baud rate.")
        return
    connection = serial.Serial(selected, baud, timeout=0.2, write_timeout=2)
    try:
        time.sleep(number(CONFIG["startup_delay_s"], "Startup delay", nonnegative=True))
        connection.reset_input_buffer()
    except BaseException:
        connection.close()
        raise
    _ser = connection


@_locked
def disconnect():
    global _ser
    if _ser is not None:
        _ser.close()
        _ser = None


@_locked
def set_command_listener(listener):
    """Install an optional callback(command, state, detail) for recording."""
    global _listener
    _listener = listener


def _notify(command, state, detail=""):
    if _listener is not None:
        _listener(command, state, detail)


@_locked
def _send_and_wait(command, timeout=10):
    """Return response lines after firmware acknowledges a single command.

    A failed exchange closes the connection so a late acknowledgement cannot
    accidentally acknowledge the next command. Never retries motion commands.
    """
    if _ser is None or not _ser.is_open:
        connect()
    timeout = number(timeout, "Timeout", positive=True)
    lines = []
    _notify(command, "sending")
    try:
        _ser.write((command + "\n").encode("ascii"))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            line = _ser.readline().decode("utf-8", errors="replace").strip()
            if not line:
                continue
            lines.append(line)
            lower = line.lower()
            if lower.startswith(("error", "!!", "resend", "rs ")):
                raise RuntimeError(f"{command}: {line}")
            if lower == "ok" or lower.startswith("ok "):
                _notify(command, "completed")
                return lines
            print(line, flush=True)
        raise TimeoutError(f"No confirmation for {command} within {timeout:g}s.")
    except BaseException as exc:
        _notify(command, "error", str(exc))
        disconnect()
        raise


def _motion_timeout(distance, speed):
    return max(60, abs(distance) / speed * 60 + 30)


@_locked
def _move(axis, distance, speed):
    distance = number(distance, "Distance")
    speed = number(speed, "Speed", positive=True)
    _send_and_wait("G91")
    _send_and_wait(f"G1 {axis}{distance:g} F{speed:g}")
    _send_and_wait("M400", timeout=_motion_timeout(distance, speed))
    _send_and_wait("G90")


def move_x(distance, speed=300):
    _move("X", distance, speed)


def move_y(distance, speed=300):
    _move("Y", distance, speed)


def move_z(distance, speed=60):
    _move("Z", distance, speed)


@_locked
def read_position():
    return _send_and_wait("M114")


@_locked
def set_home():
    """Label the current XYZ position zero; does not move or use endstops."""
    _send_and_wait("M400", timeout=300)
    _send_and_wait("G92 X0 Y0 Z0")


@_locked
def go_to_preset(x, y, z, xy_speed=300, z_speed=60):
    x, y, z = (number(v, "Coordinate") for v in (x, y, z))
    xy_speed = number(xy_speed, "XY speed", positive=True)
    z_speed = number(z_speed, "Z speed", positive=True)
    _send_and_wait("G90")
    for axis, target, speed in (("Z", z, z_speed), ("X", x, xy_speed), ("Y", y, xy_speed)):
        _send_and_wait(f"G1 {axis}{target:g} F{speed:g}")
        _send_and_wait("M400", timeout=300)


def go_home():
    """Return XYZ to logical zero in Z, X, Y order. Requires a valid zero."""
    go_to_preset(0, 0, 0)


@_locked
def move_e(distance, speed=30):
    distance = number(distance, "E distance")
    speed = number(speed, "E speed", positive=True)
    _send_and_wait("M302 P1")
    _send_and_wait("G90")
    _send_and_wait("M83")
    _send_and_wait(f"G1 E{distance:g} F{speed:g}")
    _send_and_wait("M400", timeout=_motion_timeout(distance, speed))


@_locked
def set_e_home():
    """Label the current beaker orientation zero, without moving."""
    _send_and_wait("M302 P1")
    _send_and_wait("M400", timeout=300)
    _send_and_wait("G92 E0")


def move_e_angle(angle_deg, speed=30):
    angle = number(angle_deg, "Angle")
    calibration = number(DEGREES_PER_E_UNIT, "Calibration", positive=True)
    move_e(-angle / calibration, speed)


@_locked
def move_e_to_angle(angle_deg, speed=30):
    angle = number(angle_deg, "Angle")
    speed = number(speed, "E speed", positive=True)
    calibration = number(DEGREES_PER_E_UNIT, "Calibration", positive=True)
    target_e = -angle / calibration
    _send_and_wait("M302 P1")
    _send_and_wait("M400", timeout=300)
    _send_and_wait("G90")
    _send_and_wait("M82")
    _send_and_wait(f"G1 E{target_e:.6f} F{speed:g}")
    # Absolute travel may start anywhere, so retain a generous bounded wait.
    _send_and_wait("M400", timeout=max(300, _motion_timeout(target_e, speed)))
    _send_and_wait("M83")


def go_e_home(speed=30):
    move_e_to_angle(0, speed)


@_locked
def home():
    """Return to configured XYZ coordinates, then logical E zero; no G28."""
    go_to_preset(HOME_X, HOME_Y, HOME_Z)
    go_e_home()


if __name__ == "__main__":
    try:
        set_home()
    finally:
        disconnect()
