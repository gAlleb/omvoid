# OMVOID Voice

**English** · [Русский](VOICE.ru.md) · [OMVOID desktop manual](MANUAL.md#voice-control)

Use your voice to switch workspaces, type in a focused field, set a timer or ask a question. Start with the local commands. Add an answering model when you want explanations or help with a project.

> **First time?** Press **Super+Shift+V**, choose **Set up voice control**, then follow [First run](#first-run). **Super+Alt+V** stops the microphone at any time during a conversation. Super is the Windows or logo key.

## Contents

| Section | Quick links |
| --- | --- |
| **[Try it out](#try-it-out)** | [Choose a search method](#choose-a-search-method) · [What Voice remembers](#what-voice-remembers) |
| **[Getting started](#choose-a-setup)** | [What works offline](#what-works-offline) · [First run](#first-run) · [Controls](#controls) · [Confirmations](#confirmations) · [How it works](#how-a-phrase-becomes-an-action) |
| **[Voice commands](#voice-commands)** | [Workspaces](#workspaces-and-focus) · [Apps and windows](#opening-and-arranging-apps) · [Audio and brightness](#sound-brightness-and-playback) · [Timers](#timers-and-local-answers) · [OMVOID](#omvoid-settings-and-tools) · [Search](#websites-searches-and-research) · [Browser research](#browser-research-with-sources) · [Sequences](#combining-actions) · [Personal routines](#personal-routines) |
| **[Dictation and editing](#dictation-and-editing)** | [Writing a draft](#write-a-draft-first) · [Brave, Codex Desktop and Alacritty](#brave-codex-desktop-and-alacritty) · [Selected text and replies](#selected-text-and-replies) · [Conversations](#conversations) |
| **[Screen, apps and projects](#screen-apps-and-projects)** | [Screenshots](#ask-about-an-image) · [Explain an error](#diagnose-an-error) · [Buttons and fields](#work-with-the-focused-app) · [Agent settings](#app-control-and-permissions) · [App tasks](#give-the-agent-a-task) · [Screenshots and gestures](#screenshots-and-gestures) · [Agent browser](#agent-browser) · [Pages and tabs](#browser-pages-and-tabs) · [Agent desktop](#temporary-agent-desktop) · [Code and files](#ask-about-a-project-or-edit-it) · [Project agent](#project-agent) · [Freefall and Skydive](#freefall-and-skydive) |
| **[Speech and audio](#speech-and-audio)** | [Languages](#input-language-and-reply-language) · [Recognition](#choose-a-recognizer) · [Downloads and voices](#downloads-voices-and-disk-space) · [Pauses and interruptions](#pauses-interruptions-and-media) · [Microphone](#microphone-and-timing) · [Appearance](#appearance) |
| **[Modes and AI models](#modes-and-ai-models)** | [Routing](#what-happens-to-a-phrase) · [Qwen](#built-in-qwen) · [Command suggestions from Qwen](#command-suggestions-from-qwen) · [Providers](#choose-a-provider) · [Keys and privacy](#keys-and-returning-to-local-use) |
| **[Optional servers and voices](#optional-servers-and-voices)** | [Recognition or playback](#recognition-or-playback) · [Voice plug-ins](#voice-plug-ins) |
| **[Command line and files](#command-line-and-files)** | [Agent CLI](#agent-commands-in-a-terminal) · [Offline test](#test-one-stage-at-a-time) · [Installation and storage](#installation-and-storage) · [Running a checkout](#running-a-checkout) |
| **[Troubleshooting](#troubleshooting)** | [Checking ydotoold](#checking-ydotoold) |

## Try it out

**Start with “What can you do?”** Press **Super+Alt+V**, wait for “Listening” and ask. With local speech recognition, Voice picks a few examples for your current mode. You can also say “Help” or “What can I say?”. Say “Stop” to end the conversation.

After [first run](#first-run), use local recognition, set the input language to English and press **Super+Alt+V**. Say each quoted phrase separately. Wait for the reply or the next prompt on the panel. Keep one conversation open for each example. **One command or question** ends after a single turn. These examples use the default [confirmation settings](#confirmations).

| What you want to do | What to say and what to expect |
| --- | --- |
| Enter a search in [Brave](#brave-codex-desktop-and-alacritty) without AI | Clear the address bar. “Type Mango documentation” → check the text → “Press Enter”. Say it as your very next phrase within 15 seconds. If asked, check the field and say “Yes, confirm”. |
| Prepare a message for [Codex Desktop](#write-a-draft-first) | “Start a draft” → describe the problem → “Finish dictation” → “Show draft”. Close the preview. For an optional edit by your answering model, say “Turn this into a task for Codex” and review the request. When the draft is ready, click in the message box, say “Insert here” and confirm the paste. Send the message yourself. |
| Understand a [terminal error](#diagnose-an-error) | Choose a model that accepts images. Keep the terminal focused. “What is this error?” → review the screenshot → “Why?”. To request a change, say “Can you fix it?”. Check the diagnosis, project folder and agent permissions. |
| Give a task to a [project agent](#project-agent) | In **Hybrid** with Codex CLI or Claude CLI, say “Agent”. Choose a folder and **Read only**. “Agent, where are the tests?” → “How do I run them?” → “Leave project”. This starts a separate CLI conversation. Your open Codex Desktop chat stays untouched. |
| Ask the [app agent](#give-the-agent-a-task) to inspect a window | Open a calculator, focus it and say “Agent, in this window, which buttons can I use to clear the display?” Review the window title and controls before sharing them with your model. |
| Explore an [open page](#browser-pages-and-tabs) | Scroll to the passage you want. “Read this page” extracts text locally. For an explanation, say “Explain this page” and review the excerpt before sharing it with the model. “Show links” lists available destinations. |

**Try a conversation that spans apps.** Put the caret on a blank line in your editor. In Neovim enter insert mode. Start a conversation and say one phrase at a time, waiting for each result.

1. “Agent, open the calculator on your desktop.”
2. “Multiply 127 by 34.” Check that it displays **4318**.
3. “Add 500 to the result.” Check for **4818**.
4. “Copy the result”, then “Close the calculator”.
5. “Go back to the editor and paste it there.” Voice checks the original window. If it cannot identify that window, focus the field yourself and say “Insert the result”.

This works without an answering model. You can also start with the calculation alone. For hints about the current app, ask “What can I do here by voice?”

### Choose a search method

| Result | Example | Where your request goes |
| --- | --- | --- |
| A tab of results | “Search the web for Mango documentation” | The [search engine](#websites-searches-and-research) in your browser. No answering model required. |
| An explanation from Codex | “Find Mango documentation and explain how to switch windows” | In Hybrid with Codex, review the phrase and allow web search for this answer. |
| An answer with excerpts you can check | “Research Mango documentation in the browser” | In Hybrid, a [temporary browser](#browser-research-with-sources) opens DuckDuckGo. Your chosen model receives the question and excerpts after review. Say “Show last answer” for the links. |
| A task across several pages | “Agent, in the browser, find the Python tutorial and explain how a loop works.” | The [agent browser](#agent-browser) uses a separate profile. You review each destination. The model can choose a link, scroll or return to an earlier page. |

### What Voice remembers

- **The draft and the answer are separate.** “Insert here” uses your draft. “Insert last answer” uses the last completed model or agent reply. System readings and “Read this page” leave that reply in place. Check either one with “Show draft” or “Show last answer”.
- **You can stop at different stages.** “Cancel agent task” keeps the project open. “Leave project” releases the folder and permissions. “Stop listening” ends Voice.
- **The result** lasts up to 60 seconds. Try “Show the result”, “Copy the result” or “Insert the result”. A new task clears the previous result. Start over if you edit the calculator display by hand. In Alacritty, Voice identifies the terminal window. Check the editor mode and caret yourself.

- **“Forget context”** clears Voice history and closes the project and temporary desktop, including its apps. Voice keeps listening. Save anything important first. Project files, your system clipboard and any records kept by the provider remain in place.

[↑ Contents](#contents)

## Choose a setup

What do you want to say? Choose a row first. You can change your mind later without reinstalling Voice.

| Goal | Start with | What you get |
| --- | --- | --- |
| “Next workspace”, “Type hello”, “Set a timer for five minutes” | **Private**, **AI for answers and plans → Off**, **Command suggestions from Qwen** off | The lightest start. Commands, dictation and built-in system answers work after the speech download. |
| Short questions on a modest laptop, without a cloud account | **Private** + **Qwen3 0.6B** | Short offline answers. Try a short explanation before relying on it for harder work. |
| Better offline answers or help with small snippets | **Private** + **Qwen3 4B** | More capacity at the cost of RAM, disk space and CPU time. Use a local service if you already have a suitable model running. |
| Control the desktop locally and ask questions through an existing account | **Hybrid** + a signed-in CLI or configured API | Known commands run locally. Recognized general questions go directly to the selected provider and count toward its usage limits. |
| Review a codebase and follow up on the same task | **Hybrid** + Codex CLI or Claude CLI | Start a [project agent](#project-agent). Choose a project folder and permissions for this conversation. |
| Phrase commands more freely | **Private** or **Hybrid** + **Command suggestions from Qwen** | For an unclear command, Qwen can suggest an action. With confirmations on, you can review it first. Your choice of answering model stays the same. |
| A conversation in which “Open terminal” should be chat text | **Chat only** + an external provider | Normal spoken desktop commands are disabled in conversation. Dedicated tools such as clipboard dictation remain separate. |

**Speech recognition, actions and spoken replies have separate settings.** Use the symptom to find which one to adjust.

| What happens | Example | What to change |
| --- | --- | --- |
| Sound becomes words | You said “workspace eight” but the panel shows the wrong words. | **Input language**, microphone or [recognizer](#speech-and-audio). Start with Canary for English and GigaAM for Russian. |
| Words become an action or answer | The words are right, but an app did not open or the wrong model answered. | For actions, check the [command](#voice-commands) and installed apps. For answers, check the mode and **AI for answers and plans**. |
| An answer becomes sound | The answer is right but spoken in the wrong language or voice. | **Speech and voice → Reply language**, **Voice** and spoken replies. |

A mode controls what Voice may do with a phrase. A provider supplies answers. The recognizer listens in all three modes. **Private** keeps external AI providers out of the conversation. A web search, a separately enabled speech server or Freefall can still use the network.

### What works offline

**Private** is the default mode. For a fully offline setup keep speech recognition and the Piper voice on this computer, and use the built-in models or turn AI off.

| Task | What Voice needs |
| --- | --- |
| Move between workspaces, start apps, arrange windows, set timers, dictate, combine up to five desktop actions | Local speech and the matching desktop tools. No chat model or account required. |
| Find a field, press a labeled button or fill a form | The app must expose controls through the Linux accessibility interface (AT-SPI). Explicit instructions work offline. |
| Explain a concept, interpret a less familiar command or discuss selected text files | A local text model such as Qwen. Enable **Command suggestions from Qwen** for interpreting unfamiliar commands. |
| Explain an error in a selected screenshot | A model that accepts images, for example a compatible local vision server. Both built-in Qwen models are text-only. The result is an answer about that selection. |
| Search a website, use external AI or start Skydive | These tasks can use the network. [Freefall](#freefall-and-skydive) opens a separate screen-control session with its own settings. |

Voice normally works with commands and the controls exposed by the app. If a button is drawn on a canvas and the app supplies no accessible control, Voice cannot click it by reading the pixels. A [screenshot question](#ask-about-an-image) shares only the area you select.

[↑ Contents](#contents)

## First run

1. Open **OMVOID → Controls → Voice** or press **Super+Shift+V**. In a terminal, run `omvoid-voice menu`. See [Running a checkout](#running-a-checkout) if the command is missing.
2. Select **Set up voice control**. Choose the language you will speak. Choose **By language** for a first test. The star marks a hardware recommendation. The number beside each choice is the remaining download.
3. Choose **Commands and dictation only** to test the microphone and controls. You can add Qwen or another provider later. No account is needed for this test.
4. Wait for the download to finish. Setup leaves the microphone off. Press **Super+Alt+V** or choose **Start a conversation**. Wait until the panel says **Listening**.
5. Say “What is the date?” and wait for the answer. Say “Switch to the next workspace”, pause, then “Go to the previous desktop”. Say “Stop listening” or press **Super+Alt+V**.

The automatic profile with the default voice downloads about **190 MB for English** or **207 MB for Russian** on a fresh x86_64 installation. Optional AI and smart pause models are extra. Download sizes vary with what is already on disk.

### Controls

| Shortcut or menu entry | When to use it |
| --- | --- |
| **Super+Alt+V** or left-click the Waybar microphone | Toggle a conversation. Press again to stop, including during playback. |
| **Super+Shift+V** or right-click | Open the menu. Type to filter, press Enter to choose and Esc to go back. |
| Middle-click or **One command or question** | Listen once and stop. |
| **Ctrl+Super+V** or **Dictate to clipboard** | Capture a single phrase for manual pasting. |
| **Hold Super+F8** | With Voice idle, dictate directly into the focused field. Release F8 to insert. **Super+V** in Alacritty and **Ctrl+V** in Vim stay unchanged. |
| **What can I say?** | Search by topic or phrase. Try “windows”, “typing” or “browser”. Examples reflect your language, mode, model and agent permissions. Selecting an example does not run it. |
| **Screen, projects and apps** | One-shot tasks and project conversations. Available after setup when Voice is idle and recognition is local. The agent entry requires Hybrid with Codex CLI or Claude CLI. |
| **Settings** | Select languages, mode, provider, [agent permissions](#app-control-and-permissions), models, sound and appearance. **Diagnostics** is here too. |

The first menu differs from the one you see after setup. During a conversation the home menu shows **Stop listening**. Most setting changes end the current conversation so old privacy settings cannot persist. Start listening again after saving. Appearance can change live.

### Confirmations

Open **Super+Shift+V → Settings → Confirmations** or use the same menu under **Agent and permissions**. The message under the title shows the current state. **The first row turns all Voice approvals on or off.** They start on.

- Choose **Turn all confirmations off** to skip both dialogs and spoken requests. This also applies to `omvoid-agent`. Voice saves your individual rules.
- If the first row says **Turn confirmations on**, prompts are already off. Use **Set up before enabling** to prepare rules. Go back one level and choose **Turn confirmations on** to apply them.
- **When to ask** controls which actions need approval. For example, under **Desktop and web**, set **Close one window** to **Skip prompt** and **Close several windows** to **Ask first**. Select a row to change its value.
- **How to confirm** only changes how you respond to prompts for plans, searches and closing windows. Choose **Button** or **Button or voice**. With the second option you can say “Yes, confirm” when the microphone appears. [Terminal paste and Enter in Brave](#brave-codex-desktop-and-alacritty) have separate rules.

| Section | Independent settings |
| --- | --- |
| Desktop and web | Closing one or several windows, plans, searches, links, screen recording, locking, preventing sleep and dismissing notifications. |
| Text and input | Terminal paste, Enter in Brave, editing the current field, inserting an answer or draft, replacing a selection and showing results in a dialog. |
| Apps and agent | Sharing the task and controls, launching apps, buttons, fields, mouse and keys, browser navigation, opening and closing the agent desktop and returning data through `omvoid-agent`. |
| Send to AI | Screenshots, page contents, a selection or draft, asking AI for a plan and web research with Codex. |
| Projects and files | Choosing access on open, sharing files, applying edits and sending an error diagnosis to the agent. |
| Models and services | Selecting an external AI, opening the agent picker, switching to Freefall, server recognition and speech output, downloading and removing models. |

If one phrase combines switching workspaces and searching the web, Voice shows **one** plan if either **Run plans and suggestions** or **Web searches** is on. Sending a request to AI and running its proposed actions are separate settings. You still need to say “Press Enter” separately in Brave. Voice never presses Enter in a terminal.

**Check the destination before switching off.** A misheard command or model error can close windows, submit a form or change files immediately. Your chosen provider can receive screenshots, page text or project files without a preview. External requests can use your account quota. The app-control switch, project access level, target checks and screen lock still apply. Switching providers, enabling a speech server, downloading a model or removing an unused model in Settings also skips the extra approval.

“Show draft”, “Show last answer” and other requests for text use the Voice panel when confirmations are off.

Voice still needs information only you can supply, such as a project folder, screen region or API key. Applications and the operating system can show their own prompts. **Super+Alt+V** stops Voice. It cannot undo completed actions.

Run `omvoid-voice confirmations off` to skip all prompts or `omvoid-voice confirmations on` to restore your choices. To close one window immediately and ask about groups, use `omvoid-voice confirmations off close` and `omvoid-voice confirmations on close_group`. Check the effective settings with `omvoid-voice doctor`. All `confirm_*` flags and `voice_confirm` show `false` while the main switch is off.

### How a phrase becomes an action

PipeWire supplies audio only while capture is active. A local detector finds speech and pauses. The selected recognizer produces text. In Private and Hybrid, Voice checks for known commands first. “Open the browser” starts an app. “How do I open the browser?” goes to the answering model if you have one enabled. If a phrase is unfamiliar, pause and try the exact wording from the tables.

Try the text alone with English selected. This preview neither runs the command nor contacts a model.

```bash
omvoid-voice test "Switch to the eighth desktop"
```

Look for `"route": "command"`, `"action": "workspace"` and `"value": 8`. If this works but speech fails, compare the words on the panel with the example. [Troubleshooting](#troubleshooting) separates recognition, command matching and desktop issues.

Each `test` call evaluates one phrase with your current settings. It has no active project, previous diagnosis or pending insertion. Try “Can you fix it?” and “Press Enter” after their first steps in a single voice conversation. Run `omvoid-voice examples` for examples in your input language.

[↑ Contents](#contents)

## Voice commands

Use **Private** or **Hybrid** with local speech recognition. Set the input language to English for these examples. Say one quoted phrase at a time. If a command needs a particular app, make sure it is installed first.

The panel shows **Local** for desktop commands and system readings. For AI answers it shows the provider, such as **Codex**, or the built-in model and size, such as **Qwen3 0.6B**. Local commands use no external AI tokens, even in Hybrid. A browser search still sends your query to the search engine.

### Workspaces and focus

| Say | What happens |
| --- | --- |
| “Switch to the next workspace” or “Go to the previous desktop” | Move one Mango workspace right or left. |
| “Workspace three” or “Switch to the eighth desktop” | Go to a workspace from 1 to 9. Digits, number words and ordinals work. |
| “Next window” or “Previous window” | Cycle through windows. |
| “Focus left”, “Focus right”, “Focus up”, “Focus down” | Focus a neighboring window in that direction. |
| “Up”, “Switch down” or “Switch to the window above” | Move focus between windows without scrolling the page. If the recognizer misses “Up”, try “Switch up”. |
| “Window overview” | Show the overview. Say it again to leave. |
| “Switch to Brave” or “Return to Telegram” | Focus a single matching window, even on another workspace. |

After a successful workspace switch, you have **eight seconds** to give a number as your very next phrase. Try “Workspace three”, wait for listening to resume, then say “Now five”. A different command or ending the conversation clears the shortcut.

### Opening and arranging apps

| Say | What happens |
| --- | --- |
| “Open the browser” or “Open private browser” | Start the default browser normally or in a private window. |
| “Open terminal” or “Open files” | Launch Alacritty or Nautilus. |
| “Open editor” or “Open calculator” | Start the configured editor or GNOME Calculator. |
| “Open Telegram” or “Open Obsidian” | Launch the named app. |
| “Open Brave” or “Open VLC” | Find a unique installed launcher by name and start it. |
| “Move this window to workspace three” | Move the focused window to workspace 3. |
| “Move window to the next workspace” or “Move window to the previous workspace” | Move the window and follow it to the neighboring workspace, like **Super+Ctrl+Right** or **Super+Ctrl+Left**. |
| “Minimize window” or “Restore window” | Minimize the focused window or restore the last window you minimized. Restore works even on an empty workspace. |
| “Enter fullscreen”, “Exit fullscreen”, “Toggle fullscreen” | Set or toggle fullscreen for the focused window. |
| “Make Brave fullscreen” | Enter fullscreen only if the focused window belongs to Brave. |
| “Toggle floating” or “Center this window” | Change floating mode or center the window. |
| “Swap left” or “Swap right” | Exchange positions with a window to the left or right. |
| “Swap window up” or “Swap window down” | Exchange positions with a window above or below. |
| “Next layout” | Cycle through Mango window layouts. |
| “Close window”, “Close this window” or “Close Brave” | Close the focused window or the only matching Brave window. |
| “Close both terminal windows” or “Close all terminal windows” | *Both* requires exactly two windows. *All* accepts one to ten with the same application ID. |

**Continue in short phrases.** In one conversation, say each phrase after the previous action finishes.

1. “Open a browser on desktop eight.”
2. “Now open a terminal there.”
3. “Move the browser to the ninth workspace.”
4. “Take me back.”
5. “Close it.”

Here “it” means the browser you just moved. The terminal stays open. You have 30 seconds for each follow-up. Voice checks the identity of the window it opened in this sequence. If that window has disappeared or the reference is ambiguous, name the app explicitly. After launching an app you can also say “Another one” or “Do the same on desktop nine”. These follow-ups work in English and Russian.

To move both windows, say “Move the terminal there” after step 3. “Move it back” returns the terminal to workspace eight. “Take me back” switches your own workspace. You can also say “Now move it to workspace six”. “There” needs a distinct, unambiguous destination.

Under **Settings → Confirmations → When to ask → Desktop and web**, **Close one window** and **Close several windows** are both on by default. Check the apps and titles, then click **Close** or press **Esc** to cancel. The separate **How to confirm → Button or voice** setting (`omvoid-voice voice-confirm on`) lets you say “Yes, confirm” within 10 seconds of the microphone appearing. Silence or a different reply cancels the action. If no microphone appears, use the button.

**To skip only the closing prompt**, use `omvoid-voice confirm-close off`. Explicit close commands then take effect immediately, even for groups. Voice skips both the dialog and spoken approval. The app may ask you to save, but you could lose unsaved work. Voice still rechecks the window count, IDs and titles and cancels if they change. Restore the prompt with `omvoid-voice confirm-close on`. Check `confirm_close` in `omvoid-voice doctor`.

Desktop commands do not pass speech to a shell. A [project agent](#project-agent) has separate permissions.

**Open** starts an app. **Switch to** looks for an existing window by application ID. If several match, use the overview to pick one. For apps beyond the built-in list, use the name in the application menu. Voice excludes hidden launchers, terminal-based desktop entries and shortcuts that require elevated privileges.

### Sound, brightness and playback

| Say | What happens |
| --- | --- |
| “Set volume to thirty-five percent” or “Brightness 70 percent” | Set an absolute level from 0 to 100. |
| “Volume up” or “Lower the volume” | Raise or lower output volume by 5 points. |
| “Mute sound” or “Unmute sound” | Mute or restore the audio output. |
| “Increase brightness” or “Make the screen dimmer” | Change brightness by 10 points on a supported display. |
| “Play music”, “Pause music”, “Toggle playback”, “Stop playback” | Control the current player through `playerctl`. |
| “Next track” or “Previous track” | Skip forward or back. |
| “What’s playing?” | Get the current artist and title if the player exposes them. |

### Timers and local answers

| Say | What happens |
| --- | --- |
| “Set a timer for five minutes” | Start a countdown. |
| “Set a timer for one minute and thirty seconds called tea” | Start a named timer. Use a single word for the name. |
| “Show timers” | See the number of timers and up to 12 names. |
| “Cancel timer tea” or “Cancel the last timer” | Cancel the latest timer with that name or the most recent timer. |
| “Cancel all timers” | Stop all Voice timers. |
| “What time is it?” or “What is the date?” | Get the local time or date. |
| “How much RAM do I have left?” or “How much RAM is free?” | Voice reads available memory from `MemAvailable` in `/proc/meminfo`. |
| “How much space is left on the disk?” or “How much disk space is free?” | Check free space on the volume containing your home folder. |
| “Which process is using the most memory?” | Get the name and resident memory (RSS) of the largest visible process, in MiB. |
| “Why is my CPU usage so high?” | Compare two readings from `/proc` about 0.3 seconds apart. Get total load and the busiest process seen in both samples, if measurable. This is a snapshot. |
| “Which runit services are down?” | Check system services in `/var/service`. Voice skips services marked normally down and reports how many it could not check. |
| “How much battery is left?” | Get battery charge and, when available, an estimated time. |
| “What is two plus two?” or “Calculate twelve divided by three” | Calculate one operation on two numbers. Subtraction and multiplication work too. |

These answers work with AI turned off. Timers run from one second to 24 hours, continue after listening stops and use desktop notifications. Make sure a notification daemon is running.

### OMVOID settings and tools

| Say | What happens |
| --- | --- |
| “Open the menu” or “Open app launcher” | Open the OMVOID menu or the app list. |
| “Open audio settings” or “Open Bluetooth” | Open the sound mixer or Bluetooth manager. |
| “Open network settings” or “Open display settings” | Open the network or display controls. If `wdisplays` is missing, Voice can show the output list from `wlr-randr`. |
| “Open clipboard history” or “Open emoji picker” | Browse previous copies or choose an emoji to copy. |
| “Pick a color” | Click a screen pixel to copy its hex color. |
| “Take a screenshot” | Select a region and open it in the screenshot editor. |
| “Toggle screen recording” | Confirm, then select a region to record. Repeat and confirm to stop the recording. |
| “Toggle the bar” or “Toggle do not disturb” | Toggle Waybar visibility or pause and resume Dunst notifications. |
| “Clear notifications” | Confirm dismissal of current notifications. |
| “Next wallpaper” or “Next theme” | Cycle through backgrounds in the current theme or switch themes. |
| “Set theme to Rain World” | Select an installed theme by exact name. Spaces map to hyphens in the folder name. |
| “Enable animations” or “Disable animations” | Change Mango animations for the current session. Mango may run `exec=` entries again when applying options. |
| “Enable night light” or “Disable night light” | Start or stop Voice’s Gammastep instance at 4000 K on compatible displays. |
| “Open power menu” | Open the session and power controls. |
| “Balanced power mode”, “Enable power saver”, “Enable performance mode” | Select a supported power profile through `powerprofilesctl`. |
| “Keep awake for an hour” or “Resume idle locking” | Confirm a one-hour pause in idle locking with Caffeine, or end the pause. |
| “Lock the screen” or “Start screensaver” | Confirm a screen lock. The screensaver locks with a black background. |
| “Show local models” or “Choose an agent” | View Voice models or confirm opening the OMVOID agent selector. |
| “Next voice”, “Use a male voice”, “Use a female voice” | Switch within the reply language when a matching voice is available. |
| “Change voice to Ryan” or “Change voice to Irina” | Select a Piper voice and its reply language. Input language stays the same. |

Choosing a Piper voice enables spoken replies and switches away from a voice plug-in or server voice. Missing files download automatically when confirmations are off.

### Websites, searches and research

**Opening a website sends data to that site, including in Private mode.** Review the destination before approving. These browser requests work without an AI provider.

| Say | What happens |
| --- | --- |
| “Open example dot org” or “Open example.org in a private window” | Open the HTTPS address in the default browser. |
| “Search the web for MangoWC documentation” | Open Google results. |
| “Search GitHub for Mango” or “Search YouTube for jazz” | Open results on that service. |
| “Open weather” or “Open speed test” | Open wttr.in or Cloudflare’s speed test. |

For an **answer in Voice**, use **Hybrid**. With [Confirmations](#confirmations) on, approve each request manually.

| Say | Where the answer comes from |
| --- | --- |
| “Search Wikipedia for Linux” | An introductory extract from Wikipedia in the input language. |
| “Read news about astronomy” | Up to three Google News headlines. |
| “Find the official MangoWC docs and explain how blur works” | Requires Codex. Only this request goes to Codex with web search enabled for this answer. |

Wikipedia and news queries go directly to those services and stay out of AI chat history. Ordinary Codex replies have web search disabled. The Codex research request excludes earlier chat, files and screenshots.

### Browser research with sources

In **Hybrid** with local speech recognition, choose an answering model and try **“Research Mango window management in the browser”**. To separate the search terms from your question, say “On the agent desktop search the web for Mango documentation and find out how to switch windows”.

Browser research needs Chromium, Brave or Chrome, AT-SPI access to browser controls, and `curl` and `xmllint` from the Void packages `curl` and `libxml2`.

1. Approve the search on the [temporary agent desktop](#temporary-agent-desktop). DuckDuckGo receives the query. If Brave needs setup or DuckDuckGo asks you to verify you’re human, say “Show the agent desktop” and follow the prompts in the browser. Repeat the search command if Voice has already stopped searching.
2. Voice reads up to two public HTTPS pages from different sites using `curl` and `xmllint`. It reads static HTML without JavaScript, cookies or redirects. Pages that require them may yield no results.
3. Review the excerpts and links before sending them to your selected model. Say “Show last answer” to inspect the numbered sources. “Cancel all answers” stops a pending search along with other pending answers.

### Combining actions

**Known sequences work locally**, even with AI off. Say the whole sequence in one turn. If prompted, check the numbered steps and choose **Run actions**.

1. “Go to workspace three, open the browser and lower the volume” performs three actions in sequence.
2. “Open the browser on workspace eight and search for MangoWC documentation” requests one new browser window with Google results on workspace 8.
3. “Open the browser on workspace eight, terminal on nine and take me back” opens both apps and returns to the original workspace.
4. “Open the editor, terminal and Python documentation on workspace nine” gives Voice four local actions. It switches to workspace 9 first, then opens the editor, terminal and a browser window with search results there.

You can name the workspace first. “On workspace eight, open a browser and search for MangoWC documentation” does the same thing as the second example. One “open” can cover several apps. If you have Brave installed, try “Please, open a terminal and Brave”.

Each plan supports **up to five steps**. Switching workspaces and launching an app use one step each. You can combine workspace changes, focus, overview, app launches, volume, brightness and playback. A browser or workspace step can also lead into a search. Voice only runs a local sequence if it understands every part. If an app fails to open during execution, completed steps stay in effect.

**For a broader goal**, choose a model under **Settings → AI for answers and plans** in **Private** or **Hybrid**. During a conversation, try “Set up my workspace for development. Open the editor, terminal and Python documentation and arrange everything on workspace nine.” With [Confirmations](#confirmations) on, check that **Workspace 9** appears first in the plan. With them off, Voice shares the request and runs the validated plan without either review.

1. **Review what the model will receive.** Check the request, available actions, apps, windows and search terms. Select **Show full request** to see the exact data and the planning instructions. If prompted, approve sending them. If you selected Codex, this uses Codex tokens.
2. **Review the proposed steps separately.** The model can only choose from the listed actions. It cannot run arbitrary shell commands. Voice takes search terms from your request, so expect search results for “Python documentation”. Mango arranges the windows using its current layout. Choose **Run actions**, or use voice approval below when offered.

If the model drops a required step or suggests an unavailable action, Voice rejects the entire plan. Try naming specific apps or using a local sequence from the examples above.

For launches on a specific workspace, start with one active workspace on the monitor. Voice checks for a new focused window there. An app that reuses a window elsewhere may stop the plan. The browser needs `--new-window` support.

Saying “Open terminal, open terminal” in one breath counts as one launch. To request two, say “Open terminal and then open terminal”.

**To approve a plan by voice when available**, enable the plan or search prompt and choose **Settings → Confirmations → How to confirm → Button or voice**. This includes Google, GitHub and YouTube searches, even on a specific workspace. Check the steps, destination and query in the dialog. When the microphone appears, say “Yes, confirm” within 10 seconds. Any other reply, silence or **Esc** cancels the whole plan. The browser receives the query only after approval. Other links, weather and speed tests still require manual approval.

### Personal routines

Give a short phrase a meaning in `~/.config/omvoid/voice-routines.json`, next to `voice.json`. This example creates the file only if it does not exist. If you already have one, merge the entries into its JSON object. Change `~/src/omvoid` to your project folder.

```bash
(
  set -o noclobber
  dir="${OMVOID_VOICE_HOME:-${XDG_CONFIG_HOME:-$HOME/.config}/omvoid}"
  mkdir -p "$dir" && cat > "$dir/voice-routines.json" <<'JSON'
{
  "Start my workday": ["Workspace three", "Open editor", "Open terminal"],
  "fox": {"app": "firefox"},
  "System overview": {"status": ["How much RAM is free?", "How much disk space is free?"]},
  "Back to OMVOID": {"project": "~/src/omvoid", "prompt": "Check the project for changes"}
}
JSON
)
```

Say a name as a complete phrase in **Private** or **Hybrid** with local recognition. **What can I say?** lists your phrases first. Voice reloads changes automatically. Test with `omvoid-voice test "Start my workday"` to preview the plan.

Choose unique phrases without a question mark, a negation or the word “if”. Avoid names that match built-in commands. If two names match after Voice normalizes case and punctuation, Voice ignores the entire file.

- A list contains **one to five** built-in commands in the input language. Use workspaces, focus, overview, built-in app launches, volume, brightness, play, pause, next track or previous track. By default even a single step prompts for approval. Shell commands, nested routines and unrecognized steps invalidate the plan.
- `status` combines up to five [local readings](#timers-and-local-answers). The values are read afresh each time. For example, combine available memory and free disk space. Timers are outside this group.
- `app` gives an application a spoken name. With Firefox installed, try “Open fox”, then “Switch to fox”. Use the exact name your recognizer keeps hearing as the key. An alias alone does nothing. Voice leaves dictated text untouched and still requires a unique match.
- `project` opens a [project agent](#project-agent). Select Hybrid with Codex CLI or Claude CLI. Use an absolute path or `~/…`. With confirmations on, each invocation asks for permissions. Omit `prompt` to open the project and wait for your next request.

[↑ Contents](#contents)

## Dictation and editing

**For direct insertion**, click an empty field or place the caret with no text selected. To choose a destination later, [start a draft](#write-a-draft-first). In **Private** or **Hybrid**, say one of the phrases below. Use a scratch document for your first test.

| Goal | What to say or press | Result |
| --- | --- | --- |
| Type one phrase | “Type hello world” or “Insert text good morning” | Inserts the words after the command. |
| Separate the command from the text | “Type”, wait for **Say the text**, then say “Good morning” | The next phrase is the text. |
| Dictate a paragraph | “Begin dictation”, dictate several phrases, then “Finish dictation” | Voice collects a draft locally and inserts it once. |
| Copy the words for later | “Copy to clipboard hello world” | Replaces the regular clipboard. Paste it yourself. |
| Keep the next phrase out of chat | **Ctrl+Super+V** while idle, then dictate | Copies one phrase to the clipboard without sending it to the answering model. Available even in Chat only. |
| Dictate once without a command prefix | **Screen, projects and apps → Dictate into the focused field**, or `omvoid-voice type` | Captures one phrase literally, including words that sound like commands. |

**Hold to dictate.** With local recognition and no active session, focus a field, hold **Super+F8**, wait for **Listening**, then speak. Pauses are fine. Release F8 within 30 seconds or Voice discards the recording. Keep the same field focused. Voice inserts the text literally, never presses Enter and still follows your [terminal confirmation setting](#brave-codex-desktop-and-alacritty).

**A sample note.** In a multiline editor, say “Begin dictation”. Wait for the panel. Say “Call Anna tomorrow”, pause, say “New paragraph”, then “Bring the notes” and “Finish dictation”. The editor should receive two paragraphs in a single insertion. The recognizer can supply its own punctuation.

| Say as a separate phrase | During long dictation | In an ordinary conversation |
| --- | --- | --- |
| “New line” | Add a line break. | Request a line break in an accessible multiline field. |
| “New paragraph” | Add a blank line. | Use this inside a draft. |
| “Delete the last word” | Remove the last word of the draft. | Delete the word before the caret. |
| “Replace tomorrow with today” | Replace the last matching word or phrase in the draft. | Use while dictating a draft. |
| “Delete the last sentence” | Remove the final sentence or line from the draft. | Use while dictating a draft. |
| “Cancel dictation” | Discard the draft and resume listening. | Use this inside a draft. |
| “Select all” or “Paste from clipboard” | Recorded literally. | Apply the operation to the accessible field. |

During dictation, “Open terminal” is text. “Stop listening” discards the unfinished text and ends the session. For direct dictation, the idle timeout finishes a nonempty draft and inserts it. Each insertion is limited to 4,096 characters. If dictation cannot start, Voice turns off the microphone so the next phrase cannot become a chat request. An insertion error after capture lets a continuous session resume.

### Write a draft first

Say **“Start a draft”** in a conversation. Dictate as usual, then say “Finish dictation”. Voice keeps the text in memory for this conversation, leaving your apps untouched. You can speak before choosing where the text belongs.

| Say | What happens |
| --- | --- |
| “Show draft” or “Discard draft” | Read the current draft or clear it. |
| “Shorten the draft”, “Fix the draft” or “Make the draft more formal” | Review the text before asking your selected model to edit it. |
| “Turn this into a task for Codex” | You can also say this while dictating. Review the draft before sharing it with your usual answering model. The model writes a task description. No project or Codex account is required, and no agent starts. |
| “Insert here” | Place the caret first. If prompted, review the text and confirm. Voice rechecks the target window. After pasting a single line in Brave, you can say “Press Enter” as your next phrase. |

After dictating some text in ordinary “Begin dictation” mode, you can finish with any draft editing command above, such as “Shorten the draft”. Voice keeps the draft in memory and skips insertion into the original field. Declining the model request preserves your original text. Say “Insert here” when ready.

### Brave, Codex Desktop and Alacritty

- **Brave** accepts one line in the address bar or a page field. If direct editing is unavailable, Voice uses Ctrl+V and replaces the regular clipboard. Clear the address bar first if you want to replace a URL.
- **Codex Desktop.** Click in the message box, say “Type”, then dictate a phrase. For longer messages use “Begin dictation”, “New paragraph” and “Finish dictation”. Voice pastes the entire draft with Ctrl+V and replaces the regular clipboard. Review and send the draft yourself.
- **Alacritty.** By default, Voice shows the text on the panel. After **Paste in terminal?** appears, say **“Yes, confirm”** within ten seconds. A different reply or silence cancels the paste. With [Confirmations](#confirmations) off, Voice pastes immediately. The shortcut uses Shift+Insert and the primary selection, so your regular clipboard stays intact. It inserts one line without Enter. Check the line yourself before running anything.
- **Other accessible fields** use AT-SPI. Voice checks the field and caret and verifies the inserted text. Editing commands such as deleting a word prompt for review by default. If the app lacks the needed interface, dictate to the clipboard.

Voice rechecks the Mango window before insertion. When an app exposes no accessibility tree, Voice cannot tell which field inside that window has focus or detect a password prompt. **Never dictate passwords, tokens or payment details.** A clipboard manager can keep copied text.

**To submit in Brave**, start a conversation, clear the address bar and say “Type Mango documentation”. Check the text, then say **“Press Enter”** as your very next phrase. Dictation never submits automatically. This single-use command expires 15 seconds after a successful one-line insertion. It does not apply to clipboard dictation, one-shot input, Codex Desktop or a terminal.

With confirmations on, Voice skips the extra question only when it can verify the originally empty native address bar and the exact text. For a page field or an app exposing only the browser window, check where Enter will go and say **“Yes, confirm”** if prompted. With confirmations off, “Press Enter” works immediately after the same checks. Changing the window or a detectable change of field cancels the action. Enter can send a message or submit a form.

With confirmations on, terminal paste and Enter prompts require local recognition and built-in speech support, independently of **How to confirm**. A server voice or voice plug-in cannot accept these spoken approvals. With confirmations off and local recognition, both actions can work even with an external voice. All target checks still apply.

### Selected text and replies

Select one passage of up to 4,096 characters in an editable field that supports AT-SPI. Choose an [answering model](#modes-and-ai-models), then try one of the following.

| Say | Result |
| --- | --- |
| “Correct the selected text” or “Shorten the selected text” | Fix mistakes or produce a shorter draft. |
| “Make the selected text more formal” | Change the tone. |
| “Translate the selected text into Spanish” | Choose English, Russian, German or Spanish. |
| “Turn the selected text into a task for an agent” | Draft instructions for later use. This does not start an agent. |

With confirmations on, review the selection before sending it to the model. Then compare the proposed replacement with the original and approve the change. With confirmations off, both steps happen automatically. Keep the same text selected in the same field throughout.

To reuse a completed answer, place the caret in a field with no selection and say **“Insert the last answer”**. Review the text before inserting it. The 4,096-character limit and the destination’s paste rules still apply. An ordinary reply can contain up to 900 characters and an agent reply up to 6,000. If the answer is too long to paste, ask the agent for a shorter version.

## Conversations

For open questions, [choose a provider](#modes-and-ai-models). To practice, ask “What is a workspace?” and then “Explain that in one sentence”. If a question is mistaken for a command, start with “Question” and continue in the same breath. A short pause in an unfinished question can add up to three seconds of waiting.

| Say | Effect |
| --- | --- |
| “Show last answer” | Open the last completed answer in a scrollable window. Useful for code or long links. |
| “Cancel answer” | Stop the current stream or cancel the newest pending question. Keep listening. |
| “Cancel all answers” | Cancel all pending answers. |
| “Forget context” | Cancel pending work, leave the project, close the temporary desktop and clear the session’s chat, draft, selected files and screenshot. |
| “Stop”, “Stop listening” or “Stop the agent” | End the conversation, stop the current reply and cancel queued answers. |

Say **“Stop listening”** or **“Stop”** on its own. Try the longer phrase if recognition misses the short one. It also ends the conversation during voice confirmation and discards an unfinished draft. To cancel while dictating, say “Cancel dictation”. To stop by voice during playback, enable [voice interruption](#pauses-interruptions-and-media) with headphones. Speakers also require **Interrupt on speakers** and verified echo cancellation. If the microphone is paused, press **Super+Alt+V**.

You can have three questions in progress and still issue commands. The panel shows the pending count. The first available reply starts first. A streaming reply finishes before the next one starts. Built-in Qwen, Ollama, compatible streaming services, Claude CLI and Gemini CLI can return partial answers. Codex CLI returns a finished answer. Code blocks and long URLs stay on screen.

Voice keeps a short in-memory history per provider for ordinary answers, separate from screen and project questions. A [project agent](#project-agent) resumes its own CLI conversation. Forgetting context in Voice cannot erase records kept by a CLI or service.

[↑ Contents](#contents)

## Screen, apps and projects

Open **Screen, projects and apps** while idle. With [Confirmations](#confirmations) on, the microphone pauses during review unless the dialog offers voice confirmation. Esc cancels a dialog. For conversation examples in this section, keep local speech recognition enabled.

### Ask about an image

1. Choose a provider and model that accept images. Built-in Qwen and the Gemini CLI integration in Voice do not accept screenshots.
2. Say “Look at my screen, what does this error mean?” If prompted, confirm the named recipient. Drag over only the error message. The selected region is the image that will be shared.
3. Say “About that screenshot, which button should I use?” to reuse the same image. If the screen changed, request a fresh selection.

With **Ask about the screen** or `omvoid-voice screen`, select the region first and then ask one question. A normal screenshot command invokes the desktop capture tool separately.

### Diagnose an error

1. Keep the affected window focused and ask **“What is this error?”** Voice checks the Mango window that had focus when you began speaking.
2. In a browser, Voice first tries to read the [visible page text](#browser-pages-and-tabs). Otherwise it uses `grim -T` to capture just that window. If single-window capture is unavailable, select a region. Images require a model with vision support. Review the text or picture before sharing it.
3. After the answer, ask “Why?” for an explanation based on the last question and answer. Voice does not send the picture again. To try a repair, say “Can you fix it?” to share the diagnosis with a [project agent](#project-agent). With confirmations on, check the text first. Edits on this turn require review even for a trusted project. With confirmations off, this handoff cannot write to the project.

### Work with the focused app

In **Control the active window**, say “List controls”. In a conversation, prefix the request with “In this window”. Try the following with an application that exposes AT-SPI controls. Use the label shown by the app, including its language.

| Example | What to expect |
| --- | --- |
| “In this window, list controls” | See numbered fields and buttons. |
| “In this window, find Save” or “In this window, read text” | Find a control by label or display visible text. |
| “In this window, click Save” | Press the labeled button. If labels repeat, use “In this window, click number 3”. |
| “In this window, fill Name with Anna” | Replace the entire contents of the field. |
| “Open Mousepad and type Hello” | Launch the app, then insert text in a new matching window with an accessible field. Reused windows are rejected. |
| “Use my computer to fill Name with Anna then click Save” | Run the operations in order. The limit is six steps. |

Explicit control sequences work locally. For less structured goals a local model can choose among exposed controls one step at a time. A successful click means the press was sent. Check the result in the app. For **Plan desktop actions**, see [Combining actions](#combining-actions). With confirmations on, Voice asks before each control action. For model-assisted plans it asks before sharing data and again before running the plan.

### App control and permissions

Start with **Super+Shift+V → Settings → Agent and permissions**. Use **Private** or **Hybrid** with local speech recognition. Choose **AI for tasks and answers**. This changes the model for ordinary questions too. Choose a model that can follow structured instructions. An external provider may charge for each step. For multi-step tasks try Codex in Hybrid or a capable local model. Qwen3 0.6B is limited to text and can choose the wrong action even for a short request. For predictable results use a [direct command](#work-with-the-focused-app) when you know the button name.

| Setting | Default and effect |
| --- | --- |
| **[Confirmations](#confirmations)** (`confirmations`) | The same master switch and individual action settings as in **Settings**. |
| **App control** (`desktop_agent`) | Enabled by default (`ask`). Choose **Off** to block agent tasks in apps. Direct [local commands](#work-with-the-focused-app) and [project permissions](#project-agent) are separate. |
| **Project access** (`project_access`) | Appears when **Choose access when opening** is off in Hybrid with local recognition and Codex or Claude CLI. **Read only** (`read`) is the default. Choose **Edits through Voice** (`edit`) to allow validated replacements. See [Project agent](#project-agent). |
| **Where to work** (`agent_desktop`) | **Agent desktop in a separate window** (`private`). Choose **Window focused when you start speaking** (`window`) to make “Agent, on my computer…” target that window. Naming a specific destination overrides this default. |
| **Browser with a separate profile** (`agent_browser`) | On. Turn it off to prevent the app agent from opening websites or searching in its browser. |
| **Show progress** (`agent_progress`) | On. Shows the current step on the Voice panel. Switch it off to see a general activity indicator instead of the step number. |

### Give the agent a task

Start a conversation with **Super+Alt+V**. Say “Agent”, the destination and the goal **in one phrase**. “Agent” alone opens the [project workflow](#project-agent) when available.

The destination you name takes priority over an open project. “Agent, please, in the browser find the Python documentation” goes to the browser agent even during a project conversation. If the agent browser is disabled, Voice points you to the permission setting and keeps the request out of the project.

Say “Agent, open the calculator on your desktop” or “Agent, on your desktop open the calculator”. With **Where to work** set to **Agent desktop in a separate window**, “Agent, open the calculator” is enough. Voice launches the app and checks the new window in Mango locally without a model or folder picker. This also works for the terminal and file manager. Adding a goal, such as multiplying two numbers, asks the selected model to choose the steps.

| Try saying | Where the agent can work |
| --- | --- |
| “Agent, in this window, find the font size setting.” | The window focused at the start of the phrase. Keep it focused. Voice can read accessible labels, press a named button or replace a field. |
| “Agent, on your desktop, open the calculator and work out 27 times 6.” | A [temporary desktop](#temporary-agent-desktop). The agent can list and focus its windows, launch the calculator, file manager or terminal, and inspect the result. |
| “Agent, in the browser, open docs.python.org and find the tutorial.” | A [separate browser](#agent-browser). The agent can follow links and return to pages it visited during this task. |

1. **Check the goal, destination and model.** The model can receive your goal and later observations, including window titles, visible text, control labels and recent steps. The model can receive updated text after each step without another preview. Close sensitive material first. The temporary desktop runs apps under your user account.
2. **Check each proposed change.** With confirmations on, check each app launch, button press, field replacement, screenshot or URL. **Esc** declines the request. With confirmations off, the agent proceeds without a preview. A field takes one line of up to 500 characters. Check the result in the app.
3. **Follow progress or stop.** Voice allows up to eight model turns including clarifications and the final reply. It stops on an invalid action or a repeated step with unchanged state. Only one app or project task runs at a time. If the agent asks a question, answer with your next phrase within 30 seconds or say “Skip question”.

Say **“Task status”** for an update or **“Cancel agent task”** to stop the task and keep listening. **“Stop listening”** or **Super+Alt+V** ends Voice and closes the temporary desktop. Canceling cannot undo earlier actions.

If you change windows during recognition, repeat the action in the intended window. Before replacing text, the agent checks accessible fields of up to 4,096 characters locally. Even a single changed character cancels the stale action. The list of controls sent to the model excludes field values.

**To check a button press**, say “Agent, in this window, press Apply and read the result” or “Agent, in the current window, could you click on the Apply button and tell me what changed?” Use the label shown in the app. If exactly one accessible button matches, Voice applies your confirmation setting and presses it once without calling the model. If one short new line appears, Voice reads it. Otherwise it reports that it could not verify the result. With external speech synthesis, the line stays on the panel.

**Change a task while it runs.** You can speak while Voice waits for the model to decide the next step in an app or browser. For project files, use the separate [project agent commands](#project-agent).

| Say | What happens |
| --- | --- |
| “Only the official site” | Voice adds the constraint to the goal and asks for a fresh step. The model judges which site is official. |
| “No, press the Apply button” | Voice replaces the goal in the same app. Earlier actions stay in effect. |
| “Hold on” or “No, don't click” | Voice cancels the pending reply and keeps the task on pause. |
| “Wait, let me show you” | Voice shows the temporary desktop and hands control to you. Stay on the same site in the same browser tab. In your own focused window this phrase pauses the task. |
| “Continue” | Voice reads the window or page again and resumes from its current state. |

If a confirmation dialog is already open, press **Esc** to dismiss it. A pause takes effect once Voice recognizes your words. When a model reply arrives, Voice checks the window, list of windows or page against the earlier observation. If the contents changed, Voice discards the reply and asks for a fresh step once. A second consecutive change or a different target window stops the task. The extra request counts toward the eight turns.

**Continue after an answer.** Ask “What changed here?” or “How does that work?” in the same window. To refer to the task explicitly, start with “About this task”, for example “About this task, give me just the differences between the options.” You can correct the request with “I meant the other option.” A follow-up lets Voice read the window. Give a separate command to press a button or fill a field.

For two minutes, Voice can share up to three question and answer pairs with the model, up to 320 characters per message. It keeps the original topic and the two most recent pairs in a longer conversation. This history excludes screenshots. An unrelated command clears the link to the previous task.

**How Codex connects.** With Codex selected in Hybrid mode, the first model request in an app starts `codex app-server`. Each step gets a separate temporary chat. Voice sends an approved screenshot only for that step and removes the temporary file after the request. The server closes after two idle minutes. Voice uses `codex exec` for explicit API keys or a CLI incompatibility detected before sending the prompt. It does not resend a prompt after a connection failure. No service installation or settings changes are required.

### Screenshots and gestures

**Close private material before starting.** A screenshot can reveal private text even when Voice skips a field. For a question like “Agent, in this window, what color is the circle in the picture?”, a model with image support can receive the window screenshot in the first request. The screenshot confirmation setting applies. Voice checks the image locally before answering. If only the pixels changed, it can send a fresh screenshot once under the same confirmation setting. That extra request counts toward your model usage.

Voice uses `grim -T` for focused window screenshots. The model can also ask for a screenshot when labels are insufficient. Built-in Qwen and Gemini CLI only get text. Voice can read accessible switch and tab states without an image. In the agent browser it can also recognize up to 12 visible labels, including icon buttons and diagrams. Some apps and sites omit these labels.

For gestures, leave **one window** open on the temporary desktop. Voice brings that desktop into view before capture. Keep it visible. The preview covers that whole desktop. After a screenshot, the model can propose a click, drag, scroll, **Tab**, **Escape** or an arrow key. With confirmations on, the cyan ring marks the click or the start of a drag. A yellow ring marks the destination. Check each preview. With confirmations off, no gesture preview appears. If the window, image or position changes, Voice refuses the gesture. These controls use the temporary Mango session only. Keyboard actions need `xkbcli`.

### Agent browser

The app agent launches Chromium, Brave or Chrome with a temporary profile and a private control pipe. This browser starts without your everyday tabs or saved logins. If Brave asks for setup, Voice shows the agent desktop. Complete setup in Brave. If the Voice dialog is open, return to it and approve the pending URL. With confirmations off, repeat the request after setup. The profile lasts until you close the agent desktop or stop Voice.

**The agent uses Brave Search by default.** It opens a regular window with its own temporary profile. Say “Agent, in the browser, find Python documentation”, then “Show links” and choose a result by number. To use Google explicitly, say “Agent, in the browser, search Google for Python documentation”. The separate [“Research … in the browser” command](#browser-research-with-sources) uses DuckDuckGo to collect sources.

**To get an answer from a page**, say “Agent, in the browser, find the command for creating a virtual environment on Linux in the Python docs.” After the answer, try **“What if I use Windows?”**, then **“And what about macOS?”** Voice reads the page again for each follow-up. Continue within two minutes using the same agent tab and URL. If you switch to your personal browser, repeat the full task with “Agent, in the browser”. A simple query such as “Agent, in the browser, find Python and Go” opens search results for both terms together.

**To choose another result**, try “Show links” → “The second one” → “No, try the first one” → “Put it back”. If the list changes, ask for the links again. You can also say “Agent, open the second link” or “Follow the link called Getting started”. For a named link, exactly one label must match.

After following a link, “Try the previous one” and “Open the next link” choose adjacent results from the original list. Voice handles these choices locally. **“Put it back”** returns to the page you just left if its address matches the previous entry in that tab’s history. Say “Go back” for ordinary browser history.

If the search engine asks for verification, Voice shows the window and hands control to you. Complete the check in the same tab, wait for the results and say “Continue”, then “Show links”. Say “Hide the agent desktop” to keep its tabs and cookies for the rest of the conversation. Closing the desktop starts a fresh profile next time, so you may have to verify again.

**Even in Private mode, the browser contacts websites.** With confirmations off, the agent can search and follow public links without showing you the addresses first. Voice accepts public HTTPS names and rejects local names, literal IP addresses, embedded credentials and nonstandard ports. The address check does not verify where a domain resolves.

The reader collects up to 4,000 characters and 15 links from the visible part of the page. The model receives link labels, page addresses and an excerpt of up to 2,600 characters, or up to 600 with built-in Qwen. It can scroll up or down. Keep passwords, payments and private accounts out of the task. Say **“Show last answer”** to see the addresses visited. To review excerpts before sending them, turn on confirmations and choose [browser research with sources](#browser-research-with-sources).

**Start with “Agent, open the browser”**, then say “Find Python documentation”. After opening or reading a page you have two minutes to follow up without saying “Agent”. If your personal browser is focused, explicitly say “Agent, in the browser…” to target the separate profile.

| Say | What happens |
| --- | --- |
| “Show links” → “Open the second link in a new tab” | Numbers refer to links visible on the current page. |
| “Show tabs” → “Go to the previous tab” | Switch between tabs opened by the agent. |
| “Go back” or “Go forward” | Navigate through the current tab’s history. |
| “Find installation on the page” | Scroll to the matching text. Use the wording on the page. |
| “Show controls” → “Fill Name with Anna” → “Select London in City” → “Click button Show” | Use exact labels of available controls. These actions require explicit spoken commands. Filling replaces the value. |
| “Compare these pages” | The selected model compares excerpts from the last two or three pages with text. Check the source links in the reply. |
| “Download the first link” | Save a direct HTTPS file link under a unique name in `~/Downloads/` and report its path and size. Up to 16 MiB, without cookies or redirects. |

Voice skips password fields and form submission buttons. An ordinary button can still change website data. Enable confirmations if you want to check each action. For manual steps say “Give me control”. Wait for the handoff message. After signing in, return to the original site in the same tab and say “I’m done, continue”. Voice checks the page again. Make sure the text on screen is appropriate to share with the selected model.

### Browser pages and tabs

Focus Brave, Firefox, Chromium or Chrome. These commands use the browser’s AT-SPI interface. If the page is unavailable, try the [agent desktop](#temporary-agent-desktop) or [select a screen region](#ask-about-an-image).

| Say | What happens |
| --- | --- |
| “Read this page” | Get up to 900 characters of visible text locally. Enable spoken replies to hear it. |
| “Show links”, then “Open link number three” | See numbered links in the current view. Check the HTTP or HTTPS address before approving. “Open the first link” works too. |
| “Next tab”, “Previous tab” or “Tab number two” | Switch between accessible tabs in this window. |
| “Explain this page” or “About this page, what changed?” | Review the visible excerpt before sharing it and your question with the selected model. |

Scroll to the relevant passage first. Voice skips form controls and editable fields. Check the preview for personal information in ordinary text.

### Temporary agent desktop

Press **Super+Alt+V** in **Private** or **Hybrid** mode. The agent desktop appears as **a separate window running its own Mango session** alongside your regular windows. It has no separate workspace number in Waybar. It lives for the conversation and works independently of the [project agent](#project-agent). In **One command or question**, asking to open an app there gives you instructions for starting a conversation.

1. Say “Agent, open the calculator on your desktop”. Voice shows the desktop window, waits for the calculator and reports its title. For an app that stays open after the conversation, use a regular workspace by saying “Open the calculator”.
2. Ask “Where is the agent desktop?” to check whether it is visible, hidden or closed without starting a session. “Hide the agent desktop” minimizes the window and leaves its apps running. “Show the agent desktop” or “Agent, show your desktop” restores the window or creates a new desktop if needed.
3. Say “On the agent desktop, open the browser”. An explicit app launch also restores a hidden desktop. Background research can run with the window minimized. If Brave displays a first-run prompt, complete setup in that window.
4. Say “On the agent desktop, search the web for MangoWC documentation”. Check the destination, wait for the page to load, then try “On the agent desktop, show links”. Say “Agent, in the browser show links” to explicitly select the separate profile.
5. “Close the agent desktop” closes its apps and deletes the temporary profile. **This also happens when the session ends or you say “Forget context” or “Start over”.** Save anything you need outside the temporary profile first.

Closing the desktop window by hand keeps the conversation going. Say “Agent, open the browser” right away to start a new desktop with a fresh profile. To keep your tabs, say “Hide the agent desktop”.

The browser uses a fresh Chromium, Brave or Chrome profile. You can also open the calculator, files or a terminal and use supported page and window controls. Voice does not pass arbitrary keystrokes or shell commands to this desktop. **This provides no security sandbox.** Apps run as your user and websites receive network requests as usual.

**Background work.** “Hide the agent desktop” only minimizes its window. “Work in the background” turns off the microphone and spoken replies while keeping the task and desktop alive. An idle timeout also switches to the background when a job is pending or the agent desktop is open. After the work finishes, Voice waits for at least two minutes, or your idle timeout if longer. When this period ends, the temporary desktop and its apps close.

- Press **Super+Alt+V** or choose **Resume conversation** in the Voice menu. The agent icon in Waybar means the microphone is off. Choose **Stop listening** in the menu to end the session immediately.
- “Show me what you are doing” restores an existing desktop. “Task status” covers research and pending answers. “Show last answer” retrieves the model reply after a background task.
- “Cancel agent task” stops the latest agent or research job. “Cancel the last task” also works for ordinary replies. “Cancel tasks” stops the entire queue. Cancellation cannot undo actions already taken.

### Ask about a project or edit it

Use this workflow with [Confirmations](#confirmations) on to review which files reach the model. If a [project agent](#project-agent) is active, say “Leave project” first. Start with a small project subfolder and a clean Git working tree so the resulting changes are easy to inspect.

| Say in a conversation | What happens |
| --- | --- |
| “Look at my project, how does it start?” | Choose a folder. Voice sends the question with selected files. |
| “About the project, where are the tests?” | Reuse the previous file contents. |
| “Review the project again, what changed?” | Re-select files from the same folder using their current contents. |
| “Edit the project, correct the heading in the README” | With confirmations on, review the files and diff, then choose **Apply changes**. With them off, Voice applies validated edits automatically. Refresh the selection after a write. |

In a conversation, first ask about a project before requesting an edit in the same session. With the one-shot **Ask about a project** and **Propose code changes** entries, speak the request first, then choose a folder. **Propose code changes** and `omvoid-voice code` can also write automatically with confirmations off. The [project agent](#project-agent) access setting applies only to the project agent.

Voice uses ripgrep, honors ignore rules and skips hidden paths, links, build outputs and common secret filenames. **Check the folder before sharing it.** A normal source file may contain credentials.

If more than six files qualify, Voice first sends a list of names for the model to choose from. Pick a smaller folder if the index exceeds 1,000 names or 50,000 bytes. The final selection is at most six text files totaling 96,000 bytes. The provider may have a smaller limit.

Edits must match the original source. New files can be proposed in existing folders. Voice checks supported Python, JSON and Bash syntax and rejects stale edits. It does not run generated programs or commit changes. Writes are atomic per file. A later error can leave earlier edits applied.

### Project agent

Use **Hybrid**, local speech recognition and a [signed-in Codex CLI or Claude CLI](#choose-a-provider). Requests count toward your account limits and the CLI may keep its own history.

**Before choosing a folder**, check what you are comfortable sharing with the service. Even with read-only access, the agent picks files without a Voice preview. The previous section’s filters for hidden and ignored files do not apply. To review the exact selection first, turn on confirmations and [ask about selected files](#ask-about-a-project-or-edit-it). If you enable an external voice, the speech server or plug-in also receives the text to be spoken.

1. Say “Agent” to choose a project before sending a task. You can also start with “Agent, how does this project start?” When Voice is idle, choose **Screen, projects and apps → Work with an agent** or run `omvoid-voice agent`. To use the current directory, run `omvoid-voice agent .` inside the project.
2. Choose a project folder. Voice rejects your entire home folder and `/`. With **Confirmations → When to ask → Projects and files → Choose access when opening** on, check the path and open the **Read only** drop-down above the buttons. Choose an access level from the table below and click **Work with an agent**. With that prompt off, Voice uses [Project access](#app-control-and-permissions) without a dialog. This applies to voice, personal routines and `omvoid-voice agent [folder]`.
3. Try “Agent, where are the tests?” and then “Now explain how to run them”. Voice resumes the same CLI conversation. Ordinary follow-up questions go to the agent while the project is active. Known desktop commands still work locally.

The permissions below govern project files. For an app task, use [Settings → Agent and permissions](#app-control-and-permissions) and [name a destination](#give-the-agent-a-task). For Skydive, say [“Open Freefall”](#freefall-and-skydive).

| Access when prompted | What it permits |
| --- | --- |
| **Read only** (`read`, default) | Inspect the project without changing files. Start here to understand the code. |
| **Confirm changes** (`ask`) | The agent reads files and proposes edits. Voice builds a diff and writes only after **Apply changes**. A change to the source during review invalidates the proposal. |
| **Trust this project for this conversation** (`workspace`) | Allow direct edits without a Voice diff prompt. Use it only if you trust the project and are ready for changes. |

Codex can run commands with the selected file permissions. Try “Check the Git status” or “Run the tests”. Tests that create files may need `workspace`. Even then, Codex commands have no network access and web search is disabled. Install dependencies in advance. Claude gets file search and reading tools, plus editing tools in `workspace`. Voice gives Claude no shell.

When **Choose access when opening** is off, set **Settings → Agent and permissions → Project access** in advance. **Read only** (`read`) is the default. **Edits through Voice** (`edit`) allows the agent to propose replacements for validation. The CLI keeps read-only access in both cases. To give the CLI direct write access, enable the access prompt and explicitly trust the project when opening it.

**Apply file changes** controls whether you review a diff before Voice writes files. If you skip this prompt, Voice applies validated replacements immediately wherever edits are allowed. **Read only** still prevents edits.

In `ask` and `edit` modes, each proposal can contain up to 12 replacements and the diff must fit within 24,000 bytes. For a larger task, ask the agent to change one function or file at a time.

When the panel says **Agent asks · reply now**, only your next phrase within **30 seconds** can answer the clarification. Say “Skip question” to pass. An ordinary desktop command still runs locally and ends the wait. If another reply replaces the question on the panel, the wait ends too. An answer cannot grant permissions. With confirmations on, edits proposed on that turn require review even with `workspace`. With confirmations off, a clarification cannot trigger an automatic write.

The panel shows the project and progress. One agent task runs at a time, with up to five minutes per CLI call. If listening times out, a pending task continues in the background. Ask “Task status” for an update. Say “Cancel agent task” to stop the task and keep the project open. **“Leave project”** ends agent work and releases the folder and permissions. To change either, start another project conversation. Stopping a task does not undo writes. [“Forget context” and “Stop”](#conversations) also end the agent session.

### Freefall and Skydive

Say **“Open Freefall”** or **“Switch to Skydive”** and confirm if prompted. Voice stops listening and opens Freefall or its installer. It does not pass along the conversation, files or screenshot.

Choose **Control the screen with Freefall** to open its own control bar. If you see **Install Freefall…**, the menu opens a terminal installer for Linux x86_64. It verifies the release archive, installs it for the current user and offers access to `ydotoold`. Reopen the Voice menu after installation. The Mango tray helper is used when available.

Freefall starts its own session from the bar. It uses its own account and settings. Changing the Voice provider or stopping the Voice microphone does not manage that session. End it in Freefall.

[↑ Contents](#contents)

## Speech and audio

For desktop commands, start with **Settings → Input language** and choose the
language you actually speak. Then open **Settings → Speech and voice → Speech
recognition** and select **By language**. Test a short command before changing
anything else. Saving speech settings from the menu or CLI stops the current
conversation. Start a new one after any downloads finish.

### Input language and reply language

| To change | Open | What changes |
| --- | --- | --- |
| What you speak | **Settings → Input language** | The menu, command vocabulary and fixed-language recognition. Choose English, Russian, German or Spanish. |
| What you hear | **Settings → Speech and voice → Reply language** | The language requested for answers and the set of voices. **Automatic** follows the input language. A fixed choice stays in place when you change input. |
| Who reads replies | **Settings → Speech and voice → Voice** | A Piper voice for the reply language. Turn **Read replies aloud** off for text only. |

For example, to speak English and hear Russian replies, set **Input language**
to **English**, **Reply language** to **Русский** and **Voice** to **Irina**.
Say “Switch to the next workspace” in English. To make replies follow your
commands again, select **Automatic** under **Reply language**.

### Choose a recognizer

| Menu choice | CLI profile | Approx. download | When to use it |
| --- | --- | ---: | --- |
| By language · [Canary 180M](https://huggingface.co/nvidia/canary-180m-flash) | `auto` | 154 MB | English, German or Spanish. The same download covers all three. Each session uses the selected language. |
| By language · [GigaAM v3](https://github.com/salute-developers/GigaAM) | `auto` | 170 MB | Russian commands and dictation with punctuation. |
| Whisper Tiny | `tiny` | 116 MB | Smallest download. Try it on a modest computer and check how well it hears short commands. |
| Parakeet v3 | `parakeet` | 488 MB | Detects the speech language phrase by phrase. Brief commands can be ambiguous. The command vocabulary still follows **Input language**. |

Sizes cover each recognizer alone. The menu also counts missing shared files.
**By language** and **Whisper Tiny** are remembered separately for each
language. Selecting an input language leaves Parakeet and restores that
language’s fixed choice. With English, German or Spanish selected, Voice
discards an entire transcript containing Cyrillic. If Voice asks you to
repeat English commands, check **Input language** and try **By language**.

To save English recognition with Russian replies, run these commands in a terminal.

```bash
omvoid-voice language en
omvoid-voice profile auto
omvoid-voice reply-language ru
omvoid-voice voice ru-irina
omvoid-voice setup
```

To try a single turn with English input and output, use
`omvoid-voice once --language en`. For a one-turn playback change with your
usual input language, use `omvoid-voice once --voice en-ryan`. These flags
leave saved preferences intact. If setup downloads a missing model, run the
one-turn command again. `omvoid-voice reply-language auto` restores matching
replies. `omvoid-voice language auto` follows the system locale, falling back
to English.

**Check the selected language.** Try “Workspace three” in English, «Рабочий стол три» in Russian, „Wechsle zur dritten Arbeitsfläche“ in German or «¿Puedes cambiar al escritorio número tres?» in Spanish. Each should switch to workspace 3. Select the corresponding input language before each test.

### Downloads, voices and disk space

Open **Settings → Local models** or run `omvoid-voice models`. Press **Enter**
on a model in the menu to read its description and see available actions.
**Selected** marks an active model. **Downloaded** means its files are
available. A size next to **Download** shows what is missing. **Download for
current settings** appears only when the current selection needs files.
The hardware recommendation considers input language, RAM and CPU count.
It leaves your current choices alone.

- **Silero VAD** finds speech in the microphone signal. It is required even for commands alone.
- **[Smart Turn 3.2](https://huggingface.co/pipecat-ai/smart-turn-v3)** estimates whether you have finished speaking. On x86_64 it adds about 43 MB with its dependencies.
- **Piper** reads replies. While Voice is idle, open **Piper → a voice → Listen to a sample**. Confirm the download if prompted. Sampling keeps your previous selection. **Choose this voice** enables local playback, replaces a server voice or plug-in and switches the reply language if necessary.
- **Qwen** generates text answers. Choosing it here replaces the selected AI provider. If you are already in **Hybrid**, that mode stays active.

| Reply language | Automatic Piper voice | Alternative |
| --- | --- | --- |
| English | `en-lessac` | `en-ryan` |
| Russian | `ru-irina` | `ru-dmitri` |
| German | `de-thorsten` | `de-kerstin` |
| Spanish | `es-davefx` | `es-carlfm` |

For a saved CLI choice, set the matching reply language before running
`omvoid-voice voice en-ryan`. Use `omvoid-voice voice off` for silence,
`omvoid-voice voice on` to resume playback and `omvoid-voice voice auto` to return to the default
Piper voice. After changing models in the CLI, run `omvoid-voice setup` to
fetch missing files.

Switching models keeps existing downloads under `~/.local/share/omvoid-voice/`
by default. To recover space, stop Voice, open **Settings → Local models →
Disk usage** and pick an unused model. With confirmations off the model is removed immediately. Active
models and shared files are protected. Disk usage measures unpacked files
and can differ from the download size.

### Pauses, interruptions and media

Open **Settings → Speech and voice**. Each CLI switch below accepts `on` or
`off` after its name, for example `omvoid-voice duck on`.

| Setting | CLI switch | When to enable it |
| --- | --- | --- |
| Read replies aloud | `voice` | On by default. Turn it off when others can hear your speakers. |
| Smart pauses | `smart-turn` | Try this if Voice cuts you off mid-sentence. It can wait about 0.6 seconds longer for an unfinished phrase. Run `omvoid-voice setup` after enabling it in the CLI. |
| Interrupt replies by voice | `interrupt` | On by default for continuous conversations. Start speaking during a reply if PipeWire recognizes a headset or headphones and a physical microphone. |
| Interrupt on speakers | `speaker-interrupt` | Experimental, off by default. Enable voice interruption first. Use only when echo cancellation works reliably. |
| Lower media volume while listening | `duck` | Off by default. Lowers active music, movie, video and game streams by about 12 dB during a session. Voice restores levels afterwards and respects manual volume changes. |

Ordinary pauses work without Smart Turn. Voice waits a little longer after an unfinished phrase such as “Open the browser and…”. It can start transcribing locally
during a pause and discard that draft if speech resumes. Only the finished
phrase can trigger an action. Server recognition hides the local recognizer
and smart pause controls and disables capture during playback.

While listening during playback, Voice checks the transcript before stopping the audio.
An empty transcript or detected echo lets playback continue. A new phrase interrupts
after a short recognition delay. Echo detection can make mistakes. Press
**Super+Alt+V** to end the conversation immediately.

Interruption and media volume control use `pactl` with local PipeWire.
Speaker interruption also needs `pw-cli`, `pw-dump`, `setpriv` and PipeWire’s
WebRTC echo cancellation module. If Voice cannot verify the microphone and
output route, it pauses capture during playback. Single-turn tasks do this
as well.

Check **Settings → Speech and voice** for the PipeWire WebRTC status. **Echo cancellation installed** means the required components are present. **Echo cancellation active** means the filter is running in this session. The corresponding fields in `omvoid-voice doctor` are `webrtc_aec` and `aec_active`.

### Microphone and timing

**Test with recordings.** From the repository root, run `python3 -IB default/voice/tests/replay.py commands.tsv` with models already downloaded. The script leaves the microphone off, runs no commands and calls no external AI. In a headerless file, separate the language, WAV path (mono PCM16 at 16 kHz, up to 30 seconds) and expected result with tabs. For example, use `en`, `terminal.wav` and `launch.terminal`. To test echo, use `echo` and add the text Voice is speaking in a fourth column. Timing covers recognition and routing of a completed recording, excluding end-of-speech detection.

If Voice stops while you type, open **Settings → Speech and voice → Stop after silence**. Typing does not reset the timer. Choose 30 or 45 seconds, or 1, 2, 5 or 10 minutes. **Until stopped** keeps the microphone open during silence. Say “Stop” or press **Super+Alt+V** to end the conversation. With this option, one-shot requests still wait up to 45 seconds for speech.

Voice uses the default PipeWire input. To select a specific microphone,
run `pactl list short sources` and copy its source name from the second
column. Avoid entries ending in `.monitor`, which capture playback. Stop
Voice and edit the relevant keys in `~/.config/omvoid/voice.json`. Preserve
your other settings and use valid JSON. Restart Voice to apply the changes.

| Key | Default | Adjustment |
| --- | --- | --- |
| `microphone` | `""` | Use a quoted source name or restore the empty string for the system default. |
| `silence_ms` | `550` | Pause threshold in milliseconds, 250–2000. Try `800` if you often pause between words. |
| `idle_timeout` | `45` | Allow 5–600 seconds of silence. Set to `0` to disable the timer in conversations. |
| `speed` | `1.0` | Piper speech rate, 0.5–2.0. Try `0.9` for slower playback. |

[↑ Contents](#contents)

## Modes and AI models

Use **Settings → Mode** to switch modes while keeping your provider. If the mode needs a provider and none is configured, Voice offers compatible choices. Use **Settings → AI for answers and plans** to change the provider. Restart the conversation after changing these settings.

### What happens to a phrase?

| Mode | How Voice handles ordinary speech |
| --- | --- |
| **Private** (`local`, default) | Commands and system questions stay on this computer. Only local models can answer other questions. [Switching from an external provider](#keys-and-returning-to-local-use) activates Qwen if installed. |
| **Hybrid** (`hybrid`) | Voice handles known commands and system readings locally. Other recognized questions go directly to the selected provider, local or external, with **Command suggestions from Qwen** on or off. |
| **Chat only** (`cloud`) | Ordinary speech goes to the external provider as chat. Saying “Open the browser” can send those words to the provider. It will not open the browser. Stop and cancel still work. Explicit typing, window control and project edits are blocked in the conversation. |

With **Hybrid** and **Codex**, “Open the browser” starts the browser locally. “How do I open the browser?” goes to Codex and uses tokens, just like a programming question. For an unusual question, say “Question, explain how a window manager works” in one breath. Voice checks the first words in your input language. A question mark alone is insufficient. Recognition errors can change where text goes.

**Private keeps AI answers and [desktop plans](#combining-actions) local.** Searching the web still contacts a website. A speech server or third-party voice plug-in can also transmit data independently. To keep speech and answers on the computer, use offline recognition, Piper and either **Off** or built-in Qwen. Check the behavior of any local server you run.

### Built-in Qwen

| Model | Download on x86_64 | When to choose it |
| --- | --- | --- |
| **[Qwen3 0.6B](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF)** | About 421 MB including the CPU runtime | Start here for quick definitions and simple questions. Check its answers. It can produce invalid plans and code edits even for small tasks. |
| **[Qwen3 4B](https://huggingface.co/unsloth/Qwen3-4B-GGUF)** | About 2.50 GB of weights plus the same runtime if missing | Try it for more demanding text questions. Expect more memory use and a longer wait on CPU. Setup recommends it from 8 GiB of total RAM and four available logical CPUs. |

These are download sizes. Actual memory use also includes the speech models, the conversation and your other apps. If the desktop slows down, try 0.6B or disable AI answers and command suggestions. Both models use CPU-only [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13368) with Q4_K_M weights, a 4,096-token context, a 3,600-byte input budget including instructions and up to 128 generated tokens per answer. For large files or long replies, choose a suitable server model. For screenshots, choose an image-capable model. Built-in Qwen and Gemini CLI accept text only.

To try the small model without a microphone, run the following commands after initial speech setup.

```bash
omvoid-voice brain builtin
omvoid-voice setup
omvoid-voice ask "Explain a virtual desktop in one sentence"
```

Check for a concrete explanation. In Mango, a workspace groups windows so you can switch between groups on the same monitor. If the model talks about online collaboration instead, the model answered poorly even though speech recognition was never involved.

To switch, run `omvoid-voice brain builtin 4b` followed by `omvoid-voice setup`. Both models can remain installed and share the runtime. Voice normally keeps one model loaded for the session over a private Unix socket. Older installations can run once per request until setup upgrades the runtime.

<a name="local-intent-model"></a>

### Command suggestions from Qwen

With local recognition in Private or Hybrid, enable **Settings → Advanced → Command suggestions from Qwen** to try more flexible commands. After checking known commands and [requests for a plan](#combining-actions), Voice can ask local Qwen to suggest one action for an unclear command. With [Confirmations](#confirmations) off, a valid suggestion runs immediately. This setting affects only suggestions for unclear commands. **AI for answers and plans → Off** disables AI answers and model-assisted plans while leaving these suggestions available.

Try these examples in **Hybrid** with **Codex** selected and confirmations on.

| Phrase | Suggestions off | Suggestions on |
| --- | --- | --- |
| “Open the terminal” | Voice opens the terminal locally | Same action |
| “I need a terminal” | Voice suggests saying “Help” | Qwen can suggest opening the terminal, subject to your approval |
| “How do I open the terminal?” | Codex answers | Codex answers |
| [Set up a development workspace](#combining-actions) | Review the request to Codex, then its plan | Same two reviews |

```bash
omvoid-voice router on
omvoid-voice setup
omvoid-voice doctor
```

Check `router` and `local_model` in the output. Command suggestions use the selected built-in Qwen when available. With another provider, Voice prefers an installed 0.6B, then 4B. If neither is present, setup offers 0.6B. Run `omvoid-voice router off` to disable these suggestions. Questions and requests for plans still use your chosen provider.

With [Confirmations](#confirmations) on, open **How to confirm**. The default is **Button**. Run `omvoid-voice voice-confirm on` to approve [plans and browser searches](#combining-actions) by voice. This also works for [closing windows](#opening-and-arranging-apps) when the corresponding close prompt is enabled under **Desktop and web**. Voice approval requires local recognition and built-in speech support. Sending plans to a model, applying reviewed diffs and clicking app controls still require manual approval. The [project agent](#project-agent) has its own access settings. [Terminal paste and Enter in Brave](#brave-codex-desktop-and-alacritty) have separate confirmation rules.

### Choose a provider

1. Open **Settings → AI for answers and plans**. Choose a provider and, where prompted, a model identifier. For Codex CLI and Claude CLI, **Check sign-in** tests the account separately from finding the executable.
2. Choosing an external provider in the menu activates **Hybrid**. With confirmations off, there is no second prompt. Selecting a local model keeps **Hybrid** if already active and otherwise activates **Private**. **Off** returns to **Private**. With an external provider, choose **Settings → Mode → Chat only** or run `omvoid-voice mode cloud` for free conversation.
3. Check the active configuration with `omvoid-voice doctor`. Run `omvoid-voice test "How do I open the browser?"` to preview the rules without calling a model or executing an action. Use a live session to try command suggestions. `omvoid-voice ask "Explain Wayland briefly"` requests a real answer from the active provider and may incur charges.

**With the CLI, every `brain` selection resets the mode to `local`.** Enable external answers separately, after selecting the provider. For example, with a signed-in Codex CLI and local speech recognition, run these commands.

```bash
omvoid-voice brain agent codex
omvoid-voice mode hybrid
omvoid-voice test "Explain how a window manager works"
```

Choose one provider command below. Replace `MODEL` with the exact model identifier available to you and example URLs with your own addresses.

| Provider command | Requirements and use |
| --- | --- |
| `omvoid-voice brain ollama qwen3:4b` | Ollama running on this computer with the named model already installed. The default port is 11434. Voice rejects model names ending in `:cloud` or `-cloud`. |
| `omvoid-voice brain local MODEL --endpoint http://127.0.0.1:1234/v1` | A local server that supports Chat Completions. Both local server options require `localhost`, `127.0.0.1` or `::1`. |
| `omvoid-voice brain agent codex` | Installed, signed-in Codex CLI. Hybrid supports web search through Codex. [Browser research](#browser-research-with-sources) also works with other answering models. |
| `omvoid-voice brain agent claude` | Installed, signed-in Claude CLI. |
| `omvoid-voice brain agent gemini` | Installed Gemini CLI with `GEMINI_API_KEY`. |
| `omvoid-voice brain openai MODEL` | OpenAI API with `OPENAI_API_KEY`. |
| `omvoid-voice brain openrouter MODEL` | OpenRouter API with `OPENROUTER_API_KEY`. |
| `omvoid-voice brain custom MODEL --endpoint https://example.org/v1 --key-env VOICE_API_KEY` | A trusted HTTPS Chat Completions service. Omit credentials, query parameters and fragments from the URL. |

A model name after a CLI provider is optional. Voice never silently retries with another provider. Ordinary chat answers cannot run desktop actions. An ordinary chat request can include up to four recent question and answer pairs from the same history. Stopping Voice clears its in-memory history. Outside providers can retain requests, apply account limits and charge for usage.

### Keys and returning to local use

For key-based providers the menu offers **Environment variable**, **Save or replace key in keyring** and **Use key from keyring**. The latter two require `secret-tool` and a working desktop keyring. Preferences store the variable name or `@keyring`. Custom service keys are scoped to their HTTPS host, port and API path. Voice uses only the chosen credential source.

Pass the **variable name** to `--key-env`. Keep secret values out of commands and `voice.json`. A variable exported in a terminal reaches `omvoid-voice start` launched from that terminal. The supervised service inherits its environment from runsvdir. If answers work only in your terminal, check the service environment or use the keyring.

To pause external AI without losing your provider, switch from **Hybrid** to **Settings → Mode → Private** or run `omvoid-voice mode local`. Voice uses an installed Qwen3 0.6B first, then 4B. If neither is installed, AI answers are off. The switch downloads nothing.

To use the same external provider again, choose **Mode → Hybrid** and approve if prompted, or run `omvoid-voice mode hybrid`. Choosing a different provider under **AI for answers and plans** replaces the saved choice.

For commands and dictation without a language model, run both commands below. Previously downloaded models remain on disk.

```bash
omvoid-voice router off
omvoid-voice brain off
```

[↑ Contents](#contents)

## Appearance

Open **Settings → Appearance**. The menu previews the chosen effect for two
seconds when idle, with the microphone off. During a conversation the effect
changes in place. You can also run `omvoid-voice effect edge`.

| Style | CLI value | Location |
| --- | --- | --- |
| Panel | `panel` | Compact default panel at the bottom center |
| Edge glow | `edge` | Soft light and waves across the bottom edge |
| Halo | `halo` | Animated ring at the lower right |
| Ribbons | `ribbons` | Flowing lines at the lower right |

The indicator responds to microphone volume while listening, lets clicks
through and pages long captions two lines at a time. The GTK/Cairo indicator
reads `~/.cache/wal/colors.json`. The Rofi menu uses
[`menu.rasi`](../default/voice/menu.rasi) and imports
`~/.cache/wal/colors-rofi.rasi` when present. Both have built-in fallback
colors. If a transparent effect appears to cut through windows to the wallpaper,
check the `no_blur` rule for the `omvoid-voice` layer in
[Mango’s layout configuration](../config/mango/conf/layout.conf).

**Custom effects.** Put trusted Python code in
`~/.config/omvoid/voice/effects/NAME.py` and select it in the menu or run
`omvoid-voice effect user:NAME`. Use a regular file owned by you, with no
group or world write permission. The code runs with your privileges. Define
`draw(cr, width, height, state, level, t, colors)` for a transparent 440 × 86
Cairo surface. The level is 0–1, time is monotonic seconds and the five RGB
triples are background, foreground, accent, cool and warm. Leave horizontal
space from x=78 to x=418 for captions. If the effect fails, Voice falls back
to Panel.

## Optional servers and voices

Skip this section if offline recognition and Piper work for you. External speech services are separate from the AI provider. They require a trusted HTTPS server compatible with the Omarchy Local AI speech protocol and a bearer key in `OMVOID_VOICE_SERVER_KEY` in the environment that starts Voice.

### Recognition or playback

Open **Settings → Advanced → Speech server** or set an address with `omvoid-voice speech-server https://speech.example.org`. Replace the example address and leave credentials out of the URL. Saving the address alone sends no audio. Listing voices with `omvoid-voice server-voices` contacts the server.

| Option under Advanced | CLI equivalent | What leaves the device |
| --- | --- | --- |
| **Send audio to server** | `omvoid-voice remote-stt on` | Completed microphone segments for transcription. Voice shows the transcript. Recognized questions can use a selected local AI. Desktop actions, dictation, external AI, speculative uploads and interruption are disabled. Playback stays local. |
| **Server voice** | `omvoid-voice server-voice NAME` | Reply text for synthesis, including answers from a private model. Choose a name returned by `server-voices`. Recognition stays local. |

Before enabling server recognition from the CLI, disable any server voice or plug-in with `omvoid-voice voice auto`. To switch back to local recognition, run `omvoid-voice remote-stt off` and `omvoid-voice setup`. With automatic reply language, Voice can follow a supported language reported by the server if its playback voice is installed. `omvoid-voice transcribe sample.wav` always uses local recognition. A server voice or plug-in disables spoken approval. With confirmations on, this also blocks terminal paste and any Enter that needs spoken approval.

### Voice plug-ins

A trusted local executable can supply another voice. Place `NAME` in `~/.config/omvoid/voice/voices/` and list supported language codes separated by spaces in `NAME.languages`, for example `en ru`. Without that file the default is English. Use a regular executable owned by you or root, without group or world write permission or symlinks. Select **Advanced → Voice plug-in** or run `omvoid-voice tts-adapter NAME`.

The executable receives UTF-8 text on standard input and `OMVOID_VOICE_LANGUAGE`, `OMVOID_VOICE_NAME` and `OMVOID_VOICE_SPEED` in its environment. Return mono 16-bit PCM WAV at 8–96 kHz or raw signed 16-bit little-endian mono PCM at 24 kHz on standard output. The limit is 15 seconds and 12 MiB per call. Plug-ins run with your privileges and can send text elsewhere.

To restore local speech in both directions and keep your AI provider selection, run these commands.

```bash
omvoid-voice speech-server off
omvoid-voice voice auto
omvoid-voice setup
```

[↑ Contents](#contents)

## Command line and files

Run these commands in a terminal as your desktop user. If you use a separate checkout, follow [Running a checkout](#running-a-checkout) first. For all options, run `omvoid-voice --help` or, for example, `omvoid-voice once --help`.

| Command | What it does |
| --- | --- |
| `omvoid-voice menu`, `omvoid-voice examples` | Open the menu or print examples in the input language. |
| `omvoid-voice status`, `omvoid-voice doctor`, `omvoid-voice models` | Inspect the session, check the environment or list models. None starts listening. |
| `omvoid-voice confirmations off`, `omvoid-voice confirmations on` | Skip all [Voice approvals](#confirmations) or restore your previous confirmation settings. |
| `omvoid-voice setup` | Fetch missing files. Use `omvoid-voice setup --yes` only after checking the selected models and download size. |
| `omvoid-voice` or `omvoid-voice toggle` | Start or stop a conversation. If files are missing, run setup first and leave the microphone off. |
| `omvoid-voice start`, `omvoid-voice stop` | Run in the foreground to see errors, or stop an active session from another terminal. |
| `omvoid-voice once`, `omvoid-voice dictate`, `omvoid-voice type` | Listen for one request, dictate into the clipboard or type into the focused field. A terminal launching `type` can itself have focus. |
| `omvoid-voice type --hold`, `omvoid-voice type --release` | Bind the first command to key-down with repeat disabled and the second to key-up. Mango uses **Super+F8**. |
| `omvoid-voice screen`, `omvoid-voice computer`, `omvoid-voice plan` | Ask about a region, work with a window or plan desktop actions. |
| `omvoid-voice project`, `omvoid-voice code` | Choose a folder to ask about or change files. With confirmations off, `code` applies validated edits without showing a diff. |
| `omvoid-voice agent [folder]` | Start a [project agent](#project-agent). Omit the optional path to choose a folder in a dialog. |
| `omvoid-voice waybar` | Stream status updates for the bar. Press Ctrl+C to stop the stream. |

### Agent commands in a terminal

Run `omvoid-agent` in Mango with [App control](#app-control-and-permissions) enabled. The same mode and recognition restrictions apply. These commands do not start the microphone. Only `run` needs an answering model. With confirmations off, actions run and the calling program receives the requested data without a preview. Lists and text use JSON.

The direct computer commands below use the **currently focused window** except for `windows`, which lists all windows. A terminal can easily be that window. To give yourself time to switch, run `sleep 3 && omvoid-agent computer controls`, then focus the target app.

| Command | What it does |
| --- | --- |
| `omvoid-agent computer windows` | List Mango windows. |
| `omvoid-agent computer controls` | List available controls and their current IDs. |
| `omvoid-agent computer read` | Read accessible text in the focused window. |
| `omvoid-agent computer screenshot > window.png` | Save the focused window image as a PNG. Redirection is required. Choose a new filename to avoid overwriting a file before Voice starts. |
| `omvoid-agent computer press 3` | Press button 3. |
| `omvoid-agent computer fill 2 "Anna"` | Replace the entire contents of field 2. |

Use the IDs from the latest list. They can change when a dialog opens. If prompted, review the target. When chaining calls, pass the `revision` returned by `controls` to `press` or `fill` with `--revision VALUE`. This stops the command if the target or controls changed. Avoid secrets in commands because your shell can save them in history.

Try one command at a time. `computer run` follows **Where to work**. Add `--window` to force the focused app. `browser open` and `browser search` return the visible page or Brave Search results as JSON. `browser run` lets the model choose the next step. Each CLI invocation closes its temporary desktop and browser profile on exit.

```bash
omvoid-agent computer run "Open the calculator and work out 27 times 6"
omvoid-agent computer run "Find the font size setting" --window
omvoid-agent browser open https://docs.python.org/3/
omvoid-agent browser search "Python tutorial"
omvoid-agent browser run "Find the Python tutorial and explain loops"
```

With **Show progress** enabled, progress goes to standard error. Type any requested clarification in the terminal. **Ctrl+C** stops the CLI task. If the browser needs first-run setup, try a [Voice conversation](#agent-browser) so the same profile stays open across requests.

### Test one stage at a time

With local speech, English input and the Lessac voice installed, try this in an empty folder. The optional test uses `ffmpeg` to convert the voice output to the format required by the recognizer.

```bash
omvoid-voice say --voice en-lessac --output voice.wav "Switch to the next workspace"
ffmpeg -nostdin -loglevel error -i voice.wav -ac 1 -ar 16000 -c:a pcm_s16le voice-check.wav
omvoid-voice transcribe voice-check.wav
omvoid-voice test "Switch to the next workspace"
```

`say` creates a WAV file. After conversion, `transcribe` prints what the local recognizer heard. `test` checks the words against the rules without switching workspaces. To test the microphone, use **One command or question** and ask “What time is it?”. To test playback, try `omvoid-voice say --voice en-lessac "Hello"`. The local file decoder accepts mono 16 kHz, signed 16-bit PCM WAV up to 30 seconds. It never performs the spoken action. Use `ask` only when you want an actual answer from the configured provider.

### Installation and storage

**If you already run OMVOID**, use `omvoid-update`. Select `mango/conf/keybindings.conf`, `mango/conf/layout.conf`, `waybar/config-mango` and `waybar/style-mango.css` if listed. If you customized these files, compare the versions and preserve your changes first. The updater runs migrations and reloads Mango and Waybar. A plain `git pull` leaves these steps pending.

**If you tried Voice in a separate directory**, stop the conversation. To keep your preferences and downloads, copy `voice.json` and, if present, `voice-routines.json` to the settings directory and the contents of `models/` to the data directory in the table below. Back up any existing profile first. In your terminal, run `unset OMVOID_VOICE_HOME`, then `omvoid-voice doctor`. When `missing_assets` is empty and `download_mb` is zero, press **Super+Alt+V** to start.

OMVOID includes the controls. First setup downloads the Sherpa-ONNX CPU runtime, Silero, the recognizer and any selected voices or optional models. It checks SHA-256 hashes against the [speech catalog](../default/voice/catalog.json) and the [Qwen and llama.cpp download list](../default/voice/local_ai.py). Local speech needs glibc, x86_64 or aarch64, and CPython 3.11–3.14. The desktop uses Mango, PipeWire, Rofi, GTK and Cairo. On older installations check `gtk-layer-shell`, `python3-gobject`, `python3-cairo` and `at-spi2-core`. For programmatic paste shortcuts you also need `wl-clipboard` and `ydotool` with its daemon.

| Default location | Contents |
| --- | --- |
| `~/.config/omvoid/voice.json` | Preferences. Stop Voice and back up the file before editing. In addition to the [microphone settings](#microphone-and-timing), `timeout` controls the wait for an ordinary provider reply in seconds, 60 by default, range 1–300. |
| `~/.config/omvoid/voice-routines.json` | [Personal routines](#personal-routines). Create this optional file next to `voice.json`. |
| `~/.local/share/omvoid-voice/` | Downloaded models and runtimes. The settings and data directories follow `XDG_CONFIG_HOME` and `XDG_DATA_HOME`. |
| `$XDG_RUNTIME_DIR/omvoid/voice/status.json` | Operational status for the bar. The fallback directory is `~/.local/state/omvoid/voice/`. Voice keeps history in memory for the session. An agent CLI can keep its own records. |
| `~/.config/service/omvoid-voice/` | The `down` marker keeps the runit user service idle. The installed toggle uses `sv once` when supervised. You can leave the marker in place. |

The [English](../default/voice/commands/en.json), [Russian](../default/voice/commands/ru.json), [German](../default/voice/commands/de.json) and [Spanish](../default/voice/commands/es.json) dictionaries contain command words and synonyms. Voice also uses rules for numbers, app names, questions and sequences. Use `test` to check a complete phrase.

### Running a checkout

From the root of an OMVOID checkout that contains `bin/omvoid-voice`, run the following in a Mango session. This gives the preview its own preferences and model downloads.

```bash
export OMVOID_VOICE_HOME="$HOME/.local/share/omvoid-voice-preview"
mkdir -p -m 700 "$OMVOID_VOICE_HOME"
./bin/omvoid-voice menu
```

Keep this terminal open. Replace `omvoid-voice` in the examples with `./bin/omvoid-voice` and keep the same environment. For example, use `./bin/omvoid-voice start` after setup. The preview runs in the foreground. Desktop shortcuts still point at the installed copy. Both use the same session lock, so stop one before starting the other. The offline test suite runs with `python3 -IB -m unittest discover -s default/voice/tests`.

[↑ Contents](#contents)

## Troubleshooting

Start with **Settings → Diagnostics** or `omvoid-voice doctor`. Look at `config` and `data` first if two copies of Voice appear to disagree.

| Symptom | What to check |
| --- | --- |
| Setup ended and nothing is listening | This is expected. Check `missing_assets` and `download_mb`. When ready, press **Super+Alt+V** again. If the panel says it is already listening, use `omvoid-voice status` and `omvoid-voice stop`. |
| No speech detected, or the last words are cut off | Wait for **Listening**. Check the default input, then [microphone and timing](#microphone-and-timing). Compare live speech with the WAV test above. |
| English commands produce Cyrillic or repeated prompts | Check `language`, `recognition_language` and `profile`. For English choose **English** as the input language and **By language** for recognition and check for `en` and `canary`. End the previous session. The keyboard layout and reply language do not select the recognizer. |
| The words look right, but the workspace never changes | Use `test` with the exact words. Check for `command` and `workspace`. Use Private or Hybrid with `remote_stt` off, a running Mango session and `mmsg` available. |
| A question goes to an unexpected model, or there is no answer | Check the panel, `mode` and `brain`. Check CLI sign-in or key access. See [how Voice chooses a provider](#modes-and-ai-models). |
| There is text but no audio | Check `voice`, run `omvoid-voice voice on` and `omvoid-voice setup`, then try `say`. For interruptions on speakers inspect `aec_active` during a conversation. |
| Voice asks for a cursor, or pastes nothing | Keep the same window focused with an empty editable field. Check `at_spi`, `missing_tools` and [paste shortcuts](#brave-codex-desktop-and-alacritty). If the field is unavailable, use **Ctrl+Super+V** and paste manually. |
| My [personal routine](#personal-routines) is missing | Check the JSON syntax and use unique names. The file must be UTF-8, at most 64 KiB. Match the step language to the input language and check the active profile with `omvoid-voice doctor`. |
| A review window appears or the microphone is busy | Check the listed steps. Approve the intended plan or cancel it with Esc before the next phrase. To skip all Voice approvals, turn off [Settings → Confirmations](#confirmations). |
| “Insert here” brought back older text | Say “Show draft”. If you need the agent’s reply, check it with “Show last answer” and say “Insert last answer”. |
| The agent lost track of the task | Check the project name on the panel and say “Task status”. If the clarification prompt has gone, start with “Agent” and restate the task with your answer. To change permissions, say “Leave project” and select the folder again. |
| App tasks are missing or the agent cannot press a control | Check [Agent and permissions](#app-control-and-permissions), local recognition, the answering model and the active window. Try “In this window, list controls”. If the app exposes no labels, try a [reviewed screenshot](#screenshots-and-gestures) with an image-capable model. |
| Browser research found no readable pages | Say “Show the agent desktop”. Complete browser setup or the DuckDuckGo check. For a JavaScript-only site, open the relevant page, scroll to the text and say “On the agent desktop, explain this page”. |
| The indicator is missing or shows the wallpaper | Check `hud`, the GTK packages and the Mango layer rule in [Appearance](#appearance). |

### Checking ydotoold

For Brave, Codex Desktop and Alacritty paste shortcuts on Void, check the daemon and your access from the same account that runs Voice.

```bash
sv status /var/service/ydotoold
ls -l "${YDOTOOL_SOCKET:-/run/ydotoold/socket}"
id -u
id -g
```

If the package is installed and the service is disabled, `omvoid-service-enable ydotoold` enables it. On the OMVOID package, check `YDOTOOL_SOCKET_OWNER` in `/etc/sv/ydotoold/conf`. Use the numeric user ID and group ID printed above, separated by a colon, for example `YDOTOOL_SOCKET_OWNER=1000:1000` **only if both IDs are 1000**. After a change, restart the enabled service with `sudo sv restart /var/service/ydotoold`. Check ownership again. The socket permits simulated input, so keep access limited to the intended user. If the socket path is custom, make `YDOTOOL_SOCKET` available to the process that launches Voice.

[↑ Contents](#contents)
