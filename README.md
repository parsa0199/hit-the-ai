# Whip — stress relief for AI-assisted coding

A silly desktop toy for when you're pair-programming with an AI and it writes something wrong *again*.

You know the feeling: you're in the IDE, the chat panel is open, and the model just confidently suggested the worst possible fix. This project lets you **virtually hit the AI** — whip it, tase it, throw a tomato at it, launch a rocket, whatever helps you vent without actually damaging your monitor.

**This is a joke project.** Nothing here is serious software. It's fullscreen sound + animation overlays that play on top of whatever you're working on, then disappear so you can get back to coding (and arguing with the bot).

## Built entirely with AI

Every line of this repo was written with AI assistance — which is kind of the point. The human wanted a way to punish the AI while using the AI to build the punishment toolkit. Meta, dumb, and fun.

Stack: **Python 3** + **PyQt6** (transparent overlay windows, sounds, a tiny floating launcher bar).

## Project layout

```
launcher.py          # entry point — navbar + target picker
actions/             # one module per weapon + shared helpers
  effect_common.py
  whip.py, taser.py, bat.py, ...
soundeffects/        # .mp3 files
```

## Weapons

| Icon | Effect |
|------|--------|
| 🪢 | Whip |
| ⚡ | Taser |
| ⚾ | Bat |
| 🔥 | Flamethrower |
| ❄ | Snowball |
| 🍅 | Tomato |
| 🥚 | Egg |
| 🚀 | Rocket |
| 💣 | Grenade |

## Requirements

- Python 3.10+
- Linux (X11 or Wayland), macOS, or Windows

## Setup

```bash
cd whip
python3 -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## How to run

**Launcher (recommended)** — one small vertical bar on the right edge of your screen with all weapons:

```bash
python launcher.py
```

- **Toggle an icon on** → that effect repeats until you toggle it off
- **Only one weapon active at a time**
- **Drag the `⋮⋮` grip** to move the bar
- **`×`** closes the app

**Run a single weapon** (each opens its own mini control panel):

```bash
python -m actions.whip
python -m actions.taser
python -m actions.bat
python -m actions.firegun
python -m actions.snowball
python -m actions.tomato
python -m actions.egg
python -m actions.rocket
python -m actions.grenade
```

Click the button, watch the animation blast across your screen, hear the sound, carry on coding.

## Make it more fun

This project will never be finished — and that's the point. If the AI made you mad today, channel that energy into code and make the arsenal worse.

**Ideas we haven't built yet (your move):**
- 🥊 Boxing glove punch
- 💦 Water balloon
- 🧯 Fire extinguisher (ironic)
- 📎 Paper airplane
- 🪨 Anvil (cartoon style)
- 🐔 Rubber chicken
- Combo mode — two weapons at once
- Random weapon roulette
- Hit counter / "AI sins" scoreboard
- Custom sound packs ("it works on my machine", "just use React", etc.)

**Easy wins if you want to contribute:**
- Add a new file under `actions/` + wire it up in `launcher.py` (copy an existing effect and go wild)
- Drop new `.mp3` files into `soundeffects/`
- Tweak timing, arcs, and impact flashes until it feels satisfying
- Better startup message, sillier README lines, cursed emoji choices

No tests required. No architecture reviews. If it makes someone laugh while their copilot hallucinates a third `useEffect`, it's a merge.

Fork it, PR it, or build your own private branch of vengeance. The AI helped write this — the least it can do is take what comes next.

## Notes

- Overlays are click-through — they won't block your mouse after the animation finishes.
- On some Wayland setups, always-on-top windows behave oddly. If effects don't show over other apps, try X11 or check your compositor settings.
- No AI was harmed in the making of this project. Emotionally, maybe.
