#!/usr/bin/env python3
"""PC3 CUSA16105: READ-ONLY capture of every car's state for offline analysis.
  capture.py check [ip]    list the cars found, then exit
  capture.py run   [ip]    record until Ctrl+C (max 150 s) into pc3_capture.bin.gz
This script never writes to the console."""
import asyncio, gzip, struct, sys, time

BASE = 0x400000
SIG_AT, SIG = 0xF88950, "554889e5415741564155415453"   # start of the per-car update
TABLE = 0x2A86868 + BASE          # 64 car slots
PLAYER = 0x2BAC300 + BASE         # your car's physics object (reference signal)
ACTOR_LEN = 0x1800
OUT = "pc3_capture.bin.gz"

class PS4Debug:
    """Minimal read-only ps4debug client, so no third-party library is needed."""
    def __init__(self, ip, port):
        self.addr, self.io = (ip, port), None

    async def _cmd(self, code, payload=b""):
        if not self.io:
            self.io = await asyncio.wait_for(asyncio.open_connection(*self.addr), 10)
        r, w = self.io
        w.write(struct.pack("<III", 0xFFAABBCC, code, len(payload)) + payload)
        await w.drain()
        status = await self._recv(4)
        if 0x80000000 not in (int.from_bytes(status, "little"), int.from_bytes(status, "big")):
            sys.exit(f"Console refused command {code:#x} (status {status.hex()}).")

    async def _recv(self, n):
        return await asyncio.wait_for(self.io[0].readexactly(n), 20)

    async def _list(self, code, fmt, payload=b""):
        await self._cmd(code, payload)
        count, = struct.unpack("<I", await self._recv(4))
        size = struct.calcsize(fmt)
        return list(struct.iter_unpack(fmt, await self._recv(count * size)))

    async def get_processes(self):
        return [(n.split(b"\0")[0].decode(errors="replace"), pid)
                for n, pid in await self._list(0xBDAA0001, "<32sI")]

    async def get_process_maps(self, pid):
        rows = await self._list(0xBDAA0004, "<32sQQQH", struct.pack("<I", pid))
        return [(s, e, p) for _, s, e, _, p in rows if e > s]   # skip empty entries

    async def read_memory(self, pid, address, length):
        await self._cmd(0xBDAA0002, struct.pack("<IQI", pid, address, length))
        return await self._recv(length)

async def main(mode, ip):
    ps4 = PS4Debug(ip, 744)
    pid = next((i for n, i in await ps4.get_processes() if "eboot.bin" in n), None)
    if pid is None:
        sys.exit("Game is not running.")
    maps = await ps4.get_process_maps(pid)
    ok = lambda a, n: any(s <= a and a + n <= e and p & 1 for s, e, p in maps)

    async def rd(a, n):
        if not ok(a, n):          # never ask the console for unmapped memory
            return None
        d = await ps4.read_memory(pid, a, n)
        return bytes(d) if d is not None and len(d) == n else None

    async def ptr(a):
        d = await rd(a, 8)
        return struct.unpack("<Q", d)[0] if d else 0

    if (await rd(SIG_AT + BASE, 13) or b"").hex() != SIG:
        sys.exit("Game code not found where expected (wrong game, version or base).")

    async def find_cars():
        t = await rd(TABLE, 512)
        cars = []
        for slot, obj in enumerate(struct.unpack("<64Q", t) if t else []):
            if not obj:
                continue
            holder = await ptr(obj + 0x55A8)
            actor = await ptr(holder + 8) if holder else 0
            if actor and ok(actor, ACTOR_LEN):
                cars.append((slot, obj, actor))
        return cars

    cars = await find_cars()
    for slot, obj, actor in cars:
        flag = await rd(actor + 0x144, 1)
        print(f"slot {slot:2}  state at {actor:#x}  active={flag[0] if flag else '?'}")
    print(f"{len(cars)} cars found")
    if mode == "check" or not cars:
        return

    out = gzip.open(OUT, "wb", compresslevel=5)
    t0 = time.time()
    def save(kind, slot, addr, data):
        if data:
            out.write(struct.pack("<BdBQI", kind, time.time() - t0, slot, addr, len(data)) + data)

    try:
        # once: the objects each car points to (used to identify the bots' driver code)
        for slot, obj, actor in cars[:3]:
            a = await rd(actor, ACTOR_LEN)
            save(1, slot, actor, a)
            seen = set()
            for base, blob in ((actor, a), (obj, await rd(obj, 0x600))):
                if not blob:
                    continue
                save(2, slot, base, blob)
                for (p,) in struct.iter_unpack("<Q", blob):
                    if len(seen) >= 40 or time.time() - t0 > 12:
                        break
                    if p % 8 == 0 and p not in seen and p >= 0x1000000 and ok(p, 0x200):
                        seen.add(p)
                        save(3, slot, p, await rd(p, 0x200))
        print("RECORDING - resume the race now. Ctrl+C when done.")
        n = 0
        while time.time() - t0 < 150:
            if n and n % 15 == 0:
                cars = await find_cars() or cars
            for slot, _, actor in cars:
                save(4, slot, actor, await rd(actor, ACTOR_LEN))
            save(5, 255, PLAYER + 0x5400, await rd(PLAYER + 0x5400, 0x300))
            n += 1
            out.flush()
            print(f"\r{n} snapshots, {time.time() - t0:.0f} s ", end="", flush=True)
    finally:
        out.close()
        print(f"\nSaved {OUT}")

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("check", "run"):
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "192.168.100.62"))
    except KeyboardInterrupt:
        pass
