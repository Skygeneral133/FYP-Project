"""Shared laptop settings. Relative paths are resolved beside this file."""
import json
import math
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def number(value, name, *, positive=False, nonnegative=False):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite.")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive.")
    if nonnegative and value < 0:
        raise ValueError(f"{name} cannot be negative.")
    return value


def device_port(device, override=None):
    port = override or os.environ.get(f"POUR_{device.upper()}_PORT") or CONFIG[f"{device}_port"]
    if not isinstance(port, str) or not port.strip():
        raise ValueError(
            f"Set {device}_port in {CONFIG_PATH} (for example COM3). "
            "Run python list_ports.py to find your ports."
        )
    return port.strip()


def validate_ports(*devices):
    ports = [device_port(device).casefold() for device in devices]
    if len(ports) != len(set(ports)):
        raise ValueError("Motor, IMU and load cell must use different serial ports.")
