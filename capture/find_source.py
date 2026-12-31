#!/usr/bin/env python3
"""READ-ONLY. Keep capture.py in the same folder.
Pause while the bot is moving fast, then: find_source.py [ip]
The console searches its own memory for the bot's current values; the bytes around
each match are saved to pc3_source.bin.gz."""
import asyncio, gzip, struct, sys, time
from capture import PS4Debug, BASE, TABLE

VTABLE, ACTOR_LEN = 0x246D638 + BASE, 0x1800
VALUES = {"rpm": 0x194, "speed": 0x9D0, "vel_x": 0x16C}
OUT = "pc3_source.bin.gz"

async def find(ps4, pid, raw, start, length):
    """first match of raw in [start, start+length), or 0 (ps4debug-ng pattern search)"""
    await ps4._cmd(0xBDAA0501, struct.pack("<IQIBBI", pid, start, length, 1, 0, len(raw)))
    ps4.io[1].write(raw + b"\x01" * len(raw))
    await ps4.io[1].drain()
    await asyncio.wait_for(ps4.io[0].readexactly(4), 60)
    hit, = struct.unpack("<Q", await asyncio.wait_for(ps4.io[0].readexactly(8), 600))
    await ps4._recv(4)
    return hit

async def scan(ps4, pid, raw, maps, cap=60):
    hits = []
    for s, e, p in maps:
        if p & 3 != 3:          # data lives in readable + writable memory
            continue
        pos = s
        while e - pos >= len(raw) and len(hits) < cap:
            hit = await find(ps4, pid, raw, pos, min(e - pos, 0x40000000))
            if hit:
                hits.append(hit)
                pos = hit + 4
            else:
                pos += 0x40000000 - len(raw) + 1
    return hits

async def main(ip):
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    maps = await ps4.get_process_maps(pid)
    ptr = lambda d: struct.unpack("<Q", d)[0]
    slot, obj = 1, ptr(await ps4.read_memory(pid, TABLE + 8, 8))     # the bot
    holder = ptr(await ps4.read_memory(pid, obj + 0x55A8, 8)) if obj else 0
    actor = ptr(await ps4.read_memory(pid, holder + 8, 8)) if holder else 0
    if not actor or ptr(await ps4.read_memory(pid, actor, 8)) != VTABLE:
        sys.exit("Bot car not found.")
    a = await ps4.read_memory(pid, actor, ACTOR_LEN)
    await asyncio.sleep(2)
    if await ps4.read_memory(pid, actor, ACTOR_LEN) != a:
        sys.exit("Values are still changing: pause the game first.")
    if struct.unpack_from("<f", a, 0x9D0)[0] < 10:
        sys.exit("Bot is too slow: resume, then pause while it is moving fast.")

    out = gzip.open(OUT, "wb")
    def save(name, addr, data):
        out.write(struct.pack("<8sQI", name.encode(), addr, len(data)) + data)
    save("actor", actor, a)
    # self-check: the search must find the value we just read, where we read it
    probe = actor + 0x194
    if await find(ps4, pid, a[0x194:0x198], probe - 0x1000, 0x2000) == 0:
        sys.exit("Console search does not work (cannot find a known value). Stopping.")
    print("self-check passed")
    try:
        for name, off in VALUES.items():
            raw = a[off:off + 4]
            print(f"searching for {name} = {struct.unpack('<f', raw)[0]:.3f} (can take minutes)...")
            t = time.time()
            hits = await scan(ps4, pid, raw, maps)
            keep = [h for h in hits if not actor <= h < actor + ACTOR_LEN]
            print(f"  {len(hits)} matches in {time.time() - t:.0f} s, saving {len(keep)}")
            save("h_" + name, len(hits), struct.pack(f"<{len(keep)}Q", *keep))
            for h in keep:
                for s, e, p in maps:
                    if p & 1 and s <= h < e:
                        lo, hi = max(s, h - 0x200), min(e, h + 0x400)
                        save(name, lo, await ps4.read_memory(pid, lo, hi - lo))
                        break
            out.flush()
    finally:
        out.close()
    print("Saved", OUT)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "192.168.100.62"))
