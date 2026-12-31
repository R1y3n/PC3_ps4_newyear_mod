#!/usr/bin/env python3
"""TEST: blinks lamp numbers 0-10 one at a time, then tries brightness values on the headlights.
Run `lights.py restore` first. Needs lights.py and capture.py alongside.   lamplab.py [ps4_ip]"""
import asyncio, struct, sys
import lights
from capture import PS4Debug, BASE

LAMP_FN = 0xF16F30 + BASE       # the game's lamp function (car, lamp number, value)
LAMP_SIG = bytes.fromhex("554889e54157415653")
IDX, VAL = 0x23C73E0 + BASE, 0x23C73E4 + BASE    # lamp number (-1 = idle) and value

def cave_code():
    code = bytearray()
    def emit(h):
        code.extend(bytes.fromhex(h))
    def rel(opcode, target):
        emit(opcode)
        code.extend(struct.pack("<i", target - (lights.CAVE + len(code) + 4)))
    rel("8b05", IDX)                                   # mov eax,[IDX]
    emit("85c0" "0f88"); skip = len(code); emit("00000000")     # test eax,eax; js done
    emit("5756" "52514150" "4151")                     # push rdi,rsi,rdx,rcx,r8,r9
    emit("4883ec28" "c5f8110424" "c5f8114c2410")       # save xmm0, xmm1
    emit("488dbe20d5ffff")                             # lea rdi,[rsi-0x2ae0]   (car)
    emit("89c6")                                       # mov esi,eax
    rel("c5fa1005", VAL)                               # vmovss xmm0,[VAL]
    rel("e8", LAMP_FN)                                 # call
    emit("c5f8100424" "c5f8104c2410" "4883c428")       # restore xmm0, xmm1
    emit("41594158" "595a5e5f")                        # pop r9,r8,rcx,rdx,rsi,rdi
    code[skip:skip + 4] = struct.pack("<i", len(code) - (skip + 4))
    code.extend(lights.HOOK_ORIG)
    rel("e9", lights.HOOK + 6)
    return bytes(code)

async def main(ip):
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    rd = lambda a, n: ps4.read_memory(pid, a, n)
    wr = lambda a, d: lights.write(ps4, pid, a, d)
    if await rd(lights.HOOK, len(lights.HOOK_SIG)) != lights.HOOK_SIG:
        sys.exit("The light patch is still on: run `lights.py restore` first.")
    if await rd(LAMP_FN, len(LAMP_SIG)) != LAMP_SIG:
        sys.exit("Game code not as expected. Nothing written.")
    maps = await ps4.get_process_maps(pid)
    code = cave_code()
    if not any(s <= lights.CAVE and lights.CAVE + len(code) <= e and p & 4 for s, e, p in maps):
        sys.exit("Spare code area is not executable. Nothing written.")

    async def lamp(number, value):
        await wr(VAL, struct.pack("<f", value))
        await wr(IDX, struct.pack("<i", number))

    await lamp(-1, 0.0)
    await wr(lights.CAVE, code)
    if await rd(lights.CAVE, len(code)) != code:
        sys.exit("Write check failed. Game code untouched.")
    try:
        await wr(lights.HOOK, b"\xe9" + struct.pack("<i", lights.CAVE - (lights.HOOK + 5)) + b"\x90")
        for number in range(11):                  # 10 is the highest number the game itself uses
            print(f"\a\nLAMP {number}: blinking - what changes on the cars?", flush=True)
            for i in range(12):
                await lamp(number, float(i % 2 == 0))
                await asyncio.sleep(0.5)
            await lamp(number, 1.0 if number == 2 else 0.0)
            await asyncio.sleep(1)
        for value in (0.05, 0.3, 1.0, 5.0, 50.0):
            print(f"\a\nHEADLIGHTS at brightness {value}", flush=True)
            await lamp(2, value)
            await asyncio.sleep(5)
    finally:
        ps4.io = None                             # Ctrl+C may cut a command in half
        await lamp(2, 1.0)
        await asyncio.sleep(0.3)
        await lamp(-1, 0.0)
        await wr(lights.HOOK, lights.HOOK_ORIG)
        print("\nRestored.")

if __name__ == "__main__":
    try:
        asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "192.168.100.62"))
    except KeyboardInterrupt:
        pass
