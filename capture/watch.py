#!/usr/bin/env python3
"""Hardware watchpoint on the bot's values. ATTACHES A DEBUGGER: the game may freeze or crash.
Keep capture.py and find_source.py in the same folder. Pause while the bot is fast, then:
    watch.py [ps4_ip] [pc_listen_port=7755]
Records which instructions write the values into pc3_watch.bin.gz, then detaches."""
import asyncio, gzip, json, struct, sys, time
from capture import PS4Debug, BASE, TABLE
from find_source import VTABLE, scan

OUT = "pc3_watch.bin.gz"
REGS = "r15 r14 r13 r12 r11 r10 r9 r8 rdi rsi rbp rbx rdx rcx rax".split()

async def status_only(ps4, code, payload=b""):
    await ps4._cmd(code, payload)

def stopgo(ps4, stop):        # 1 = pause the game, 0 = run
    return status_only(ps4, 0xBDBB0010, struct.pack("<I", stop))

def watchpoint(ps4, i, on, addr):   # length code 3 = 4 bytes, type 1 = write
    return status_only(ps4, 0xBDBB0004, struct.pack("<IIIIQ", i, on, 3, 1, addr))

async def targets(ps4, pid, maps):
    ptr = lambda d: struct.unpack("<Q", d)[0]
    obj = ptr(await ps4.read_memory(pid, TABLE + 8, 8))
    holder = ptr(await ps4.read_memory(pid, obj + 0x55A8, 8)) if obj else 0
    actor = ptr(await ps4.read_memory(pid, holder + 8, 8)) if holder else 0
    if not actor or ptr(await ps4.read_memory(pid, actor, 8)) != VTABLE:
        sys.exit("Bot car not found.")
    a = await ps4.read_memory(pid, actor, 0x1800)
    await asyncio.sleep(2)
    if await ps4.read_memory(pid, actor, 0x1800) != a:
        sys.exit("Values are still changing: pause the game first.")
    if struct.unpack_from("<f", a, 0x9D0)[0] < 10:
        sys.exit("Bot is too slow: resume, then pause while it is moving fast.")
    rpm, thr = a[0x194:0x198], a[0x1A8:0x1AC]
    print("locating the records (can take minutes)...", flush=True)
    copies, history = [], []
    for h in await scan(ps4, pid, rpm, maps):
        if actor <= h < actor + 0x1800 or h % 4:
            continue
        near = await ps4.read_memory(pid, h, 0x18)
        if near[0x14:0x18] == thr:      # compact state record seen earlier
            copies.append(h)
        elif near[8:12] == thr:         # history entries seen earlier
            history.append(h)
    picks = [("car_state", actor + 0x194)] + [("record", h) for h in copies[:1]]
    picks += [("history", h) for h in history[1:3]]
    return picks[:4]

async def main(ip, port):
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    maps = await ps4.get_process_maps(pid)
    picks = await targets(ps4, pid, maps)
    for i, (name, addr) in enumerate(picks):
        print(f"watch {i}: {name} {addr:#x}")

    events = asyncio.Queue()
    async def incoming(reader, writer):
        try:
            while True:
                events.put_nowait(await reader.readexactly(0x4A0))
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
    listener = await asyncio.start_server(incoming, "0.0.0.0", port)
    await ps4.get_processes()
    my_ip = ps4.io[1].get_extra_info("sockname")[0]
    raw_ip = bytes(int(x) for x in my_ip.split("."))

    out = gzip.open(OUT, "wb")
    def save(kind, info, data=b""):
        head = json.dumps(info).encode()
        out.write(struct.pack("<BII", kind, len(head), len(data)) + head + data)
    save(0, {"picks": picks, "maps": maps})

    async def peek(addr, n):
        for s, e, p in maps:
            if p & 1 and s <= addr < e:
                return bytes(await ps4.read_memory(pid, addr, min(n, e - addr)))
        return b""

    seen, attached = {}, False
    try:
        await ps4._cmd(0xBDBB0001, struct.pack("<I", pid) + raw_ip + struct.pack("<I", port))
        attached = True
        await stopgo(ps4, 1)
        await asyncio.sleep(0.5)
        for i, (_, addr) in enumerate(picks):
            await watchpoint(ps4, i, 1, addr)
        await stopgo(ps4, 0)
        print("ATTACHED - now resume the race and let the bot drive.", flush=True)
        start, first, total = time.time(), None, 0
        while total < 600 and time.time() - start < 90 and (first is None or time.time() - first < 10):
            try:
                ev = await asyncio.wait_for(events.get(), 1)
            except asyncio.TimeoutError:
                continue
            first, total = first or time.time(), total + 1
            regs = dict(zip(REGS, struct.unpack_from("<15Q", ev, 48)))
            rip, rsp = struct.unpack_from("<Q", ev, 184)[0], struct.unpack_from("<Q", ev, 208)[0]
            fired = struct.unpack_from("<Q", ev, 0x4A0 - 128 + 48)[0] & 0xF
            key = (fired, rip)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] == 1:
                print(f"  new writer: watch {fired:#x} at {rip:#x}", flush=True)
                info = {"fired": fired, "rip": rip, "rsp": rsp, "regs": regs}
                save(1, info, await peek(rsp, 0x600))
                for r in ("rsi", "rdi", "rbx", "r14", "r15"):
                    save(2, {"rip": rip, "reg": r, "addr": regs[r]}, await peek(regs[r], 0x200))
                save(3, {"rip": rip}, await peek(rip - 0x80, 0x100))
            await stopgo(ps4, 0)
    finally:
        if attached:
            # each step on its own: one refusal must not skip the detach
            for step in (lambda: stopgo(ps4, 1), *[lambda i=i: watchpoint(ps4, i, 0, 0) for i in range(4)],
                         lambda: stopgo(ps4, 0), lambda: status_only(ps4, 0xBDBB0002)):
                try:
                    await step()
                    await asyncio.sleep(0.1)
                except BaseException as err:
                    print("cleanup:", err)
            print("detached")
        save(4, {"counts": [[k[0], k[1], v] for k, v in seen.items()]})
        out.close()
        if ps4.io:
            ps4.io[1].close()      # disconnecting also makes the console detach
        listener.close()
        print(f"{len(seen)} distinct writers. Saved {OUT}")

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "192.168.100.62",
                     int(sys.argv[2]) if len(sys.argv) > 2 else 7755))
