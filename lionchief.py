"""Minimal LionChief Bluetooth (BLE) driver.

Command format (reverse-engineered by github.com/Property404/lionchief-controller):
    0x00, <command bytes...>, <checksum>
where checksum = (256 - sum(command bytes)) mod 256.

All commands are written to a single GATT characteristic.
"""

import asyncio

from bleak import BleakClient

COMMAND_CHAR = "08590f7e-db05-467e-8757-72f6faeb13d4"

MAX_SPEED = 0x1F  # 31


def build_packet(cmd: list[int]) -> bytes:
    checksum = (-sum(cmd)) & 0xFF
    return bytes([0x00, *cmd, checksum])


class LionChief:
    """Async context manager: `async with LionChief(addr) as train: ...`"""

    def __init__(self, address: str, timeout: float = 20.0):
        self.address = address
        self._client = BleakClient(address, timeout=timeout)
        self.speed = 0

    async def __aenter__(self):
        await self._client.connect()
        return self

    async def __aexit__(self, *exc):
        await self._client.disconnect()

    @property
    def is_connected(self) -> bool:
        return self._client.is_connected

    async def _send(self, cmd: list[int]):
        packet = build_packet(cmd)
        try:
            await self._client.write_gatt_char(COMMAND_CHAR, packet, response=True)
        except Exception as e:
            # Say exactly which command the engine refused, e.g. "00 4b 05 b0".
            raise RuntimeError(f"engine rejected command {packet.hex(' ')}: {e!r}") from e

    # --- basic controls ---
    async def set_speed(self, speed: int):
        speed = max(0, min(MAX_SPEED, int(speed)))
        await self._send([0x45, speed])
        self.speed = speed

    async def set_forward(self, forward: bool = True):
        await self._send([0x46, 0x01 if forward else 0x02])

    async def horn(self, on: bool):
        await self._send([0x48, 0x01 if on else 0x00])

    async def bell(self, on: bool):
        await self._send([0x47, 0x01 if on else 0x00])

    async def lights(self, on: bool):
        await self._send([0x51, 0x01 if on else 0x00])

    async def speak(self, phrase: int = 0):
        """Conductor announcement. 0 = random phrase."""
        await self._send([0x4D, phrase & 0xFF, 0x00])

    async def master_volume(self, level: int):
        """0-7"""
        await self._send([0x4B, max(0, min(7, level))])

    # --- helpers ---
    async def ramp_to(self, target: int, step_delay: float = 0.25):
        """Change speed one notch at a time so the train doesn't lurch or derail."""
        target = max(0, min(MAX_SPEED, int(target)))
        while self.speed != target:
            await self.set_speed(self.speed + (1 if target > self.speed else -1))
            await asyncio.sleep(step_delay)

    async def toot(self, times: int = 1, length: float = 0.5, gap: float = 0.4):
        for _ in range(times):
            await self.horn(True)
            await asyncio.sleep(length)
            await self.horn(False)
            await asyncio.sleep(gap)
