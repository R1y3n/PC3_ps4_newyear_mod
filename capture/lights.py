#!/usr/bin/env python3
"""Headlights of every car, through the game's own setter. Independent of freeze.py.
Needs capture.py alongside.      lights.py on|off|flash|restore [ps4_ip]
on/off stay in force until another command; restore removes the hook."""
import asyncio, struct, sys
from capture import PS4Debug, BASE

HOOK = 0xE96680 + BASE      # per-car function run every frame, rsi = car + 0x2AE0
SETTER = 0xF17C90 + BASE    # the game's headlight setter (car, level)
HOOK_ORIG = bytes.fromhex("554889e54157")            # push rbp; mov rbp,rsp; push r15
HOOK_SIG = bytes.fromhex("554889e54157415641554154534883e4")
SETTER_SIG = bytes.fromhex("554889e54156534883ec404c8b351ea1")
CAVE = 0x23C7400 + BASE     # unused tail of the executable segment
WANT = 0x23C73F0 + BASE     # float level wanted: -1 leave alone, 0 off, 1 on

def cave_code():
    code = bytearray()
    def emit(hexs):
        code.extend(bytes.fromhex(hexs))
    def rip(opcode, target):          # instruction ending in a 32-bit rip-relative offset
        emit(opcode)
        code.extend(struct.pack("<i", target - (CAVE + len(code) + 4)))
    rip("8b05", WANT)                 # mov eax,[WANT]
    emit("85c0")                      # test eax,eax
    emit("0f88"); skip1 = len(code); emit("00000000")           # js done
    emit("3986b8e6ffff")              # cmp [rsi-0x1948],eax   (car+0x1198)
    emit("0f84"); skip2 = len(code); emit("00000000")           # je done
    emit("5756" "52514150" "4151")    # push rdi,rsi,rdx,rcx,r8,r9
    emit("4883ec28" "c5f8110424" "c5f8114c2410")                # save xmm0, xmm1
    emit("488dbe20d5ffff")            # lea rdi,[rsi-0x2ae0]   (car)
    emit("85c0" "740d")               # test eax,eax; jz off
    emit("f0818f9011000000001000")    # lock or  dword [car+0x1190],0x100000
    emit("eb0b")                      # jmp flagged
    emit("f081a790110000ffffefff")    # off: lock and dword [car+0x1190],~0x100000
    emit("c5f96ec0")                  # vmovd xmm0,eax
    emit("e8"); code.extend(struct.pack("<i", SETTER - (CAVE + len(code) + 4)))
    emit("c5f8100424" "c5f8104c2410" "4883c428")                # restore xmm0, xmm1
    emit("4159" "4158" "595a5e5f")     # pop r9,r8,rcx,rdx,rsi,rdi
    done = len(code)
    for at in (skip1, skip2):
        code[at:at + 4] = struct.pack("<i", done - (at + 4))
    code.extend(HOOK_ORIG)
    emit("e9"); code.extend(struct.pack("<i", HOOK + 6 - (CAVE + len(code) + 4)))
    return bytes(code)

async def write(ps4, pid, addr, data):
    await ps4._cmd(0xBDAA0003, struct.pack("<IQI", pid, addr, len(data)))
    ps4.io[1].write(data)
    await ps4.io[1].drain()
    await ps4._recv(4)

async def main(mode, ip):
    ps4 = PS4Debug(ip, 744)
    pid = next(i for n, i in await ps4.get_processes() if "eboot.bin" in n)
    rd = lambda a, n: ps4.read_memory(pid, a, n)
    level = lambda v: write(ps4, pid, WANT, struct.pack("<f", v))
    jump = b"\xe9" + struct.pack("<i", CAVE - (HOOK + 5)) + b"\x90"
    now = await rd(HOOK, len(HOOK_SIG))
    installed = now[:6] == jump and now[6:] == HOOK_SIG[6:]

    if mode == "restore":
        if installed:
            await level(-1.0)
            await write(ps4, pid, HOOK, HOOK_ORIG)
        print("restored")
        return
    if not installed:
        if now != HOOK_SIG or await rd(SETTER, len(SETTER_SIG)) != SETTER_SIG:
            sys.exit("Game code not as expected (restart the game). Nothing written.")
        maps = await ps4.get_process_maps(pid)
        code = cave_code()
        if not any(s <= CAVE and CAVE + len(code) <= e and p & 4 for s, e, p in maps):
            sys.exit("Spare code area is not executable. Nothing written.")
        await level(-1.0)
        await write(ps4, pid, CAVE, code)
        if await rd(CAVE, len(code)) != code:
            sys.exit("Write check failed. Game code untouched.")
        await write(ps4, pid, HOOK, jump)

    if mode == "flash":
        on = 0.0
        try:
            while True:
                await level(on)
                on = 1.0 - on
                await asyncio.sleep(0.25)
        finally:
            ps4.io = None                  # Ctrl+C may cut a command in half
            await level(1.0)
    await level(1.0 if mode == "on" else 0.0)
    print(mode, "sent")

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("on", "off", "flash", "restore"):
        sys.exit(__doc__)
    try:
        asyncio.run(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "192.168.100.62"))
    except KeyboardInterrupt:
        pass
