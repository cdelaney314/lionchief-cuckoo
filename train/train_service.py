"""Always-on train service.

Holds the Bluetooth connection to the engine all the time, so the engine's
"seeking" sound doesn't play between runs, and runs the cuckoo routine at the
top of each show hour (run_hours in config.toml). If the connection drops, it
reconnects automatically and immediately sends a stop. If the engine wasn't
connected at show time, the show still runs if it reconnects within 15 minutes.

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

from cuckoo import HERE, DryRunTrain, headlight_on, load_config, routine, show_hours
from lionchief import LionChief

KEEPALIVE_SECONDS = 60   # how often to check the link / nudge the engine
RECONNECT_SECONDS = 20   # wait between reconnect attempts
CATCH_UP = dt.timedelta(minutes=15)   # a late show still runs within this window
LAST_SHOW_FILE = HERE.parent / ".last_show"  # repo root; survives restarts, so a show never repeats


def log(msg: str):
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}", flush=True)


def next_top_of_hour(now: dt.datetime) -> dt.datetime:
    return (now + dt.timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)


class ShowLog:
    """Remembers the most recent show time that has been run (or given up on)."""

    def __init__(self, path: Path = LAST_SHOW_FILE):
        self.path = path
        try:
            self.last = dt.datetime.fromisoformat(path.read_text().strip())
        except (OSError, ValueError):
            # First start: count from midnight, so a show from the last 15
            # minutes still runs (earlier ones today are logged as missed).
            self.last = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    def mark(self, show: dt.datetime):
        self.last = show
        try:
            self.path.write_text(show.isoformat())
        except OSError as e:
            log(f"couldn't save last show time: {e!r}")

    def due(self, cfg: dict, now: dt.datetime):
        """The show to run now, if any: today's show times that have passed,
        haven't run yet, and are less than CATCH_UP old. Shows that are too old
        are logged as missed and skipped."""
        for h in show_hours(cfg):
            show = now.replace(hour=h, minute=0, second=0, microsecond=0)
            if show <= self.last or show > now:
                continue
            if now - show < CATCH_UP:
                return show
            log(f"missed the {show:%-I %p} show (engine wasn't connected in time)")
            self.mark(show)
        return None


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


async def stay_connected(train, cfg: dict, run_now: asyncio.Event, shows: ShowLog):
    while True:
        if not still_connected(train):
            raise ConnectionError("engine disconnected")

        # A show that's due (on time, or up to 15 minutes late after a reconnect)
        now = dt.datetime.now()
        show = shows.due(cfg, now)
        if show is not None:
            shows.mark(show)                      # mark first: a show never runs twice
            late = int((now - show).total_seconds() // 60)
            await run_once(train, cfg, f"{show:%-I %p}" + (f", {late} min late" if late else ""))
            continue

        wait = max(0.0, min(KEEPALIVE_SECONDS, (next_top_of_hour(now) - now).total_seconds()))
        try:
            await asyncio.wait_for(run_now.wait(), timeout=wait)
        except asyncio.TimeoutError:
            pass

        if run_now.is_set():
            run_now.clear()
            await run_once(train, cfg, "manual")
        else:
            # Keepalive: a harmless write that also keeps the headlight on from
            # the first show to the last, off overnight. Raises if the link has gone.
            await train.lights(headlight_on(cfg, dt.datetime.now().hour))


async def serve(cfg: dict, dry_run: bool):
    run_now = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGUSR1, run_now.set)
    Train = DryRunTrain if dry_run else LionChief
    shows = ShowLog()

    while True:
        try:
            async with Train(cfg["address"]) as train:
                log("connected to engine")
                await make_safe(train)
                try:
                    await stay_connected(train, cfg, run_now, shows)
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
    ap.add_argument("--config", default=HERE.parent / "config.toml", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    log("train service starting; shows at " + ", ".join(f"{h}:00" for h in show_hours(cfg)))
    try:
        asyncio.run(serve(cfg, args.dry_run))
    except KeyboardInterrupt:
        log("stopped")


if __name__ == "__main__":
    main()
