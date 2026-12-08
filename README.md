<div align="center">

<img src="https://agentaquarium.danamsalem.com/logo-large.png" width="96" height="96" alt="Agent Aquarium icon">

# Agent Aquarium

**Your agents keep working. Don't tap the glass.**

Not another menu-bar monitor: the screen you leave behind.

A lock screen for your Mac that shows what your AI coding agents are doing while you're away. Free and open source (MIT).

[![Download: free](https://img.shields.io/badge/download-free-2f9bd8)](https://github.com/danamsalem/agent-aquarium/releases/latest)
![macOS 13+](https://img.shields.io/badge/macOS-13%2B-555)
![Apple silicon](https://img.shields.io/badge/Apple%20silicon-M1%2B-555)
![Works with Claude Code](https://img.shields.io/badge/works%20with-Claude%20Code-d97757)
[![GitHub stars](https://img.shields.io/github/stars/danamsalem/agent-aquarium?style=social)](https://github.com/danamsalem/agent-aquarium)

**[Download for free](https://github.com/danamsalem/agent-aquarium/releases/latest)** · [Website](https://agentaquarium.danamsalem.com) · [Roadmap](https://github.com/danamsalem/agent-aquarium/issues/9) · [Report a bug](https://github.com/danamsalem/agent-aquarium/issues/new/choose) · [X](https://x.com/dannamsalem)

<br>

<img src="assets/demo.gif" width="800" alt="The Agent Aquarium lock screen cycling through its four themes: Aquarium, Warm, Retro pixel and Cosmic">

▶ [Watch the 49-second demo](https://agentaquarium.danamsalem.com/#video)

<br><br>

**⭐ Like it? [Star the repo](https://github.com/danamsalem/agent-aquarium)** so others can find it.

</div>

<br>

Your Mac stays locked, your agents keep going, and everyone walking past can see you're actually working, not on your seventh coffee break.

## Why

You start a long task in Claude Code, then you need to step away. Leave your Mac unlocked and anyone can walk up to it. Lock it and you can't see whether the agent finished, got stuck or is waiting for your approval.

Agent Aquarium runs as your screensaver, so your Mac stays locked and asks for your password as usual. The screen shows each agent's progress, so you know from across the room whether to come back now or finish your coffee.

## What you get

### On the lock screen

| | |
|---|---|
| **Live agent status** | Every Claude Code session: working, done or waiting for you. The current session's task list is a row of cards that slides along as the agent works. |
| **Needs-you alerts** | The screen glows when an agent is waiting for your approval, so you notice from across the room. |
| **Your away message** | "Back in 10." "In a meeting." Pick a preset or write your own, in any language, right-to-left included. A little crab plays with the letters. |
| **Your calendar** | The meeting you're in and what's next, from Google, Apple or Outlook calendars, so people know when you'll be back. |
| **Plan usage** | How much of your Claude plan's 5-hour and weekly limits you've used, and when they reset. |

### On your Mac

| | |
|---|---|
| **Menu bar fish** | A little fish shows at a glance whether your agents are working or need you. Click it to set your message, switch theme or start the screensaver. |
| **Keep your Mac awake** | Optional: your Mac won't fall asleep in the middle of a long run. The screen still turns off and locks as usual. |
| **Always-on display** | Show the scene full screen on a second monitor all the time. |
| **Saves battery** | On battery, the lock screen draws a little lighter, so it uses less of your charge. You can switch it off in settings. |
| **Local and private** | Everything runs on your Mac. No account, no tracking, no servers of ours. |

## Themes

| Theme | |
|---|---|
| **Aquarium** | Every session is a little robot fish: busy ones swim around, one that needs you taps the glass, finished ones doze on the sand. |
| **Warm** | Warm tones, clean type and a glowing starburst. |
| **Retro pixel** | A CRT terminal with an 8-bit crab. |
| **Cosmic** | Deep space, with an astronaut crab on a jetpack. |

Try them all live on the [website](https://agentaquarium.danamsalem.com).

## Install

**You need:** a Mac with Apple silicon (M1 or later), macOS 13 or later, and [Claude Code](https://claude.com/claude-code).

1. Download the **.dmg** from the **[latest release](https://github.com/danamsalem/agent-aquarium/releases/latest)** and double-click it.
2. In the window that opens, drag **Agent Aquarium** onto **Applications**. Keep that window open: it shows the next steps.
3. Open it. **The first time, macOS blocks it.** That's expected: the app isn't notarized by Apple yet. Do this once:

> [!IMPORTANT]
> **macOS says "Apple could not verify Agent Aquarium"?**
>
> 1. Click **Done** (not Move to Trash).
> 2. Open **System Settings → Privacy & Security**, scroll down to the message about "Agent Aquarium" and click **Open Anyway**, then enter your password.
> 3. Open Agent Aquarium again and click **Open**.
>
> Or run this in Terminal instead: `xattr -dr com.apple.quarantine "/Applications/Agent Aquarium.app"`

4. Follow the short setup. It connects Claude Code (your settings are backed up first) and opens the right pages to pick Agent Aquarium in **System Settings → Wallpaper** (**Screen Saver** on older macOS) and set your Mac to lock **Immediately**.
5. Restart any Claude Code sessions that are already open.

**Updating?** When a new version is out, the menu bar fish and Settings tell you. Replace the app in Applications with the new one; your settings stay.

## Linux

On Linux (tested on Linux Mint/Cinnamon, X11) there is no screen-saver slot to plug a web view into, so Agent Aquarium runs as its own full-screen window — plus a tray icon, a systemd user service for the server, and an xscreensaver mode. No sudo needed:

```bash
git clone https://github.com/danamsalem/agent-aquarium.git
cd agent-aquarium
./linux/install.sh
agent-aquarium
```

Then finish the short setup (it connects Claude Code, with your consent), leave the scene up with `agent-aquarium --display` (Esc closes it), and set your desktop to lock while it shows. Details, limits and uninstall: [docs/LINUX.md](docs/LINUX.md).

## Tips

- **Start it any time:** set a Hot Corner to "Start Screen Saver" in System Settings → Desktop & Dock → Hot Corners.
- **Set your message on the way out:** click the fish in the menu bar and pick a preset.
- **Second monitor:** Settings → Lock screen → **Always-on display** (or the fish in the menu bar). Press Esc to close it.
- **Plan usage** updates when you use `claude` in a terminal (not in the Claude desktop app). The app asks before turning it on, and your own status line keeps working exactly as before.

## FAQ

<details>
<summary><b>Does it unlock my Mac or weaken the lock screen?</b></summary>

<br>

No. It's a regular macOS screensaver: macOS still owns the lock and still asks for your password or Touch ID. Agent Aquarium only draws the picture behind it.
</details>

<details>
<summary><b>Does my code or chat go anywhere?</b></summary>

<br>

No. Claude Code's hooks write each session's state to a file on your Mac, and a small server that only accepts connections from your own Mac shows it on the lock screen. Nothing is sent to us, and we don't run any servers. More in the [privacy policy](https://agentaquarium.danamsalem.com/privacy), and every file and setting it touches is listed in the [technical details](docs/TECHNICAL.md#how-it-works).
</details>

<details>
<summary><b>Which sessions does it show?</b></summary>

<br>

Claude Code sessions running on your Mac: `claude` in Terminal, and the Claude desktop app's Code tab. It can't see sessions that run in the cloud (marked with a cloud icon in the desktop app), Cowork or Dispatch sessions, Chat, claude.ai or the phone app, because those don't run Claude Code's hooks on your Mac. Want them? [Give it a 👍](https://github.com/danamsalem/agent-aquarium/issues/10).
</details>

<details>
<summary><b>Does it work with Codex, Cursor or other agents?</b></summary>

<br>

Claude Code only for now. Support for others is [on the roadmap](https://github.com/danamsalem/agent-aquarium/issues/6): give it a 👍 if you want it, or help build it ([CONTRIBUTING.md](CONTRIBUTING.md) explains how to add an agent).
</details>

<details>
<summary><b>How do I uninstall it?</b></summary>

<br>

Agent Aquarium menu → **Uninstall Agent Aquarium…** removes the Claude Code hooks, the background service and the screensaver. Then drag the app to the Trash.
</details>

<details>
<summary><b>Is it free?</b></summary>

<br>

Yes. It's free and open source under the MIT license.
</details>

## Roadmap and feedback

- **What's next:** the [roadmap](https://github.com/danamsalem/agent-aquarium/issues/9). Give a 👍 to the ideas you want most.
- **Found a bug or have an idea?** [Open an issue](https://github.com/danamsalem/agent-aquarium/issues/new/choose).
- **Like it?** ⭐ Star this repo and share it with a friend who codes with agents.

## For developers

Agent Aquarium is open source. [Technical details](docs/TECHNICAL.md) covers how it works, exactly what it changes on your Mac, and how to build it from source. Want to help? Start with [CONTRIBUTING.md](CONTRIBUTING.md); [Codex and Cursor support](https://github.com/danamsalem/agent-aquarium/issues/6) is a great first project.

## License

[MIT](LICENSE) © 2026 Dan Amsalem.

---

<div align="center">

Made by [Dan Amsalem](https://github.com/danamsalem) · [@dannamsalem](https://x.com/dannamsalem) on X. Works with Claude Code. Not affiliated with Anthropic, OpenAI or Google.

</div>
