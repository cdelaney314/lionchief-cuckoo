"""Village lights service.

Runs on the Pi. Works out what each building should show and sends it to the
Arduino Uno (plugged into the Pi by USB) as one JSON line per building.
Currently: the Berkeley Building weather beacon.

    python lights_service.py                 # run forever (systemd runs this)
    python lights_service.py --once          # check the weather, send once, exit
    python lights_service.py --set red flash # send a fixed look (wiring test)
    python lights_service.py --dry-run       # print what would be sent, no Arduino

The Arduino resets when the port opens, so this keeps the port open and resends
the current look every minute; if the Uno is unplugged or restarts, the beacon
comes back on its own.
"""

import argparse
import datetime as dt
import glob
import json
import time

from weather import beacon_now

WEATHER_EVERY = 15 * 60   # seconds between forecast checks (NWS updates ~hourly)
RESEND_EVERY = 60         # seconds between resends to the Arduino
BAUD = 115200

COLOURS = {"red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 255, 0),
           "white": (255, 255, 255), "off": (0, 0, 0)}


def log(msg: str):
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}", flush=True)


def find_port() -> str:
    """The Uno usually shows up as /dev/ttyACM0 on the Pi."""
    for pattern in ("/dev/serial/by-id/*Arduino*", "/dev/ttyACM*", "/dev/ttyUSB*",
                    "/dev/cu.usbmodem*"):          # last one: a Mac, for testing
        ports = sorted(glob.glob(pattern))
        if ports:
            return ports[0]
    raise RuntimeError("Arduino not found. Is the Uno plugged in by USB?")


class Arduino:
    def __init__(self, port: str = None, dry_run: bool = False):
        self.port_name = port
        self.dry_run = dry_run
        self.ser = None

    def _open(self):
        import serial  # pyserial; imported here so --dry-run works without it
        name = self.port_name or find_port()
        self.ser = serial.Serial(name, BAUD, timeout=2)
        log(f"opened {name}; waiting for the Uno to start")
        deadline = time.time() + 5          # opening the port resets the Uno
        while time.time() < deadline:
            if b"ready" in self.ser.readline():
                break
        self.ser.reset_input_buffer()

    def send(self, message: dict) -> dict:
        text = json.dumps(message, separators=(",", ":"))
        if self.dry_run:
            log(f"[dry-run] would send {text}")
            return {"ok": True}
        try:
            if self.ser is None:
                self._open()
            self.ser.write(text.encode() + b"\n")
            reply = self.ser.readline().decode(errors="replace").strip()
            return json.loads(reply) if reply else {"ok": False, "error": "no reply"}
        except Exception:
            self.close()                     # reopen next time
            raise

    def close(self):
        if self.ser is not None:
            try:
                self.ser.close()
            finally:
                self.ser = None


def berkeley_message(rgb, fx) -> dict:
    return {"id": "berkeley", "rgb": list(rgb), "fx": fx}


def send_and_report(arduino: Arduino, message: dict):
    reply = arduino.send(message)
    if not reply.get("ok"):
        log(f"Arduino rejected {message}: {reply}")
    return reply


def serve(arduino: Arduino):
    look, last_weather, last_send = None, 0.0, 0.0
    while True:
        now = time.time()
        if look is None or now - last_weather >= WEATHER_EVERY:
            try:
                new_look, reason = beacon_now()
                if new_look != look:
                    log(f"Berkeley beacon: {new_look[0]}  ({reason})")
                look, last_weather = new_look, now
                last_send = 0                # send the change right away
            except Exception as e:
                log(f"weather check failed: {e!r}; keeping the last look")
                last_weather = now - WEATHER_EVERY + 120   # retry in 2 minutes
        if look is not None and now - last_send >= RESEND_EVERY:
            try:
                _, rgb, fx = look
                send_and_report(arduino, berkeley_message(rgb, fx))
                last_send = now
            except Exception as e:
                log(f"couldn't reach the Arduino: {e!r}; retrying")
                last_send = now - RESEND_EVERY + 10        # retry in 10 seconds
        time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", help="serial port (default: find the Uno)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--once", action="store_true", help="check weather, send once, exit")
    ap.add_argument("--set", nargs=2, metavar=("COLOUR", "FX"),
                    help=f"send a fixed look, e.g. --set red flash ({', '.join(COLOURS)}; steady/flash)")
    args = ap.parse_args()

    arduino = Arduino(args.port, args.dry_run)
    try:
        if args.set:
            colour, fx = args.set
            print(send_and_report(arduino, berkeley_message(COLOURS[colour], fx)))
        elif args.once:
            (name, rgb, fx), reason = beacon_now()
            log(f"Berkeley beacon: {name}  ({reason})")
            print(send_and_report(arduino, berkeley_message(rgb, fx)))
        else:
            log("village lights service starting")
            serve(arduino)
    except KeyboardInterrupt:
        log("stopped")
    finally:
        arduino.close()


if __name__ == "__main__":
    main()
