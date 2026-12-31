#!/usr/bin/env python3
"""PC3 (CUSA16105) Happy New Year show. One file, no other scripts needed.

  newyear_final.py                         midnight by this PC's clock
  newyear_final.py --tz Europe/Paris       midnight in any time zone (or --tz +01:00)
  newyear_final.py --test 90               rehearsal: "midnight" in 90 seconds
  newyear_final.py --restore               remove everything from the game
  add --ip 192.168.x.x if the console address differs

Bots freeze and idle. From 60 s before midnight they rev up and down, higher and higher;
the last 10 seconds are one sharp rev per count; at 00:00 they hold
maximum revs. Headlights speed up with them. Your car stays free.
Ctrl+C restores the game."""
import argparse, asyncio, datetime as dt, math, random, struct, sys, time

BASE, TABLE, VTABLE = 0x400000, 0x2A86868 + 0x400000, 0x246D638 + 0x400000
FRAC = 0x23C7300 + BASE   # float: bots' revs as a fraction of their limit, -1 = released
ON = FRAC + 4             # u32: 1 = we drive the headlights
MASK = FRAC + 8           # u32: bit n = headlights of car number n
HOOKS = {   # name: (game function, its first bytes, our code address, our code)
    "bots": (0xE90960 + BASE, "554889e541574156415541545348", 0x23C7600 + BASE,
             "83bf64240000020f85890000008b05edfcffff85c00f887b000000c5f96ec0c5fa59877c0a0000c5fa1187d4010000c5fa118724180000c5fa590562000000c5fa1187d4110000c5fa1187f8110000c687d001000000c787ac01000000000000c787b001000000000000c787b401000000000000c787100a000000000000b80000803f8987e8010000898700120000898738180000c3554889e54157e9c592acfe5077d63d"),
    "lamps": (0xE96680 + BASE, "554889e54157415641554154534883e4", 0x23C7700 + BASE,
              "833dfdfbffff000f848c00000057565251415041514883ec28c5f8110424c5f8114c2410488dbe20d5ffff8b8f101600008b05d1fbffff0fa3c8b8000000000f8305000000b80000803f3987981100000f842c00000085c00f8410000000f0818f9011000000001000e90b000000f081a790110000ffffefffc5f96ec0e80e05b5fec5f8100424c5f8104c24104883c42841594158595a5e5f554889e54157e9e2eeacfe"),
}
SETTER, SETTER_SIG = 0xF17C90 + BASE, "554889e54156534883ec404c8b351ea1"
IDLE, FULL = 0.13, 0.985          # fraction of the rev limit
BUILD_UP = 60.0                   # seconds of revving before midnight
ALL, ODD, EVEN, NONE = 0xFFFFFFFF, 0xAAAAAAAA, 0x55555555, 0


class Console:
    """minimal ps4debug client that reconnects if the link drops"""
    def __init__(self, ip):
        self.ip, self.io, self.pid = ip, None, None

    async def _cmd(self, code, payload=b""):
        if not self.io:
            self.io = await asyncio.wait_for(asyncio.open_connection(self.ip, 744), 10)
        self.io[1].write(struct.pack("<III", 0xFFAABBCC, code, len(payload)) + payload)
        await self.io[1].drain()
        await self._status()

    async def _status(self):
        s = await self._recv(4)
        if 0x80000000 not in (int.from_bytes(s, "little"), int.from_bytes(s, "big")):
            raise ConnectionError(f"console refused a command (status {s.hex()})")

    async def _recv(self, n):
        return await asyncio.wait_for(self.io[0].readexactly(n), 15)

    def drop(self):
        if self.io:
            self.io[1].close()
        self.io = None

    async def _list(self, code, fmt, payload=b""):
        await self._cmd(code, payload)
        count, = struct.unpack("<I", await self._recv(4))
        return list(struct.iter_unpack(fmt, await self._recv(count * struct.calcsize(fmt))))

    async def attach(self):
        procs = await self._list(0xBDAA0001, "<32sI")
        self.pid = next((i for n, i in procs if b"eboot.bin" in n), None)
        if self.pid is None:
            sys.exit("The game is not running.")

    async def maps(self):
        rows = await self._list(0xBDAA0004, "<32sQQQH", struct.pack("<I", self.pid))
        return [(s, e, p) for _, s, e, _, p in rows if e > s]

    async def read(self, addr, n):
        await self._cmd(0xBDAA0002, struct.pack("<IQI", self.pid, addr, n))
        return await self._recv(n)

    async def write(self, addr, data):
        await self._cmd(0xBDAA0003, struct.pack("<IQI", self.pid, addr, len(data)))
        self.io[1].write(data)
        await self.io[1].drain()
        await self._status()


