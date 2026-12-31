#!/usr/bin/env python3
"""READ-ONLY. Keep capture.py alongside; no show or patch running.   state_record.py [ps4_ip]
Saves the game's global memory at three moments of a race start, each while paused."""
import asyncio, gzip, struct, sys, time
from capture import PS4Debug

START, END = 0x2A00000, 0x3128000      # the game's writable globals
STEP = 0x10000
OUT = "pc3_state.bin.gz"
MOMENTS = [
    "on the grid BEFORE the 3, 2, 1 appears",
    "DURING the countdown (pause as soon as you see 3 or 2)",
    "a few seconds AFTER the start, cars moving",
]

async def main(ip):
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    maps = await ps4.get_process_maps(pid)
    ranges = [(max(s, START), min(e, END)) for s, e, p in maps if p & 1 and s < END and e > START]
    total = sum(e - s for s, e in ranges)
    if not total:
        sys.exit("Game globals not found.")
    with gzip.open(OUT, "wb", compresslevel=6) as out:
        for number, moment in enumerate(MOMENTS, 1):
            await asyncio.to_thread(input, f"\a\n{number}/3: pause {moment}, then press Enter. ")
            done, t = 0, time.time()
            for start, end in ranges:
                for addr in range(start, end, STEP):
                    data = await ps4.read_memory(pid, addr, min(STEP, end - addr))
                    out.write(struct.pack("<BQI", number, addr, len(data)) + data)
                    done += len(data)
                    print(f"\r  {done * 100 // total}%  {time.time() - t:.0f} s", end="", flush=True)
            out.flush()
            print("\n  saved. Stay paused until now; you can resume.")
    print("Upload", OUT)

if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "192.168.100.62"))
