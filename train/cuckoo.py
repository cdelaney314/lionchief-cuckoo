"""The hourly 'cuckoo clock' train run.

Usage:
    python cuckoo.py              # run once now (respects quiet hours)
    python cuckoo.py --force      # run even outside quiet hours
    python cuckoo.py --dry-run    # print what would happen, no Bluetooth
    python cuckoo.py --test       # quick connection test: lights + one toot
    python cuckoo.py --probe      # try each command alone, report which work (no motion)

For the always-on hourly schedule, use train_service.py (systemd/train.service).
"""

import argparse
import asyncio
import datetime as dt
import sys
import time

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:
    import tomli as tomllib  # older Python: pip install tomli
from pathlib import Path

from lionchief import LionChief

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent          # repo root: config.toml and .last_show live here


def load_config(path: Path) -> dict:
    if not path.exists():
        sys.exit(f"Missing {path}. Copy config.example.toml to config.toml and set your train's address.")
    with open(path, "rb") as f:
        return tomllib.load(f)


class DryRunTrain:
    """Stands in for the real train so you can test the routine anywhere."""

    def __init__(self, *_):
        self.speed = 0

    async def __aenter__(self):
        print("[dry-run] connected")
        return self

    async def __aexit__(self, *exc):
        print("[dry-run] disconnected")

    def __getattr__(self, name):
        async def fake(*args, **kwargs):
            print(f"[dry-run] {name}{args}")
            if name == "set_speed":
                self.speed = args[0]
            elif name == "ramp_to":
                self.speed = args[0]
        return fake


async def optional(label: str, coro):
    """Nice-to-have commands: if the engine rejects one, warn and carry on."""
    try:
        await coro
    except Exception as e:
        print(f"Skipping {label}: engine rejected it ({e!r})")


async def probe(train):
    """Try each command on its own and report which ones this engine accepts.
    Never moves the train (speed is only ever set to 0)."""
    checks = [
        ("speed 0", lambda: train.set_speed(0)),
        ("lights on", lambda: train.lights(True)),
        ("direction forward", lambda: train.set_forward(True)),
        ("horn on", lambda: train.horn(True)),
        ("horn off", lambda: train.horn(False)),
        ("bell on", lambda: train.bell(True)),
        ("bell off", lambda: train.bell(False)),
        ("conductor announcement", lambda: train.speak()),
        # Volume last: on this engine it seems to drop the connection.
        ("master volume 5", lambda: train.master_volume(5)),
    ]
    results = []
    for label, make in checks:
        try:
            await make()
            results.append((label, "OK"))
        except Exception as e:
            results.append((label, f"FAILED  {e!r}"))
        await asyncio.sleep(1.5)  # time to see/hear each one
        if not getattr(train, "is_connected", True):
            results.append((f"  -> connection dropped after '{label}'", ""))
            break
    print("\nProbe results:")
    for label, result in results:
        print(f"  {label:<24} {result}")


def show_hours(cfg: dict) -> list:
    """Hours (24h clock) with a show. `run_hours = [9, 17, 19, 21]` in config.toml,
    or every hour from first_hour to last_hour if run_hours isn't set."""
    hours = cfg.get("run_hours")
    if hours:
        return sorted(int(h) for h in hours)
    return list(range(cfg.get("first_hour", 9), cfg.get("last_hour", 21) + 1))


def headlight_on(cfg: dict, hour: int) -> bool:
    """Headlight stays on from the first show of the day to the last."""
    hours = show_hours(cfg)
    return bool(hours) and hours[0] <= hour <= hours[-1]


async def routine(train, cfg: dict, hour: int):
    cruise = cfg.get("cruise_speed", 8)

    # Off by default: the volume command (0x4B) drops the connection on this
    # engine. Set the volume with the remote instead; the engine remembers it.
    if cfg.get("send_volume", False):
        await optional("master volume", train.master_volume(cfg.get("volume", 5)))
    await train.lights(True)
    await train.set_forward(True)

    if cfg.get("cuckoo_toots", True):
        await train.toot(times=(hour % 12) or 12)
        await asyncio.sleep(1)

    if cfg.get("announce", True):
        await optional("conductor announcement", train.speak())
        await asyncio.sleep(4)  # let the conductor finish before the whistle

    # Depart: bell, then ease up to speed
    await train.bell(True)
    await asyncio.sleep(2)
    await train.bell(False)
    await train.ramp_to(cruise)

    await asyncio.sleep(cfg.get("run_seconds", 75))

    # Arrive: bell while slowing down
    await train.bell(True)
    await train.ramp_to(0, step_delay=0.4)
    await asyncio.sleep(1.5)
    await train.bell(False)
    await train.toot(times=2, length=0.3)


async def emergency_stop(cfg: dict):
    """Reconnect and stop the train (used if the link drops mid-run)."""
    for _ in range(5):
        try:
            async with LionChief(cfg["address"]) as train:
                await train.set_speed(0)
                await train.bell(False)
                await train.horn(False)
                print("Emergency stop sent.")
                return
        except Exception as e:
            print(f"Emergency stop failed: {e!r}; retrying")
            await asyncio.sleep(3)


async def run(cfg: dict, dry_run: bool, test: bool, hour: int, state: dict, do_probe: bool = False):
    Train = DryRunTrain if dry_run else LionChief
    async with Train(cfg["address"]) as train:
        state["connected"] = True
        try:
            if do_probe:
                await probe(train)
            elif test:
                await train.lights(True)
                await train.toot(1)
                print("Connected and tooted. Looks good!")
            else:
                await routine(train, cfg, hour)
        finally:
            # Never leave the train running if something goes wrong mid-run.
            if train.speed:
                await train.set_speed(0)
                print("Safety stop sent.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=ROOT / "config.toml", type=Path)
    ap.add_argument("--force", action="store_true", help="ignore quiet hours")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--probe", action="store_true", help="try each command separately; never moves")
    args = ap.parse_args()

    cfg = load_config(args.config)
    now = dt.datetime.now()
    if not (args.force or args.test or args.probe):
        if now.hour not in show_hours(cfg):
            print(f"{now:%H:%M} isn't a show hour ({show_hours(cfg)}); skipping. Use --force to run anyway.")
            return

    # Bluetooth can be flaky; retry the *connection* a few times. If we fail
    # after connecting (mid-run), don't restart the show; just make sure it stops.
    for attempt in range(1, 4):
        state = {"connected": False}
        try:
            asyncio.run(run(cfg, args.dry_run, args.test, now.hour, state, args.probe))
            return
        except Exception as e:
            print(f"Attempt {attempt} failed: {e!r}")
            if state["connected"]:
                if not args.dry_run:
                    asyncio.run(emergency_stop(cfg))
                sys.exit(1)
            if attempt < 3:
                time.sleep(10)
    sys.exit(1)


if __name__ == "__main__":
    main()
