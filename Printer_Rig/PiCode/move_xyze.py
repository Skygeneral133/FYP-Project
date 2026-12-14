"""Original jogging interaction using the laptop serial connection."""
import argparse
import math
import os
import movement_func as motor
from settings import device_port


def run_home():
    motor.home()
    print("Homing complete. Ready for more movement.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="Motor port override, e.g. COM3")
    args = parser.parse_args()
    try:
        if args.port:
            os.environ["POUR_MOTOR_PORT"] = args.port
        motor.connect()
        print(f"Connected to {device_port('motor')}")
        print("Select x, y, z, e, home, or quit.")
        print("X/Y/Z: enter movement distances in mm.")
        print("E: enter an absolute angle in degrees.")
        print("'back' changes axis. 'home' homes all axes.")
        print("'quit' exits.")

        while True:
            axis = input("\nAxis [x/y/z/e/home/quit]: ").strip().upper()
            if axis == "QUIT":
                break
            if axis == "HOME":
                run_home()
                continue
            if axis not in ("X", "Y", "Z", "E"):
                print("Choose x, y, z, e, home, or quit.")
                continue

            while True:
                prompt = ("E angle in deg [back/home/quit]: " if axis == "E"
                          else f"{axis} distance in mm [back/home/quit]: ")
                value = input(prompt).strip().lower()
                if value == "quit":
                    motor._send_and_wait("G90")
                    motor._send_and_wait("M83")
                    return
                if value == "home":
                    run_home()
                    break
                if value == "back":
                    break
                try:
                    distance = float(value)
                    if not math.isfinite(distance):
                        raise ValueError()
                except ValueError:
                    print("Enter a valid number.")
                    continue

                if axis == "E":
                    motor.move_e_to_angle(distance, 30)
                    print(f"Moved E-axis to {distance:g} degrees.")
                else:
                    speed = 60 if axis == "Z" else 300
                    getattr(motor, f"move_{axis.lower()}")(distance, speed)
                    print(f"Moved {axis} by {distance:g} mm.")
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Controller motion may continue.")
    finally:
        motor.disconnect()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"[ERROR] {exc}")
