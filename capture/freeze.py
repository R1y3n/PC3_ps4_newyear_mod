#!/usr/bin/env python3
"""TEST. Keep capture.py in the same folder.   freeze.py [ps4_ip] [rpm_below_limit=100]
Skips the per-car state update at 0xE90960 for BOT cars only (yours keeps running), then
holds every known copy of the bot's revs on the limiter. Ctrl+C restores. If the script dies,
restart the game."""
import asyncio, struct, sys
from capture import PS4Debug, BASE, TABLE

FUNC = 0xE90960 + BASE
PROLOGUE = bytes.fromhex("554889e541574156415541545348")   # start of the function
VTABLE = 0x246D638 + BASE

CAVE = 0x23C7A00 + BASE      # unused tail of the executable segment

LAMP_SWITCH = 0xEEF050 + BASE        # the game's own headlight switch (car, on)
SWITCH_START = bytes.fromhex("554889e5415653" "8a8792110000")
WANT, MAGIC = 0x23C7FF0 + BASE, b"LGHT"   # lights.py writes WANT: 0 off, 1 on, 2 leave alone

def cave_code(bot_objs):
    """bot car: apply the wanted headlight state and return; others: run the original"""
    n = len(bot_objs)
    tail = b"\x55\x48\x89\xe5\x41\x57"                    # push rbp; mov rbp,rsp; push r15
    lamps_at = n * 19 + len(tail) + 5
    code = b""
    for i, obj in enumerate(bot_objs):                      # mov rax,obj; cmp rdi,rax; je lamps
        code += b"\x48\xb8" + struct.pack("<Q", obj) + b"\x48\x39\xc7"
        code += b"\x0f\x84" + struct.pack("<i", lamps_at - (i * 19 + 19))
    code += tail
    code += b"\xe9" + struct.pack("<i", FUNC + 6 - (CAVE + len(code) + 5))
    code += b"\x8b\x35" + struct.pack("<i", WANT - (CAVE + len(code) + 6))   # mov esi,[WANT]
    code += b"\x83\xfe\x01\x77\x0d"                          # cmp esi,1; ja done
    code += b"\x48\x83\xec\x08"                               # sub rsp,8
    code += b"\xe8" + struct.pack("<i", LAMP_SWITCH - (CAVE + len(code) + 5))
    code += b"\x48\x83\xc4\x08"                               # add rsp,8
    return code + b"\xc3"

BELOW_LIMIT = 100             # steady revs this far under the limiter (0 = exactly on it)
PLAYER_CRANK = 0x2BAC300 + 0x5468 + BASE     # your car's crankshaft speed, rad/s

