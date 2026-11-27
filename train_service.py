"""Always-on train service.

Holds the Bluetooth connection to the engine all the time, so the engine's
"seeking" sound doesn't play between runs, and runs the cuckoo routine at the
top of each hour during running hours. If the connection drops, it reconnects
automatically and immediately sends a stop.

Usage:
    python train_service.py             # run forever (systemd runs this)
    python train_service.py --dry-run   # no Bluetooth; prints what it would do

Trigger an extra run any time (e.g. for guests), on the Pi:
    sudo systemctl kill -s USR1 --kill-whom=main train
"""

import argparse
import asyncio
import datetime as dt
import signal
from pathlib import Path

from cuckoo import HERE, DryRunTrain, load_config, routine
from lionchief import LionChief

KEEPALIVE_SECONDS = 60   # how often to check the link / nudge the engine
RECONNECT_SECONDS = 20   # wait between reconnect attempts


def log(msg: str):
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}", flush=True)


def running_hours(cfg: dict, hour: int) -> bool:
    return cfg.get("first_hour", 9) <= hour <= cfg.get("last_hour", 21)


def next_top_of_hour(now: dt.datetime) -> dt.datetime:
    return (now + dt.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)


def still_connected(train) -> bool:
    return getattr(train, "is_connected", True) is not False


async def make_safe(train):
    """Stopped, quiet engine. Sent on every (re)connect and after every run."""
    await train.set_speed(0)
    await train.horn(False)
    await train.bell(False)


async def run_once(train, cfg: dict, why: str):
    hour = dt.datetime.now().hour
    log(f"starting run ({why})")
    try:
        await routine(train, cfg, hour)
        log("run finished")
    finally:
        if train.speed and still_connected(train):
            await make_safe(train)


async def stay_connected(train, cfg: dict, run_now: asyncio.Event):
    next_run = next_top_of_hour(dt.datetime.now())
    while True:
        if not still_connected(train):
            raise ConnectionError("engine disconnected")

        wait = max(0.0, min(KEEPALIVE_SECONDS, (next_run - dt.datetime.now()).total_seconds()))
        try:
            await asyncio.wait_for(run_now.wait(), timeout=wait)
        except asyncio.TimeoutError:
            pass

        if run_now.is_set():
            run_now.clear()
            await run_once(train, cfg, "manual")
        elif dt.datetime.now() >= next_run:
            if running_hours(cfg, next_run.hour):
                await run_once(train, cfg, f"{next_run:%-I %p}")
            next_run = next_top_of_hour(dt.datetime.now())
        else:
            # Keepalive: a harmless write that also keeps the headlight on during
            # running hours and off overnight. Raises if the link has gone.
            await train.lights(running_hours(cfg, dt.datetime.now().hour))


async def serve(cfg: dict, dry_run: bool):
    run_now = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGUSR1, run_now.set)
    Train = DryRunTrain if dry_run else LionChief

    while True:
        try:
            async with Train(cfg["address"]) as train:
                log("connected to engine")
                await make_safe(train)
                try:
                    await stay_connected(train, cfg, run_now)
                finally:
                    # Covers Ctrl+C / service stop mid-run.
                    if train.speed and still_connected(train):
                        await make_safe(train)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log(f"connection problem: {e!r}")
        log(f"reconnecting in {RECONNECT_SECONDS}s")
        await asyncio.sleep(RECONNECT_SECONDS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=HERE / "config.toml", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    log(f"train service starting; runs on the hour {cfg.get('first_hour', 9)}:00-{cfg.get('last_hour', 21)}:00")
    try:
        asyncio.run(serve(cfg, args.dry_run))
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
