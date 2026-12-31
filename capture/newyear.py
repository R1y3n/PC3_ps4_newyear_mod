#!/usr/bin/env python3
"""Happy New Year headlight show. Needs lights.py and capture.py alongside.
    newyear.py [speed=1] [ps4_ip]     2 = twice as fast. Ctrl+C ends, lights stay on."""
import asyncio, random, struct, sys
import lights
from capture import PS4Debug

MIN_HOLD = 0.05          # shortest on/off the game is given time to draw
MORSE = {"H": "....", "A": ".-", "P": ".--.", "Y": "-.--",
         "N": "-.", "E": ".", "W": ".--", "R": ".-."}

def countdown():
    """10 to 1: one blink per count, quicker near the end"""
    for n in range(10, 0, -1):
        beat = 1.0 if n > 3 else 0.6
        yield f"{n}", 1, 0.15
        yield None, 0, beat - 0.15

def fireworks():
    yield "BOOM!", 0, 0.4
    for _ in range(8):                       # random bursts with dark gaps between
        for _ in range(random.randint(3, 7)):
            yield None, 1, random.uniform(0.05, 0.1)
            yield None, 0, random.uniform(0.05, 0.1)
        yield None, 0, random.uniform(0.2, 0.5)

def morse(text="HAPPY NEW YEAR", unit=0.18):
    yield None, 0, 1.0
    for word in text.split():
        for letter in word:
            yield letter, 0, 0
            for mark in MORSE[letter]:
                yield None, 1, unit * (3 if mark == "-" else 1)
                yield None, 0, unit
            yield None, 0, unit * 2          # 3 units between letters
        yield " ", 0, unit * 4               # 7 units between words

async def main(speed, ip):
    await lights.main("on", ip)              # installs the hook if needed
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    level = lambda v: lights.write(ps4, pid, lights.WANT, struct.pack("<f", v))
    clock = asyncio.get_running_loop().time
    try:
        while True:
            for part in (countdown, fireworks, morse):
                due = clock()
                for label, on, hold in part():
                    if label:
                        print(label, end=" ", flush=True)
                    if hold:
                        await level(float(on))
                        due += max(hold / speed, MIN_HOLD)
                        await asyncio.sleep(max(0, due - clock()))
                print()
    finally:
        ps4.io = None                        # Ctrl+C may cut a command in half
        await level(1.0)

if __name__ == "__main__":
    try:
        speed = float(sys.argv[1]) if len(sys.argv) > 1 else 1.0
        if speed <= 0:
            raise ValueError
    except ValueError:
        sys.exit(__doc__)
    try:
        asyncio.run(main(speed, sys.argv[2] if len(sys.argv) > 2 else "192.168.100.62"))
    except KeyboardInterrupt:
        pass