async def which_is_you(ps4, pid, cars):
    """your car is the one whose revs follow your own physics while you blip the throttle"""
    if len(cars) < 2:
        sys.exit("Fewer than 2 cars found. Nothing written.")
    print("Race NOT paused: press and release R2 again and again for 8 seconds...", flush=True)
    mine, errors = [], [[] for _ in cars]
    loop = asyncio.get_running_loop()
    end = loop.time() + 8
    while loop.time() < end:
        w, = struct.unpack("<d", await ps4.read_memory(pid, PLAYER_CRANK, 8))
        mine.append(w * 30 / 3.14159265)
        for err, (_, _, actor, _) in zip(errors, cars):
            rpm, = struct.unpack("<f", await ps4.read_memory(pid, actor + 0x194, 4))
            err.append(abs(rpm - mine[-1]))
        await asyncio.sleep(0.05)
    if max(mine) - min(mine) < 1500:
        sys.exit("Your revs barely changed. Run again and blip R2 harder. Nothing written.")
    score = sorted((sorted(e)[len(e) // 2], i) for i, e in enumerate(errors))
    if score[0][0] * 2 > score[1][0]:
        sys.exit("Could not tell which car is yours. Run again. Nothing written.")
    return score[0][1]

async def write(ps4, pid, addr, data):
    await ps4._cmd(0xBDAA0003, struct.pack("<IQI", pid, addr, len(data)))
    ps4.io[1].write(data)
    await ps4.io[1].drain()
    await ps4._recv(4)

async def main(ip):
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    if await ps4.read_memory(pid, FUNC, len(PROLOGUE)) != PROLOGUE:
        sys.exit("Unexpected code (restart the game). Nothing written.")
    ptr = lambda d: struct.unpack("<Q", d)[0]
    bots = []
    for slot, obj in enumerate(struct.unpack("<64Q", await ps4.read_memory(pid, TABLE, 512))):
        if obj:
            holder = ptr(await ps4.read_memory(pid, obj + 0x55A8, 8))
            actor = ptr(await ps4.read_memory(pid, holder + 8, 8)) if holder else 0
            if actor and ptr(await ps4.read_memory(pid, actor, 8)) == VTABLE:
                limit, = struct.unpack("<f", await ps4.read_memory(pid, actor + 0xA3C, 4))
                bots.append((slot, obj, actor, limit if 2000 < limit < 25000 else 6500.0))
    you = await which_is_you(ps4, pid, bots)
    print(f"you: slot {bots[you][0]}")
    del bots[you]
    for slot, *_ in bots:
        print(f"bot: slot {slot}")
    bots = [car[1:] for car in bots]
    await asyncio.to_thread(input, "Now pause the game, then press Enter here. ")
    if await ps4.read_memory(pid, LAMP_SWITCH, len(SWITCH_START)) != SWITCH_START:
        sys.exit("Headlight code not as expected. Nothing written.")
    await write(ps4, pid, WANT, struct.pack("<I", 2) + MAGIC)
    code = cave_code([obj for obj, _, _ in bots])
    maps = await ps4.get_process_maps(pid)
    if not any(a <= CAVE and CAVE + len(code) <= e and p & 4 for a, e, p in maps):
        sys.exit("Spare code area is not executable. Nothing written.")
    await write(ps4, pid, CAVE, code)
    if await ps4.read_memory(pid, CAVE, len(code)) != code:
        sys.exit("Write check failed. Game code untouched.")
    jump = b"\xe9" + struct.pack("<i", CAVE - (FUNC + 5)) + b"\x90"
    try:
        await write(ps4, pid, FUNC, jump)
        print(f"ON for {len(bots)} bot(s). Resume the race. Ctrl+C to restore.", flush=True)
        seen, last = [], 0.0
        while True:
            for _, actor, limit in bots:
                rpm = limit - BELOW_LIMIT                     # steady, no bounce
                # what is there before we write again: tells whether the game changes it
                got, = struct.unpack("<f", await ps4.read_memory(pid, actor + 0x194, 4))
                if seen or last:
                    seen.append(got - rpm)
                last = last or asyncio.get_running_loop().time()
                rev = struct.pack("<f", rpm)
                rad = struct.pack("<f", rpm * 3.14159265 / 30)
                await write(ps4, pid, actor + 0x16C, struct.pack("<fff", 0, 0, 0))   # velocity
                await write(ps4, pid, actor + 0x9D0, struct.pack("<f", 0))           # speed
                await write(ps4, pid, actor + 0x190, b"\x00" + bytes(3) + rev)       # neutral, revs
                await write(ps4, pid, actor + 0x17E4, rev)
                await write(ps4, pid, actor + 0x1194, rad)                           # revs in rad/s
                await write(ps4, pid, actor + 0x11B8, rad)
                for off in (0x1A8, 0x11C0, 0x17F8):                                  # throttle copies
                    await write(ps4, pid, actor + off, struct.pack("<f", 1.0))
            if seen and asyncio.get_running_loop().time() - last > 2:
                print(f"revs drifted from target by {min(seen):+.0f} to {max(seen):+.0f} rpm", flush=True)
                seen, last = [], asyncio.get_running_loop().time()
            await asyncio.sleep(0.08)
    finally:
        ps4.io = None                          # fresh connection: Ctrl+C may cut a command in half
        await write(ps4, pid, FUNC, PROLOGUE[:6])
        print("Restored.")

if __name__ == "__main__":
    if len(sys.argv) > 2:
        BELOW_LIMIT = float(sys.argv[2])
    try:
        asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "192.168.100.62"))
    except KeyboardInterrupt:
        pass
