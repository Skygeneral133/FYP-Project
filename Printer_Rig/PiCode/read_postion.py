"""Keep the original filename; query position without commanding movement."""
import argparse
import os
import movement_func as motor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="Motor COM port override")
    args = parser.parse_args()
    try:
        if args.port:
            os.environ["POUR_MOTOR_PORT"] = args.port
        motor.read_position()
    finally:
        motor.disconnect()


if __name__ == "__main__":
    main()
