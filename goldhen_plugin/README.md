# 🧩 pc3_newyear (GoldHEN plugin)

![Platform](https://img.shields.io/badge/platform-PS4-003791?logo=playstation&logoColor=white)
![Game](https://img.shields.io/badge/game-Project%20CARS%203%20%7C%20CUSA16105-e10600)
![Type](https://img.shields.io/badge/type-GoldHEN%20.prx-gold)
![Build](https://img.shields.io/badge/build-clang%20%2B%20lld-2ea44f)

GoldHEN PRX plugin for **Project CARS 3** (`CUSA16105`) that runs an in-game New Year show (rev build-up, headlight choreography, steering motion, countdown, midnight celebration) with no PC required at runtime.

## ✨ What it does

- Hooks into the CUSA16105 game process only (`sys_sdk_proc_info` title check).
- Verifies target function signatures, then installs two small rip-relative code hooks (bot/state + lamps) and a shared control block.
- Polls the controller and runs a timed show:
  - **Real midnight**: 1 January 00:00 in the console's local time zone (`sceSystemServiceParamGetInt` time zone / summer time).
  - **Rehearsal**: 90-second countdown.
- On disarm/unload, restores original bytes and releases control.

On-screen notifications report status; runtime logs are printed to klog as `[pc3ny] ...`.

## 🎮 Controls

Hold for ~1 second (works in the pause menu):

- `L3 + R3` — 🕛 arm for real midnight
- `L3 + SQUARE` — 🧪 rehearsal ("midnight" in 90 s)
- `L3 + TRIANGLE` — ⏹️ disarm (stop and restore the game)

## 🛠️ Build

### Requirements

- GoldHEN SDK / plugin layout (this Makefile expects it at `~/proj/git/goldhen`):
  - `$(GOLDHEN_ROOT)/OpenOrbis/OpenOrbis/PS4Toolchain` (clang/lld/create-fself + PS4 headers/libs)
  - `$(GOLDHEN_ROOT)/SDK` (`libGoldHEN_Hook`, `crtprx.o`, headers)
  - `$(GOLDHEN_ROOT)/Plugins/common` (`plugin_common.c/.h`)
- `clang` / `ld.lld` (Linux) or Homebrew LLVM (macOS, as per Makefile)

### Compile

```sh
cd goldhen_plugin
make clean
make -j4
```

Output:

```text
bin/pc3_newyear.prx
bin/pc3_newyear.elf
bin/pc3_newyear.oelf
```

> [!NOTE]
> The Makefile builds with `-mstackrealign` (required for PS4 plugin entry stack alignment) and `-O2`.

## 📡 Deploy (GoldHEN FTP)

Example (GoldHEN FTP on port 2121, anonymous):

```sh
curl -T bin/pc3_newyear.prx "ftp://<ps4-ip>:2121/data/GoldHEN/plugins/pc3_newyear.prx"
```

Then register it in `/data/GoldHEN/plugins.ini` under the game title:

```ini
[CUSA16105]
/data/GoldHEN/plugins/pc3_newyear.prx
```

Restart the game / reload GoldHEN plugins after updating the PRX.

> [!NOTE]
> Some GoldHEN FTP setups serve PRX downloads as the unpacked ELF image; a downloaded MD5 may not match the uploaded `.prx` even when the stored file is correct. Verify by remote file size/listing or by a controlled byte-mutation test.

## 📋 Logs

The plugin logs to klog with the `[pc3ny]` prefix:

```sh
# capture a snapshot over FTP and filter
timeout 8 curl --max-time 6 -o klog_snapshot.bin "ftp://<ps4-ip>:2121/dev/klog" || true
strings klog_snapshot.bin | grep "pc3ny"
```

You should see messages like `plugin_load`, `thread running`, `arming ...`, `unpause notice`, etc.

## 📄 Files

- `main.c` — plugin logic, game offsets/signatures, injected code caves, show controller.
- `Makefile` — standalone build against GoldHEN/OpenOrbis toolchain.
