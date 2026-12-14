"""List serial ports without opening them or moving the controller."""
from serial.tools import list_ports


def main():
    ports = sorted(list_ports.comports(), key=lambda item: item.device)
    if not ports:
        print("No serial ports found. Connect your USB devices and try again.")
    for port in ports:
        print(f"{port.device}: {port.description}\n  {port.hwid}")


if __name__ == "__main__":
    main()