async def hook_state(ps4, name):
    """('clean' | 'ours' | 'other', entry, original bytes, code address, code)"""
    entry, sig, cave, code = HOOKS[name]
    sig, code = bytes.fromhex(sig), bytes.fromhex(code)
    now = await ps4.read(entry, len(sig))
    jump = b"\xe9" + struct.pack("<i", cave - (entry + 5)) + b"\x90"
    if now[6:] != sig[6:] or not (now[:6] == sig[:6] or (now[0] == 0xE9 and now[5] == 0x90)):
        sys.exit("Game code not as expected (wrong game or version). Restart the game.")
    state = "clean" if now == sig else "ours" if now[:6] == jump else "other"
    return state, entry, sig[:6], cave, code, jump


async def restore(ps4):
    await ps4.write(FRAC, struct.pack("<fI", -1.0, 0))
    for name in HOOKS:
        _, entry, orig, _, _, _ = await hook_state(ps4, name)
        await ps4.write(entry, orig)


async def install(ps4):
    if await ps4.read(SETTER, 16) != bytes.fromhex(SETTER_SIG):
        sys.exit("Headlight code not as expected. Nothing written.")
    maps = await ps4.maps()
    states = [await hook_state(ps4, name) for name in HOOKS]
    for _, _, _, cave, code, _ in states:
        if not any(s <= cave and cave + len(code) <= e and p & 4 for s, e, p in maps):
            sys.exit("Spare code area is not executable. Nothing written.")
    for _, entry, orig, _, _, _ in states:       # also clears older freeze.py / lights.py patches
        await ps4.write(entry, orig)
    await asyncio.sleep(0.3)
    await ps4.write(FRAC, struct.pack("<fII", -1.0, 0, 0))
    for _, _, _, cave, code, _ in states:
        await ps4.write(cave, code)
        if await ps4.read(cave, len(code)) != code:
            sys.exit("Write check failed. Game code untouched.")
    for _, entry, _, _, _, jump in states:
        await ps4.write(entry, jump)


async def count_cars(ps4):
    bots = others = 0
    for obj in struct.unpack("<64Q", await ps4.read(TABLE, 512)):
        if not obj:
            continue
        holder, = struct.unpack("<Q", await ps4.read(obj + 0x55A8, 8))
        actor, = struct.unpack("<Q", await ps4.read(holder + 8, 8)) if holder else (0,)
        if actor and struct.unpack("<Q", await ps4.read(actor, 8))[0] == VTABLE:
            kind, = struct.unpack("<I", await ps4.read(obj + 0x2464, 4))
            bots += kind == 2
            others += kind != 2
    return bots, others


def midnight(tz_name, test):
    if test is not None:
        return time.time() + test, "rehearsal"
    if tz_name is None:
        zone = dt.datetime.now().astimezone().tzinfo
    elif tz_name[0] in "+-":
        hours, _, minutes = tz_name[1:].partition(":")
        offset = dt.timedelta(hours=int(hours), minutes=int(minutes or 0))
        zone = dt.timezone(offset if tz_name[0] == "+" else -offset)
    else:
        from zoneinfo import ZoneInfo
        zone = ZoneInfo(tz_name)
    now = dt.datetime.now(zone)
    year = now.year + 1
    if (now.month, now.day, now.hour) == (1, 1, 0):
        year = now.year                     # started just after midnight: celebrate at once
    target = dt.datetime(year, 1, 1, tzinfo=None if tz_name is None else zone)
    if tz_name is None:       # local time: let the OS apply its own clock rules
        target = target.astimezone()
    return target.timestamp(), f"{target:%Y-%m-%d %H:%M} {tz_name or 'local time'}"


