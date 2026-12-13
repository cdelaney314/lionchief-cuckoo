"""Follow the CheerLights colour (https://cheerlights.com) for the Hancock Tower.

Anyone in the world can set the CheerLights colour (Bluesky "#cheerlights red",
the CheerLights Discord, or the Android app); every CheerLights light follows it.

Listens on the CheerLights MQTT broker, so changes arrive within a second, and
falls back to polling ThingSpeak once a minute if MQTT can't connect.

    python cheerlights.py      # print the colour now and each time it changes
"""

import threading
import time
import urllib.request

BROKER = "mqtt.cheerlights.com"   # port 1883, no login; topics hold the current colour
PORT = 1883
TOPIC = "color"
HTTP_URL = "https://api.thingspeak.com/channels/1417/field/1/last.txt"
POLL_EVERY = 60                   # seconds, only while MQTT is down
USER_AGENT = "village-lights/1.0"

# The eleven CheerLights colours, tuned for an RGB LED. (The official HEX values
# are web colours: e.g. green #008000 is half brightness and oldlace looks white.)
COLOURS = {
    "red":     (255, 0, 0),
    "green":   (0, 255, 0),
    "blue":    (0, 0, 255),
    "cyan":    (0, 255, 255),
    "white":   (255, 255, 255),
    "oldlace": (255, 170, 80),    # warm white
    "purple":  (120, 0, 200),
    "magenta": (255, 0, 255),
    "yellow":  (255, 180, 0),
    "orange":  (255, 60, 0),
    "pink":    (255, 40, 90),
}


def _print_log(msg: str):
    print(msg, flush=True)


class CheerLights:
    def __init__(self, log=_print_log):
        self.log = log
        self._name = None
        self._lock = threading.Lock()
        self._client = None
        self._last_poll = 0.0

    # ---- current colour ----
    def _set(self, name: str, source: str):
        name = name.strip().lower().replace(" ", "")
        if name not in COLOURS:
            self.log(f"CheerLights: ignoring unknown colour {name!r} from {source}")
            return
        with self._lock:
            self._name = name

    def current(self):
        """The latest colour name, or None if we haven't heard one yet.
        Polls over HTTP (at most once a minute) whenever MQTT is down."""
        mqtt_up = self._client is not None and self._client.is_connected()
        if not mqtt_up and time.time() - self._last_poll >= POLL_EVERY:
            self._last_poll = time.time()
            try:
                self._set(self._poll_http(), "http")
            except Exception as e:
                self.log(f"CheerLights: HTTP fallback failed: {e!r}")
        with self._lock:
            return self._name

    @staticmethod
    def rgb(name: str):
        return COLOURS[name]

    # ---- MQTT ----
    def start(self):
        try:
            import paho.mqtt.client as mqtt
        except ImportError:
            self.log("CheerLights: paho-mqtt not installed; polling over HTTP instead")
            return
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

        def on_connect(c, userdata, flags, reason_code, properties):
            if reason_code.is_failure:
                self.log(f"CheerLights: MQTT connect refused: {reason_code}")
                return
            c.subscribe(TOPIC)   # the broker immediately sends the current colour
            self.log("CheerLights: MQTT connected")

        def on_disconnect(c, userdata, flags, reason_code, properties):
            self.log(f"CheerLights: MQTT disconnected ({reason_code}); will reconnect")

        def on_message(c, userdata, msg):
            self._set(msg.payload.decode(errors="replace"), "mqtt")

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        client.reconnect_delay_set(min_delay=5, max_delay=120)
        client.connect_async(BROKER, PORT, keepalive=60)
        client.loop_start()      # runs in a background thread and reconnects itself
        self._client = client
        # Give MQTT ~10 s to connect before falling back to HTTP polling.
        self._last_poll = time.time() - POLL_EVERY + 10

    def stop(self):
        if self._client is not None:
            self._client.loop_stop()
            self._client.disconnect()

    # ---- HTTP fallback ----
    @staticmethod
    def _poll_http() -> str:
        req = urllib.request.Request(HTTP_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode()


if __name__ == "__main__":
    cl = CheerLights()
    cl.start()
    last = None
    try:
        while True:
            name = cl.current()
            if name and name != last:
                print(f"{time.strftime('%H:%M:%S')}  CheerLights is {name.upper()}  rgb={cl.rgb(name)}")
                last = name
            time.sleep(1)
    except KeyboardInterrupt:
        cl.stop()
