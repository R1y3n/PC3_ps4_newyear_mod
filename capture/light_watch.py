#!/usr/bin/env python3
"""Records which instructions READ the headlight values, on your car and on a bot.
ATTACHES A DEBUGGER (may freeze or crash the game). freeze.py must be OFF.
Needs capture.py and watch.py alongside.   light_watch.py [ps4_ip] [pc_port=7755]"""
import asyncio, gzip, json, struct, sys, time
from capture import PS4Debug, TABLE
from watch import stopgo, status_only, VTABLE

OUT = "pc3_lightwatch.bin.gz"
SECONDS = 12                      # per phase
PHASES = [("you", "beam", 0x1158, 3), ("bot", "beam", 0x1158, 3),      # offset, length code
          ("you", "flag", 0x1152, 0), ("bot", "flag", 0x1152, 0)]

async def main(ip, port):
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    maps = await ps4.get_process_maps(pid)

    async def rd(a, n):
        for s, e, p in maps:
            if p & 1 and s <= a < e:
                return bytes(await ps4.read_memory(pid, a, min(n, e - a)))
        return b""
    ptr = lambda d: struct.unpack("<Q", d)[0] if len(d) == 8 else 0

    cars = []
    for obj in struct.unpack("<64Q", await rd(TABLE, 512)):
        holder = ptr(await rd(obj + 0x55A8, 8)) if obj else 0
        actor = ptr(await rd(holder + 8, 8)) if holder else 0
        if actor and ptr(await rd(actor, 8)) == VTABLE:
            cars.append(actor)
    if len(cars) < 2:
        sys.exit("Fewer than 2 cars found.")
    before = [(await rd(a + 0x1152, 1))[0] & 0x10 for a in cars]
    print("\a\n>>> Race running: PRESS the light button once <<<", flush=True)
    await asyncio.sleep(4)
    changed = [a for a, b in zip(cars, before) if (await rd(a + 0x1152, 1))[0] & 0x10 != b]
    if len(changed) != 1:
        sys.exit("Could not tell which car is yours. Run again.")
    who = {"you": changed[0], "bot": next(a for a in cars if a != changed[0])}

    events = asyncio.Queue()
    async def incoming(reader, writer):
        try:
            while True:
                events.put_nowait(await reader.readexactly(0x4A0))
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
    listener = await asyncio.start_server(incoming, "0.0.0.0", port)
    my_ip = ps4.io[1].get_extra_info("sockname")[0]
    out = gzip.open(OUT, "wb")
    def save(info):
        out.write((json.dumps(info) + "\n").encode())
    save({"maps": maps, "cars": who})

    async def watchpoint(on, addr=0, length=0):   # type 3 = stop on read or write
        await stopgo(ps4, 1)
        await asyncio.sleep(0.2)
        await status_only(ps4, 0xBDBB0004, struct.pack("<IIIIQ", 0, on, length, 3, addr))
        while not events.empty():                 # drop hits from the previous phase
            events.get_nowait()
        await stopgo(ps4, 0)

    attached = False
    try:
        await ps4._cmd(0xBDBB0001, struct.pack("<I", pid)
                       + bytes(int(x) for x in my_ip.split(".")) + struct.pack("<I", port))
        attached = True
        for car, what, off, length in PHASES:
            print(f"\a\nwatching {car}/{what} for {SECONDS} s" +
                  ("  (press the light button a few times)" if car == "you" else ""), flush=True)
            await watchpoint(1, who[car] + off, length)
            seen, start = {}, time.time()
            while time.time() - start < SECONDS:
                try:
                    ev = await asyncio.wait_for(events.get(), 0.5)
                except asyncio.TimeoutError:
                    continue
                rip = struct.unpack_from("<Q", ev, 184)[0]
                if rip not in seen:
                    rsp = struct.unpack_from("<Q", ev, 208)[0]
                    stack = [q for (q,) in struct.iter_unpack("<Q", await rd(rsp, 0x300))
                             if 0x400000 < q < 0x2400000][:10]
                    seen[rip] = [0, stack, list(struct.unpack_from("<15Q", ev, 48))]
                seen[rip][0] += 1
                await stopgo(ps4, 0)
            print(f"  {len(seen)} different readers/writers")
            save({"car": car, "what": what, "hits": {hex(k): v for k, v in seen.items()}})
            out.flush()
            await watchpoint(0)
    finally:
        if attached:
            for step in (lambda: stopgo(ps4, 1),
                         lambda: status_only(ps4, 0xBDBB0004, struct.pack("<IIIIQ", 0, 0, 0, 0, 0)),
                         lambda: stopgo(ps4, 0), lambda: status_only(ps4, 0xBDBB0002)):
                try:
                    await step()
                    await asyncio.sleep(0.1)
                except BaseException as err:
                    print("cleanup:", err)
            print("detached")
        out.close()
        if ps4.io:
            ps4.io[1].close()
        listener.close()
        print("Saved", OUT)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "192.168.100.62",
                     int(sys.argv[2]) if len(sys.argv) > 2 else 7755))
