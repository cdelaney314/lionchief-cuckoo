"""Find your train's Bluetooth address.

Usage:
    python scan.py           # list nearby BLE devices
    python scan.py --probe   # also connect to each named device and check
                             # whether it has the LionChief command characteristic

Tip: make sure the LionChief app on your phone is NOT connected to the train,
since the engine only accepts one connection at a time.
"""

import argparse
import asyncio

from bleak import BleakClient, BleakScanner

from lionchief import COMMAND_CHAR


async def is_lionchief(address: str) -> bool:
    try:
        async with BleakClient(address, timeout=10) as client:
            return any(
                ch.uuid.lower() == COMMAND_CHAR
                for svc in client.services
                for ch in svc.characteristics
            )
    except Exception:
        return False


async def main(probe: bool):
    print("Scanning for 10 seconds... (power on the track first)")
    found = await BleakScanner.discover(timeout=10, return_adv=True)
    rows = sorted(found.values(), key=lambda da: -da[1].rssi)
    for device, adv in rows:
        name = device.name or adv.local_name or ""
        tag = ""
        if probe and name:
            tag = "  <-- LIONCHIEF TRAIN" if await is_lionchief(device.address) else ""
        print(f"{device.address}  rssi={adv.rssi:4d}  {name}{tag}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    asyncio.run(main(ap.parse_args().probe))
