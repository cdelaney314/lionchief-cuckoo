"""Village lights service.

Runs on the Pi. Works out what each building should show and sends it to the
Arduino Uno (plugged into the Pi by USB) as one JSON line per building:
  - Berkeley Building: weather beacon from the NWS forecast (weather.py)
  - Hancock Tower:     the CheerLights colour (cheerlights.py)

    python lights_service.py                  # run forever (systemd runs this)
    python lights_service.py --once           # weather + CheerLights now, send once, exit
    python lights_service.py --set red flash  # send a fixed look to the Berkeley (wiring test)
    python lights_service.py --set green steady --id hancock
    python lights_service.py --dry-run        # print what would be sent, no Arduino

The Arduino resets when the port opens, so this keeps the port open and resends
every look once a minute; if the Uno is unplugged or restarts, the lights come
back on their own. CheerLights changes are sent within a second or two.
"""

import argparse
import datetime as dt
import glob
import json
import time

from cheerlights import CheerLights
from weather import beacon_now

WEATHER_EVERY = 15 * 60   # seconds between forecast checks (NWS updates ~hourly)
RESEND_EVERY = 60         # seconds between resends to the Arduino
BAUD = 115200

TEST_COLOURS = {"red": (255, 0, 0), "blue": (0, 0, 255), "green": (0, 255, 0),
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


def message(building: str, rgb, fx: str = "steady") -> dict:
    return {"id": building, "rgb": list(rgb), "fx": fx}


def send_and_report(arduino: Arduino, msg: dict):
    reply = arduino.send(msg)
    if not reply.get("ok"):
        log(f"Arduino rejected {msg}: {reply}")
    return reply


def serve(arduino: Arduino, cheer: CheerLights):
    beacon, last_weather = None, 0.0
    hancock = None
    last_send = 0.0
    while True:
        now = time.time()

        # Berkeley: weather beacon
        if beacon is None or now - last_weather >= WEATHER_EVERY:
            try:
                new_beacon, reason = beacon_now()
                if new_beacon != beacon:
                    log(f"Berkeley beacon: {new_beacon[0]}  ({reason})")
                    last_send = 0                # send the change right away
                beacon, last_weather = new_beacon, now
            except Exception as e:
                log(f"weather check failed: {e!r}; keeping the last look")
                last_weather = now - WEATHER_EVERY + 120   # retry in 2 minutes

        # Hancock: CheerLights
        name = cheer.current()
        if name and name != hancock:
            log(f"Hancock (CheerLights): {name}")
            hancock = name
            last_send = 0

        # Send everything we know, on change and once a minute
        if now - last_send >= RESEND_EVERY:
            msgs = []
            if beacon is not None:
                _, rgb, fx = beacon
                msgs.append(message("berkeley", rgb, fx))
            if hancock is not None:
                msgs.append(message("hancock", cheer.rgb(hancock)))
            try:
                for m in msgs:
                    send_and_report(arduino, m)
                last_send = now
            except Exception as e:
                log(f"couldn't reach the Arduino: {e!r}; retrying")
                last_send = now - RESEND_EVERY + 10        # retry in 10 seconds
        time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", help="serial port (default: find the Uno)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--once", action="store_true",
                    help="check weather + CheerLights, send once, exit")
    ap.add_argument("--set", nargs=2, metavar=("COLOUR", "FX"),
                    help=f"send a fixed look ({', '.join(TEST_COLOURS)}; steady/flash)")
    ap.add_argument("--id", default="berkeley", help="building for --set (berkeley or hancock)")
    args = ap.parse_args()

    arduino = Arduino(args.port, args.dry_run)
    cheer = CheerLights(log)
    try:
        if args.set:
            colour, fx = args.set
            print(send_and_report(arduino, message(args.id, TEST_COLOURS[colour], fx)))
        elif args.once:
            (bname, rgb, fx), reason = beacon_now()
            log(f"Berkeley beacon: {bname}  ({reason})")
            print(send_and_report(arduino, message("berkeley", rgb, fx)))
            cname = cheer.current()          # one HTTP read; no need for MQTT here
            if cname:
                log(f"Hancock (CheerLights): {cname}")
                print(send_and_report(arduino, message("hancock", cheer.rgb(cname))))
        else:
            log("village lights service starting")
            cheer.start()
            serve(arduino, cheer)
    except KeyboardInterrupt:
        log("stopped")
    finally:
        cheer.stop()
        arduino.close()


if __name__ == "__main__":
    main()
