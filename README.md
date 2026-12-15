# lionchief-cuckoo

Turns a Lionel **LionChief Bluetooth** train into a cuckoo clock. A Raspberry Pi
talks to the engine over Bluetooth and, at set show times (by default 9am, 5pm,
7pm and 9pm), toots the hour on the whistle, rings the bell, runs one lap of the
room and stops.

It also runs the lights for a Boston Christmas village: a weather beacon on the
Berkeley Building and a [CheerLights](https://cheerlights.com) Hancock Tower,
driven by an Arduino Uno.

Built for a Christmas village display. Tested on a LionChief Bluetooth
*Pennsylvania Flyer* running on an elevated loop near the ceiling, with a
Raspberry Pi 3.

## What's in here

| File | What it does |
|---|---|
| `train/train_service.py` | The always-on train service. Holds the Bluetooth connection, runs the show at each show time, reconnects if the link drops |
| `train/cuckoo.py` | The show itself, plus one-off commands for testing (`--test`, `--probe`, `--force`, `--dry-run`) |
| `train/lionchief.py` | Minimal LionChief Bluetooth driver |
| `train/scan.py` | Finds your engine's Bluetooth address |
| `config.example.toml` | Train settings template: copy to `config.toml` (stays in the top folder) |
| `lights/` | Village lights: weather beacon, CheerLights, the Arduino sketches (see [Village lights](#village-lights)) |
| `systemd/` | `train.service` and `lights.service`: start the services at boot and restart them if they crash |
| `setup_sd.sh` | Writes Wi-Fi/user/SSH settings onto a Pi SD card when Raspberry Pi Imager's customisation doesn't apply (see step 1) |

## What you need

- A LionChief **Bluetooth** engine. The ones controlled by the LionChief phone app; plain RF-remote-only engines won't work
- Raspberry Pi 3 or newer (built-in Bluetooth). A Pi 3 is plenty
- A 16GB+ microSD card
- Power for the Pi: the official 5.1V 2.5A supply is best, but any USB block rated **2A or more** with a short, decent cable works. A small 1A phone cube is not enough

## Setup

### 1. Flash the SD card

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/).
   **On macOS 12 (Monterey) or older**, the current Imager won't install. Use
   [v1.9.6](https://github.com/raspberrypi/rpi-imager/releases/tag/v1.9.6)
   instead, which runs on macOS 11+.
2. Choose your Pi model, then **Raspberry Pi OS (other) → Raspberry Pi OS Lite (64-bit)**
   (the desktop version also works, it's just slower on a Pi 3), then your SD card.
3. When asked about **OS customisation**, click **Edit Settings** and set:
   - hostname `trainpi`, username **`pi`** (the systemd file expects this) and a password
   - your Wi-Fi network and Wi-Fi country
   - your time zone (this decides what "9am" means)
   - **Services** tab: enable SSH with password authentication
4. Write the card.

**If the settings don't stick** (the Pi never shows up on your network): older
Imager versions don't fill in the setup files newer Raspberry Pi OS images use.
Put the card back in your Mac and run:

```bash
bash setup_sd.sh
```

It asks for your Wi-Fi name and password and a password for the `pi` user (typed
at prompts, not saved in the script) and writes them onto the card. Edit the
`TIMEZONE` and `COUNTRY` values at the top of the script first if you're not in
US Eastern time. After the Pi boots it leaves two status files on the card,
`cloudinit-ran.txt` and `trainpi-status.txt`, which help if it still doesn't connect.

### 2. Boot and connect

Put the card in the Pi, plug in power and wait about 5 minutes (first boot sets
itself up and may restart). Then from your computer:

```bash
ssh pi@trainpi.local
```

Notes:
- The **Pi 3 only works on 2.4GHz Wi-Fi.** Most routers broadcast both bands under
  one name, which is fine. A 5GHz-only network won't work.
- If `trainpi.local` isn't found, look up the Pi's IP address in your router's device list
  and use `ssh pi@<ip>`, or plug in an HDMI monitor and keyboard to see what's happening.

### 3. Install

On the Pi:

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git python3-venv bluez
git clone https://github.com/cdelaney314/lionchief-cuckoo.git ~/AutomatedTrains
cd ~/AutomatedTrains
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml
```

(`systemd/train.service` expects the code in `/home/pi/AutomatedTrains`. If you clone
elsewhere or use a different username, edit the paths and `User=` in that file.)

Check the power supply is good enough: `vcgencmd get_throttled` should print
`throttled=0x0`. Anything else means under-voltage, so try a stronger block or shorter cable.

### 4. Find the engine

Put the engine on powered track and **close the LionChief app on your phone**:
the engine accepts only one Bluetooth connection at a time. (The handheld remote
doesn't use Bluetooth, so it can stay on.)

```bash
.venv/bin/python train/scan.py --probe
```

Copy the address marked `<-- LIONCHIEF TRAIN` into `config.toml` (`nano config.toml`).

### 5. Test, in this order

```bash
.venv/bin/python train/cuckoo.py --dry-run   # rehearsal, no Bluetooth
.venv/bin/python train/cuckoo.py --test      # connects, headlight on, one toot (doesn't move)
.venv/bin/python train/cuckoo.py --probe     # tries every command, reports which your engine accepts (doesn't move)
.venv/bin/python train/cuckoo.py --force     # a full run right now
```

When it connects, the engine's "seeking" sound (a repeating three-note tone) stops.
For the `--force` run, watch the track. **Ctrl+C** stops it and sends a stop to the
engine.

**Make one show = one lap:** time a lap at your `cruise_speed` with a stopwatch,
then set `run_seconds` to that time minus 2-3 seconds (the train covers some
track speeding up and slowing down). Ours: a 45 s lap at speed 8 → `run_seconds = 42`.
The train stops by time, not position, so it lands within a few inches of where
it started rather than at exactly the same spot.

### 6. Run it on a schedule

```bash
sudo cp systemd/train.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now train
journalctl -u train -f        # live log (Ctrl+C stops watching, not the train)
```

The service stays connected to the engine all the time, so the seeking sound
doesn't play between shows. It:

- runs a show at the top of each hour in `run_hours` (default `[9, 17, 19, 21]`)
- **catches up a late show:** if the engine wasn't connected at show time but
  connects within 15 minutes, the show runs then (the log says "N min late");
  after that it's logged as missed. The last show time is kept in `.last_show`,
  so reconnects and restarts never repeat a show
- keeps the headlight on from the first show to the last, off overnight
- starts by itself after a reboot or power cut

**What a show does:** headlight on → toots the hour on the whistle (5 toots at
5pm) → conductor announcement (if the engine supports it) → bell → eases up to
`cruise_speed` → runs for `run_seconds` → bell while slowing to a stop → two
short toots. About a minute in all.

**Extra show on demand** (e.g. for guests). This sends the service a signal; it
doesn't stop it:

```bash
sudo systemctl kill -s USR1 --kill-whom=main train
```

Handy shortcut: `echo "alias extralap='sudo systemctl kill -s USR1 --kill-whom=main train'" >> ~/.bashrc`,
then just type `extralap`.

**Settings** (`config.toml`; restart the service after changing: `sudo systemctl restart train`):

| Setting | What it does |
|---|---|
| `address` | Engine's Bluetooth address (from `scan.py`) |
| `cruise_speed` | Speed during the lap, 0-31 |
| `run_seconds` | How long it runs at cruise speed |
| `run_hours` | Show times, 24h clock, e.g. `[9, 17, 19, 21]` |
| `cuckoo_toots` | `false` to skip toots counting the hour |
| `announce` | `false` to skip the conductor announcement |

**While the service is running, `cuckoo.py` can't connect** (one connection at a
time). Stop it first with `sudo systemctl stop train`, then `start` it again
afterwards, or use the extra show above instead.

## Village lights

The Pi works out the colors; an **Arduino Uno** plugged into the Pi by USB
drives the LEDs. Files are in `lights/`.

- **Berkeley Building:** weather beacon (`weather.py`)
- **Hancock Tower:** the worldwide [CheerLights](https://cheerlights.com) color
  (`cheerlights.py`). Anyone can change it, e.g. by posting `#cheerlights purple`
  on Bluesky. Followed live over MQTT (`mqtt.cheerlights.com`), with ThingSpeak
  polling as a fallback.

The beacon follows the real one's rhyme, using the National Weather Service
hourly forecast for Back Bay (no API key needed):

| Forecast (next 12 h) | Beacon |
|---|---|
| Snow, sleet or freezing rain (40%+ chance) | flashing red |
| Rain or showers (40%+ chance) | steady red |
| Mostly cloudy or worse for half the hours | flashing blue |
| Otherwise | steady blue |

**Arduino:**
1. Arduino IDE → Tools → Manage Libraries: install **ArduinoJson** (v7).
2. Wire the LEDs (plain 4-leg RGB LEDs, common cathode), each color leg through
   its own 220 Ω resistor, longest leg → GND:
   - Berkeley beacon: red → pin 9, blue → pin 11 (green → pin 10 optional; the beacon only uses red and blue)
   - Hancock: red → pin 5, green → pin 6, blue → pin 3

   For common-anode LEDs, put the longest leg on 5V and set `COMMON_ANODE = true` in the sketch.
3. Wiring test: upload `lights/arduino/blink_red/blink_red.ino`. The LED should blink red.
4. Upload `lights/arduino/village_lights/village_lights.ino`, then test from the
   Serial Monitor (115200 baud, "Newline" line ending) by pasting
   `{"id":"berkeley","rgb":[0,0,255],"fx":"flash"}` or
   `{"id":"hancock","rgb":[0,255,0],"fx":"steady"}`. Reply: `{"ok":true,"id":"..."}`.

**Pi:**
```bash
cd ~/AutomatedTrains
.venv/bin/pip install -r requirements.txt          # adds pyserial, paho-mqtt
cd lights
../.venv/bin/python weather.py                      # what the beacon should show and why
../.venv/bin/python cheerlights.py                  # live CheerLights color (Ctrl+C to stop)
../.venv/bin/python lights_service.py --set blue flash   # wiring test via the Uno
../.venv/bin/python lights_service.py --set green steady --id hancock
../.venv/bin/python lights_service.py --once        # real forecast, sent once
sudo cp ../systemd/lights.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lights
journalctl -u lights -f
```

## Updating

On the Pi, pull the latest from GitHub:

```bash
cd ~/AutomatedTrains
git pull
sudo systemctl restart train lights
```

Or, to try changes from your computer before committing them, copy them over from
your local checkout (this leaves the Pi's `config.toml` and `.venv` alone):

```bash
scp requirements.txt config.example.toml pi@trainpi.local:~/AutomatedTrains/
scp -r train lights pi@trainpi.local:~/AutomatedTrains/
scp systemd/*.service pi@trainpi.local:~/AutomatedTrains/systemd/
ssh pi@trainpi.local 'sudo systemctl restart train lights'
```

If you change a file in `systemd/`, also run on the Pi:
`sudo cp systemd/*.service /etc/systemd/system/ && sudo systemctl daemon-reload`.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ssh` hangs, Pi not on the network | Wi-Fi settings didn't apply: see `setup_sd.sh` in step 1. Also check 2.4GHz and power |
| `BleakGATTProtocolError ... Unlikely Error`, or `Service Discovery has not been performed yet` right after a command | The engine rejected a command and/or dropped the connection. Run `--probe` to see which. On our engine it was the **volume** command (the engine has no volume setting), so volume is off by default (`send_volume = false`) |
| `--test` says it worked but the train didn't move | Expected: `--test` only does lights and one toot. Use `--force` for a run |
| Can't connect at all | The LionChief app (or the service) is already connected. Close the app / stop the service |
| `Device with address ... was not found`, or a show is logged as missed | The engine isn't advertising. Usually the **LionChief app** is still connected: force-quit it and **turn off the phone's Bluetooth**, then power-cycle the track. Also check the track has power |
| `org.bluez.Error.InProgress: Operation already in progress` | Something else is connecting or scanning: stop the service and any `cuckoo.py`. If even `scan.py` fails with it, the Pi's Bluetooth is stuck: `sudo systemctl restart bluetooth`, or `sudo reboot` |
| Random reboots, weak Bluetooth | Power supply too weak: check `vcgencmd get_throttled` |

## Command reference

Commands are written to GATT characteristic `08590f7e-db05-467e-8757-72f6faeb13d4`
as `00 <command bytes> <checksum>`, where checksum = `(-sum(command bytes)) & 0xFF`.

| Command | Bytes | Status on our engine |
|---|---|---|
| Speed (0–31) | `45 <speed>` | works |
| Direction | `46 01` forward / `46 02` reverse | works |
| Horn/whistle | `48 01` on / `48 00` off | works |
| Bell | `47 01` on / `47 00` off | works |
| Lights | `51 01` on / `51 00` off | works |
| Conductor announcement | `4d 00 00` | untested |
| Master volume (0–7) | `4b <level>` | rejected (drops connection) |

The protocol was reverse-engineered by
[Property404/lionchief-controller](https://github.com/Property404/lionchief-controller). Thanks!
