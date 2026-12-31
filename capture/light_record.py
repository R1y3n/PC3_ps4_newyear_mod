#!/usr/bin/env python3
"""READ-ONLY. Keep capture.py in the same folder. freeze.py must be OFF.
    light_record.py [ps4_ip]
Press your headlight button ONCE each time it says PRESS, and never otherwise."""
import asyncio, gzip, json, struct, sys, time
from capture import PS4Debug, BASE, TABLE

OUT = "pc3_lights.bin.gz"
VTABLE = 0x246D638 + BASE
LAMP_QUEUE = 0x2A87D80 + BASE          # where the game's lamp switch sends its commands
CAR_LEN, FLAGS = 0x5800, 0x1190
# (seconds between presses, number of presses) for each round
ROUNDS = [(3.0, 6), (2.0, 8), (4.0, 5)]
REST = 4                               # untouched snapshots after each round

def follows(values, presses):
    """True if the value changes at every press and at no other time"""
    return all((values[i] != values[i - 1]) == (presses[i] != presses[i - 1])
               for i in range(1, len(values)))

async def main(ip):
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
            cars.append((obj, actor))
    if len(cars) < 2:
        sys.exit("Fewer than 2 cars found.")

    async def light(obj):
        return (await rd(obj + FLAGS, 4))[2] & 0x10

    async def cue(text):
        print(f"\a\n>>> {text} <<<", flush=True)

    out = gzip.open(OUT, "wb")
    def save(info, blobs):
        head = json.dumps(info).encode()
        body = b"".join(blobs.values())
        info_len = json.dumps({"parts": [(k, len(v)) for k, v in blobs.items()]}).encode()
        out.write(struct.pack("<III", len(head), len(info_len), len(body)) + head + info_len + body)

    print("First, finding your car. Don't touch the light button yet.")
    await asyncio.sleep(2)
    before = [await light(o) for o, _ in cars]
    await cue("PRESS the light button once")
    await asyncio.sleep(3)
    changed = [i for i, (o, _) in enumerate(cars) if await light(o) != before[i]]
    if len(changed) != 1:
        sys.exit("Could not tell which car is yours (press once, only when asked). Run again.")
    me, mine = cars[changed[0]]
    bot, bots_actor = next(c for c in cars if c[0] != me)
    print("Found your car.")

    # objects your car points to, chosen once so every snapshot has the same layout
    kids = []
    for (q,) in struct.iter_unpack("<Q", await rd(me, CAR_LEN)):
        if len(kids) < 40 and q >= 0x1000000 and q % 8 == 0 and q not in kids and await rd(q, 8):
            kids.append(q)

    async def snapshot():
        blobs = {f"me@{me:x}": await rd(me, CAR_LEN), f"actor@{mine:x}": await rd(mine, 0x1800),
                 f"queue@{LAMP_QUEUE:x}": await rd(LAMP_QUEUE, 0x1000)}
        for q in kids:
            blobs[f"kid@{q:x}"] = await rd(q, 0x200)
        return blobs

    async def other_cars(tag):
        save({"tag": tag}, {f"bot@{bot:x}": await rd(bot, CAR_LEN),
                            f"botactor@{bots_actor:x}": await rd(bots_actor, 0x1800)})

    try:
        await other_cars("bot_start")
        shots, presses, count, good = [], [], 0, 0
        for number, (gap, times) in enumerate(ROUNDS * 2, 1):
            print(f"\nROUND {number}: wait for each PRESS (every {gap:.0f} s)")
            first = len(shots)
            for step in range(times + REST):
                pressing = step < times
                if pressing:
                    for left in (2, 1):
                        print(f"  {left}...", end="", flush=True)
                        await asyncio.sleep(gap / 4)
                    await cue("PRESS")
                    count += 1
                    await asyncio.sleep(gap / 2)
                else:
                    if step == times:
                        print("  STOP - don't touch the lights")
                    await asyncio.sleep(1)
                blobs = await snapshot()
                save({"tag": "shot", "round": number, "presses": count, "t": time.time()}, blobs)
                shots.append(blobs)
                presses.append(count)
            flag = [s[f"me@{me:x}"][FLAGS + 2] & 0x10 for s in shots[first:]]
            if follows(flag, presses[first:]):
                good += 1
                print(f"Round {number} OK ({good} good)")
            else:
                print(f"Round {number}: presses and lights didn't line up, we'll do another.")
                del shots[first:], presses[first:]
            if good >= len(ROUNDS):
                break
        await other_cars("bot_end")
        if good < 2:
            print("\nNot enough clean rounds. Run it again.")
            return
        found = 0
        for key in shots[0]:
            if all(len(s[key]) == len(shots[0][key]) for s in shots):
                found += sum(follows([s[key][i] for s in shots], presses) for i in range(len(shots[0][key])))
        print(f"\nDONE: {good} clean rounds, {found} bytes follow your light button exactly.")
        print(f"Upload {OUT}")
    finally:
        out.close()

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "192.168.100.62"))
