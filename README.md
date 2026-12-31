# 🎆 PC3 PS4 New Year Mod (CUSA16105)

![Platform](https://img.shields.io/badge/platform-PS4-003791?logo=playstation&logoColor=white)
![Game](https://img.shields.io/badge/game-Project%20CARS%203%20%7C%20CUSA16105-e10600)
![Type](https://img.shields.io/badge/type-GoldHEN%20plugin-gold)
![Status](https://img.shields.io/badge/status-experimental-orange)

<div align="center">
  <video src="https://github.com/user-attachments/assets/7ff19d5e-dbe9-45ab-9867-21a6610adb27" controls width="85%">
    <a href="https://github.com/user-attachments/assets/7ff19d5e-dbe9-45ab-9867-21a6610adb27">New Year sample video</a>
  </video>
</div>

A small PS4 GoldHEN plugin for **Project CARS 3** (`CUSA16105`) that stages a "Happy New Year" show on track — no PC needed at runtime.

When armed, the plugin patches the running game to hold the AI cars in place and drive a timed show: rev build-up, headlight sweeps, steering wiggles, a 10-second countdown, then a midnight celebration. It can trigger on real local midnight (from the console's time zone) or run as a 90-second rehearsal.

## ✨ How it works

- Runs as a GoldHEN `.prx` plugin loaded into the game process.
- Verifies the target title (`CUSA16105`) and patches two game functions with small rip-relative code caves (bots/state control + headlight control), guarded by the original function signatures.
- A worker thread reads controller input and, when armed, writes the show state (revs / steering / headlight mask / hold) each frame.
- Disarm restores the original bytes and releases control back to the game.

## 🎮 Controls (in-game, hold ~1 s, works in pause menu)

| Combo | Action |
|---|---|
| `L3 + R3` | 🕛 Arm for real midnight (console local time) |
| `L3 + SQUARE` | 🧪 Rehearsal — "midnight" in 90 s |
| `L3 + TRIANGLE` | ⏹️ Disarm / stop and restore the game |

> [!TIP]
> While armed the plugin also holds R3 (rear view) and can drive your car with the same show (see `INCLUDE_MY_CAR` in `goldhen_plugin/main.c`).

## 📁 Repository layout

```text
.
├── goldhen_plugin/      # GoldHEN PRX plugin (source + Makefile)
│   ├── main.c
│   ├── Makefile
│   └── README.md
└── capture/             # Python RE/capture helpers used during development
    ├── capture.py
    ├── find_source.py
    ├── freeze.py
    ├── lamplab.py
    ├── light_record.py
    ├── light_watch.py
    ├── lights.py
    ├── newyear.py
    ├── newyear_final.py
    ├── state_record.py
    └── watch.py
```

Local reverse-engineering notes/scripts and the game eboot are intentionally kept out of git (see `.gitignore`).

## 🔧 Build & deploy

See [`goldhen_plugin/README.md`](goldhen_plugin/README.md) for build requirements, the `make` command, FTP deployment, and logging.

## ⚠️ Notes / safety

> [!WARNING]
> - Built for **Project CARS 3 CUSA16105** only; the plugin refuses to install if the process/title or function signatures don't match.
> - Patching is runtime-only (in memory). Disarming/restoring puts the original bytes back; restarting the game fully resets state.
> - Use at your own risk.