class Show:
    """what the bots and lights should do, given the seconds left until midnight"""
    def __init__(self):
        self.rev_phase = self.light_phase = 0.0

    def frame(self, left, step):
        if left > BUILD_UP:                                   # waiting
            return IDLE, ALL
        if 0 < left <= 10:                                    # one hard rev for every count
            count = math.ceil(left)                           # 10, 9, ... 1
            since_tick = count - left                         # 0 -> 1 within that second
            peak = 0.65 + (FULL - 0.65) * (10 - count) / 9    # each one higher than the last
            revs = peak if since_tick < 0.45 else IDLE        # drop back so the next one stands out
            return revs, ALL if since_tick < 0.35 else NONE   # headlights flash on the same beat
        if left > 0:                                          # build-up
            p = 1.0 - left / BUILD_UP                         # 0 -> 1
            self.rev_phase += step / (6.0 - 4.8 * p)          # one swing: 6 s -> 1.2 s
            swing = 0.5 - 0.5 * math.cos(2 * math.pi * self.rev_phase)
            low, high = IDLE + 0.35 * p, 0.35 + (FULL - 0.35) * p
            self.light_phase += step * (1.0 + 6.0 * p)        # light steps per second
            n = int(self.light_phase)
            if p < 0.35:
                mask = ALL if n % 2 == 0 else NONE            # blink
            elif p < 0.65:
                mask = ODD if n % 2 == 0 else EVEN            # alternate
            else:
                mask = (0x11111111 << (n % 4)) & ALL          # chase
            return low + (high - low) * swing, mask
        since = -left                                         # midnight and after
        self.light_phase += step * 8.0
        n = int(self.light_phase)
        act = int(since / 6) % 4
        if act == 0:
            mask = ALL if n % 2 == 0 else NONE
        elif act == 1:
            mask = (0x11111111 << (n % 4)) & ALL
        elif act == 2:
            mask = ODD if n % 2 == 0 else EVEN
        else:
            random.seed(n)
            mask = random.getrandbits(32)                     # fireworks
        return FULL, mask


async def run(args):
    ps4 = Console(args.ip)
    await ps4.attach()
    if args.restore:
        await restore(ps4)
        print("Game restored.")
        return
    target, label = midnight(args.tz, args.test)
    await install(ps4)
    show, shown, last, warned = Show(), None, time.time(), False
    celebrated = False
    try:
        await ps4.write(ON, struct.pack("<I", 1))
        bots, others = await count_cars(ps4)
        print(f"Armed for {label}. Bots: {bots}, other cars: {others}.")
        if bots == 0 or others != 1:
            print("Check that: expected your car as the only 'other' one.")
        print(f"Unpause at least {BUILD_UP:.0f} s before midnight, or you will not hear it. Ctrl+C ends.")
        while True:
            now = time.time()
            left, step, last = target - now, min(now - last, 0.5), now
            frac, mask = show.frame(left, step)
            try:
                await ps4.write(FRAC, struct.pack("<f", frac))
                await ps4.write(MASK, struct.pack("<I", mask))
            except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
                print("\nlink lost, retrying...")
                ps4.drop()
                await asyncio.sleep(1)
                continue
            if not warned and left <= BUILD_UP + 20:
                print("\a\n\n>>> UNPAUSE THE GAME NOW <<<\a\n")
                warned = True
            if left > 0 and math.ceil(left) != shown:
                shown = math.ceil(left)
                h, rest = divmod(shown, 3600)
                print(f"\r{h:02}:{rest // 60:02}:{rest % 60:02} to go   ", end="", flush=True)
            elif left <= 0 and not celebrated:
                celebrated = True
                print("\n\a*** HAPPY NEW YEAR! ***", flush=True)
            # idle for hours costs little; the show itself updates about 20 times a second
            await asyncio.sleep(0.5 if left > BUILD_UP + 2 else 0.05)
    finally:
        ps4.drop()                       # Ctrl+C may have cut a command in half
        try:
            await ps4.attach()
            await restore(ps4)
            print("\nGame restored.")
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError):
            print("\nCould not restore: run again with --restore, or restart the game.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tz", help="time zone name (Europe/Paris) or offset (+01:00)")
    ap.add_argument("--test", type=float, help="pretend midnight is this many seconds from now")
    ap.add_argument("--ip", default="192.168.100.62")
    ap.add_argument("--restore", action="store_true")
    try:
        asyncio.run(run(ap.parse_args()))
    except KeyboardInterrupt:
        pass
