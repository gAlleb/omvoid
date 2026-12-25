---
name: omvoid
description: >
  REQUIRED when working on the OMVOID Void Linux distribution — its repository at
  ~/.local/share/omvoid, or the configs it deploys to ~/.config. Use when adding or
  editing install steps, omvoid-* scripts, themes, wallpapers, waybar modules, mango
  (window manager) config, OMVOID Voice, mise tool wrappers, or agent usage collectors.
  Triggers: omvoid, Void Linux, xbps, runit, mango, mmsg, waybar, pywal, wal, swww/awww,
  rofi wallpaper picker, theme, background, install.sh, run_step, omvoid-mise-install,
  omvoid-agent-usage, omvoid-voice, TUI.float, noctalia.
---

# OMVOID

OMVOID is a personal Void Linux distribution: a git repository that installs and
configures a whole desktop. It is not a package — it is a checkout that stays on
the machine and keeps owning its configs.

**Repository:** `~/.local/share/omvoid`, also exported as `$OMVOID_PATH`.

Do not confuse it with Omarchy, the Arch/Hyprland distribution some conventions
were borrowed from. OMVOID targets **Void Linux** (xbps, runit) and **mango**
(a dwl-based Wayland compositor driven by `mmsg`), not Arch and not Hyprland.
Hyprland variants of some configs still exist in the tree but are not the
system in use.

## Layout

| Path | What it is |
|---|---|
| `bin/` | every executable, all named `omvoid-*`. On PATH via `default/.bash_profile`. |
| `install.sh` | the installer: a list of `run_step` calls |
| `install/<group>/<step>.sh` | one install step each, `source`d by `install.sh` |
| `config/` | copied wholesale to `~/.config/` by `install/config/config.sh` |
| `themes/<name>/` | colour schemes: `colors.json`, `icons.theme`, `chromium.theme`, `backgrounds/` |
| `default/` | dotfiles deployed to `$HOME` (`.bashrc`, `.bash_profile`, …) |
| `default/agents/skills/` | these skills, symlinked into agent skill directories |
| `srcpkgs/` | xbps source packages built locally for things missing from Void repos |

State that must not live in the repo goes to `~/.local/state/omvoid/`.
Caches go to `~/.cache/omvoid/` and `~/.cache/omvoid_wallpaper/`.

## Topic guides

Read the matching guide before touching one of these areas:

- [`install-scripts.md`](install-scripts.md) — adding or editing an install step
- [`updating.md`](updating.md) — how a change reaches an installed machine: the file sync, its exclusions, and migrations
- [`theming.md`](theming.md) — themes, wallpapers, and the pywal fan-out
- [`mise-stubs.md`](mise-stubs.md) — lazy CLI wrappers backed by mise
- [`agent-usage.md`](agent-usage.md) — AI agent usage collectors and the waybar module
- OMVOID Voice — [English guide](../../../../doc/VOICE.md) · [Русское руководство](../../../../doc/VOICE.ru.md)
- [`iso.md`](iso.md) — the installation image, and writing install steps that survive a chroot
- [`void-runit.md`](void-runit.md) — services on Void: the three directories, why /var/service is a trap in a chroot
- [`void-xbps.md`](void-xbps.md) — xbps and xbps-src: repositories, keys, building and publishing packages

## OMVOID Voice

Use `bin/omvoid-voice` from the checkout being tested. It loads `default/voice/`.
Check `doctor` for the effective mode, provider, recognizer and data paths.
`OMVOID_VOICE_HOME` isolates a preview's settings and models. It still shares
the desktop. `test "Next workspace"` previews the rules without executing
actions or calling AI. `ask` sends a real request to the active provider.

Keep commands and system readings local in Private and Hybrid. The optional
Qwen classifier only proposes actions from the local list. The selected AI answers
questions. Switching to Private can activate an installed Qwen while the
external provider stays saved for Hybrid. Check both modes when changing
routing. Run `python3 -IB -m unittest discover -s default/voice/tests` from
the repo root and update both guides when user-facing behavior changes.

Distinguish a draft for Codex Desktop from `omvoid-voice agent [folder]`.
Drafts stay in the conversation until the user asks for an edit or insertion.
The project agent resumes a separate Codex or Claude CLI session in Hybrid
with local speech recognition. Even read-only access lets the CLI choose files.
`OMVOID_VOICE_HOME` does not isolate CLI accounts, history, project access or
the session lock. Use temporary projects and simulated CLI events for tests.
The temporary Mango desktop uses a fresh browser profile but runs as the same
user. Personal phrases live in `voice-routines.json` next to `voice.json`.

For app tasks use `omvoid-agent computer --help` or `omvoid-agent browser --help`.
These commands share Voice's **Settings → Agent and permissions**. Check
**Settings → Confirmations** before testing. With confirmations off, configured
actions and data transfers proceed immediately. Project access defaults to
reading, with **Edits through Voice** available separately. A control ID belongs to one focused window and
one snapshot. Pass its `revision` as `--revision VALUE` to `press` or `fill`.
Recheck the result after each change. Respect the user's confirmation setting.
`computer run "goal"` uses the configured desktop. The `--window` flag pins the
focused window. `browser run "goal"` uses a temporary Chromium profile via a
private pipe. Only direct voice commands can press ordinary page buttons, fill
non-secret fields, choose an option or download a link. Never enter credentials.
Hand control to the user for login. Resume on the same origin. GUI requests never inherit
project permissions. Test with synthetic windows and pages, never personal tabs.

## Conventions that apply everywhere

**Every executable is `bin/omvoid-<verb>-<noun>`**, no extension, `chmod +x`.
Existing families: `omvoid-theme-*`, `omvoid-cmd-*`, `omvoid-launch-*`,
`omvoid-mise-*`, `omvoid-agent-usage-*`. Follow the nearest family when adding one.

**The repo is the source; `~/.config` is a copy.** `install/config/config.sh`
does `cp -R config/* ~/.config/`. Editing a live config under `~/.config` alone
means the change is lost on the next install and absent on a fresh machine —
change both, or change the repo and re-copy. Themes are the exception: they are
**symlinked**, so repo edits take effect immediately.

**Void, not Arch.** Packages come from `xbps-install -y`, never pacman/yay.
System services are runit: `sudo ln -s /etc/sv/<name> /var/service`. User
services live in `~/.config/service` (`SVDIR`), started by `runsvdir`.
When something is missing from Void repos, it is either built from `srcpkgs/`
or fetched from GitHub releases (see `install/development/mihomo.sh` for the
pattern: resolve the asset URL, verify the arch, install by hand).

**Terminal UIs open floating.** Launch them through
`omvoid-launch-tui <command>` — it sets `--class=TUI.float`, and
`config/mango/conf/windowrules.conf:15` floats and centres that appid at
800×600. Do not spawn a terminal directly for a TUI.

**Ask before restructuring.** This is one person's system, tuned by hand over
time. Odd-looking negative margins, commented-out lines and duplicated configs
are usually deliberate. Explain what you would change and why before changing it.
