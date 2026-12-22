# OMVOID Voice

**English** · [Русский](VOICE.ru.md) · [OMVOID desktop manual](MANUAL.md#voice-control)

Use your voice to switch workspaces, type in a focused field, set a timer or ask a question. Start with the local commands. Add an answering model when you want explanations or help with a project.

> **First time?** Press **Super+Shift+V**, choose **Set up voice control**, then follow [First run](#first-run). **Super+Alt+V** stops the microphone at any time during a conversation. Super is the Windows or logo key.

## Contents

| Section | Quick links |
| --- | --- |
| **[Getting started](#choose-a-setup)** | [What works offline](#what-works-offline) · [First run](#first-run) · [Controls](#controls) · [How it works](#how-a-phrase-becomes-an-action) |
| **[Voice commands](#voice-commands)** | [Workspaces](#workspaces-and-focus) · [Apps and windows](#opening-and-arranging-apps) · [Audio and brightness](#sound-brightness-and-playback) · [Timers](#timers-and-local-answers) · [OMVOID](#omvoid-settings-and-tools) · [Search](#websites-searches-and-research) · [Sequences](#combining-actions) |
| **[Dictation and editing](#dictation-and-editing)** | [Brave and Alacritty](#brave-and-alacritty) · [Conversations](#conversations) |
| **[Screen, apps and projects](#screen-apps-and-projects)** | [Screenshots](#ask-about-an-image) · [Buttons and fields](#work-with-the-focused-app) · [Code and files](#ask-about-a-project-or-edit-it) · [Freefall and Skydive](#freefall-and-skydive) |
| **[Speech and audio](#speech-and-audio)** | [Languages](#input-language-and-reply-language) · [Recognition](#choose-a-recognizer) · [Downloads and voices](#downloads-voices-and-disk-space) · [Pauses and interruptions](#pauses-interruptions-and-media) · [Microphone](#microphone-and-timing) · [Appearance](#appearance) |
| **[Modes and AI models](#modes-and-ai-models)** | [Routing](#what-happens-to-a-phrase) · [Qwen](#built-in-qwen) · [Command suggestions from Qwen](#command-suggestions-from-qwen) · [Providers](#choose-a-provider) · [Keys and privacy](#keys-and-returning-to-local-use) |
| **[Optional servers and voices](#optional-servers-and-voices)** | [Recognition or playback](#recognition-or-playback) · [Voice plug-ins](#voice-plug-ins) |
| **[Command line and files](#command-line-and-files)** | [Offline test](#test-one-stage-at-a-time) · [Installation and storage](#installation-and-storage) · [Running a checkout](#running-a-checkout) |
| **[Troubleshooting](#troubleshooting)** | [Checking ydotoold](#checking-ydotoold) |

## Choose a setup

What do you want to say? Choose a row first. You can change your mind later without reinstalling Voice.

| Goal | Start with | What you get |
| --- | --- | --- |
| “Next workspace”, “Type hello”, “Set a timer for five minutes” | **Private**, **AI for answers and plans → Off**, **Command suggestions from Qwen** off | The lightest start. Commands, dictation and built-in system answers work after the speech download. |
| Short questions on a modest laptop, without a cloud account | **Private** + **Qwen3 0.6B** | Short offline answers. Try a short explanation before relying on it for harder work. |
| Better offline answers or help with small snippets | **Private** + **Qwen3 4B** | More capacity at the cost of RAM, disk space and CPU time. Use a local service if you already have a suitable model running. |
| Control the desktop locally and ask questions through an existing account | **Hybrid** + a signed-in CLI or configured API | Known commands run locally. Recognized general questions go directly to the selected provider and count toward its usage limits. |
| Phrase commands more freely | **Private** or **Hybrid** + **Command suggestions from Qwen** | For an unclear command, Qwen can suggest an action for you to approve. Your choice of answering model stays the same. |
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
| Find a field, press a labeled button or fill a form | The app must expose controls through the Linux accessibility interface (AT-SPI). Explicit instructions work offline. You approve changes. |
| Explain a concept, interpret a less familiar command or discuss selected text files | A local text model such as Qwen. Enable **Command suggestions from Qwen** for interpreting unfamiliar commands. |
| Explain an error in a selected screenshot | A model that accepts images, for example a compatible local vision server. Both built-in Qwen models are text-only. The result is an answer about that selection. |
| Search a website, use external AI or start Skydive | These tasks can use the network. [Freefall](#freefall-and-skydive) opens a separate screen-control session with its own settings. |

Voice normally works with commands and the controls exposed by the app. If a button is drawn on a canvas and the app supplies no accessible control, Voice cannot click it by reading the pixels. A [screenshot question](#ask-about-an-image) shares only the area you select, with your approval.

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
| **What can I say?** | View examples for the current input language. Selecting an example does not run it. |
| **Screen, projects and apps** | Choose a one-shot task. Stop a running conversation to see this row. |
| **Settings** | Select languages, mode, provider, models, sound and appearance. **Diagnostics** is here too. |

The first menu differs from the one you see after setup. During a conversation the home menu shows **Stop listening**. Most setting changes end the current conversation so old privacy settings cannot persist. Start listening again after saving. Appearance can change live.

### How a phrase becomes an action

PipeWire supplies audio only while capture is active. A local detector finds speech and pauses. The selected recognizer produces text. In Private and Hybrid, Voice checks for known commands first. “Open the browser” starts an app. “How do I open the browser?” goes to the answering model if you have one enabled. If a phrase is unfamiliar, pause and try the exact wording from the tables.

Try the text alone with English selected. This preview neither runs the command nor contacts a model.

```bash
omvoid-voice test "Switch to the eighth desktop"
```

Look for `"route": "command"`, `"action": "workspace"` and `"value": 8`. If this works but speech fails, compare the words on the panel with the example. [Troubleshooting](#troubleshooting) separates recognition, command matching and desktop issues.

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

**Settings → Advanced → Confirm window closing** is on by default. Check the apps and titles, then click **Close** or press **Esc** to cancel. The separate **Confirm actions by voice** setting (`omvoid-voice voice-confirm on`) lets you say “Yes, confirm” within 10 seconds of the microphone appearing. Silence or a different reply cancels the action. If no microphone appears, use the button.

**Turning confirmation off** with `omvoid-voice confirm-close off` makes explicit close commands take effect immediately, even for groups. Voice skips both the dialog and spoken approval. The app may ask you to save, but you could lose unsaved work. Voice still rechecks the window count, IDs and titles and cancels if they change. Restore the prompt with `omvoid-voice confirm-close on`. Check `confirm_close` in `omvoid-voice doctor`.

Voice never executes arbitrary shell commands from speech.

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
| “How much space is left on the disk?” or “How much disk space is free?” | Voice checks free space on the volume containing your home folder. Both readings come directly from the system without AI. |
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

Choosing a Piper voice enables spoken replies and switches away from a voice plug-in or server voice. Voice asks before downloading missing files.

### Websites, searches and research

**Opening a website sends data to that site, including in Private mode.** Review the destination before approving. These browser requests work without an AI provider.

| Say | What happens |
| --- | --- |
| “Open example dot org” or “Open example.org in a private window” | Open the HTTPS address in the default browser. |
| “Search the web for MangoWC documentation” | Open Google results. |
| “Search GitHub for Mango” or “Search YouTube for jazz” | Open results on that service. |
| “Open weather” or “Open speed test” | Open wttr.in or Cloudflare’s speed test. |

For an **answer in Voice**, use **Hybrid**. Each of these requests needs manual approval.

| Say | Where the answer comes from |
| --- | --- |
| “Search Wikipedia for Linux” | An introductory extract from Wikipedia in the input language. |
| “Read news about astronomy” | Up to three Google News headlines. |
| “Find the official MangoWC docs and explain how blur works” | Requires Codex. Only this request goes to Codex with web search enabled for this answer. |

Wikipedia and news queries go directly to those services and stay out of AI chat history. Ordinary Codex replies have web search disabled. The Codex research request excludes earlier chat, files and screenshots.

### Combining actions

**Known sequences work locally**, even with AI off. Say the whole sequence in one turn. Check the numbered steps and choose **Run actions**.

1. “Go to workspace three, open the browser and lower the volume” performs three actions in sequence.
2. “Open the browser on workspace eight and search for MangoWC documentation” requests one new browser window with Google results on workspace 8.
3. “Open the browser on workspace eight, terminal on nine and take me back” opens both apps and returns to the original workspace.
4. “Open the editor, terminal and Python documentation on workspace nine” gives Voice four local actions. It switches to workspace 9 first, then opens the editor, terminal and a browser window with search results there.

Each plan supports **up to five steps**. Switching workspaces and launching an app use one step each. You can combine workspace changes, focus, overview, app launches, volume, brightness and playback. A browser or workspace step can also lead into a search. Voice only runs a local sequence if it understands every part. If an app fails to open during execution, completed steps stay in effect.

**For a broader goal**, choose a model under **Settings → AI for answers and plans** in **Private** or **Hybrid**. During a conversation, try “Set up my workspace for development. Open the editor, terminal and Python documentation and arrange everything on workspace nine.” Check that **Workspace 9** appears first in the plan.

1. **Review what the model will receive.** Check the request, available actions, apps, windows and search terms. Select **Show full request** to see the exact data and the planning instructions. Approve sending them manually. If you selected Codex, this uses Codex tokens.
2. **Review the proposed steps separately.** The model can only choose from the listed actions. It cannot run arbitrary shell commands. Voice takes search terms from your request, so expect search results for “Python documentation”. Mango arranges the windows using its current layout. Choose **Run actions**, or use voice approval below when offered.

If the model drops a required step or suggests an unavailable action, Voice rejects the entire plan. Try naming specific apps or using a local sequence from the examples above.

For launches on a specific workspace, start with one active workspace on the monitor. Voice checks for a new focused window there. An app that reuses a window elsewhere may stop the plan. The browser needs `--new-window` support.

Saying “Open terminal, open terminal” in one breath counts as one launch. To request two, say “Open terminal and then open terminal”.

**To approve a plan by voice when available**, turn on **Settings → Advanced → Confirm actions by voice**. This includes Google, GitHub and YouTube searches, even on a specific workspace. Check the steps, destination and query in the dialog. When the microphone appears, say “Yes, confirm” within 10 seconds. Any other reply, silence or **Esc** cancels the whole plan. The browser receives the query only after approval. Other links, weather and speed tests still require manual approval.

[↑ Contents](#contents)

## Dictation and editing

**Pick the destination first.** Click an empty field or place the caret with no text selected. In **Private** or **Hybrid**, say one of the phrases below. Use a scratch document for your first test.

| Goal | What to say or press | Result |
| --- | --- | --- |
| Type one phrase | “Type hello world” or “Insert text good morning” | Inserts the words after the command. |
| Separate the command from the text | “Type”, wait for **Say the text**, then say “Good morning” | The next phrase is the text. |
| Dictate a paragraph | “Begin dictation”, dictate several phrases, then “Finish dictation” | Voice collects a draft locally and inserts it once. |
| Copy the words for later | “Copy to clipboard hello world” | Replaces the regular clipboard. Paste it yourself. |
| Keep the next phrase out of chat | **Ctrl+Super+V** while idle, then dictate | Copies one phrase to the clipboard without sending it to the answering model. Available even in Chat only. |
| Dictate once without a command prefix | **Screen, projects and apps → Dictate into the focused field**, or `omvoid-voice type` | Captures one phrase literally, including words that sound like commands. |

**A sample note.** In a multiline editor, say “Begin dictation”. Wait for the panel. Say “Call Anna tomorrow”, pause, say “New paragraph”, then “Bring the notes” and “Finish dictation”. The editor should receive two paragraphs in a single insertion. The recognizer can supply its own punctuation.

| Say as a separate phrase | During long dictation | In an ordinary conversation |
| --- | --- | --- |
| “New line” | Add a line break. | Request a line break in an accessible multiline field. |
| “New paragraph” | Add a blank line. | Use this inside a draft. |
| “Delete the last word” | Remove the last word of the draft. | Review the word before the caret before deleting it. |
| “Cancel dictation” | Discard the draft and resume listening. | Use this inside a draft. |
| “Select all” or “Paste from clipboard” | Recorded literally. | Review the operation on the accessible field. |

While drafting, “Open terminal” is text. “Stop listening” discards the draft and ends the session. The idle timeout finishes a nonempty draft. Each insertion is limited to 4,096 characters. If dictation cannot start, Voice turns off the microphone so the next phrase cannot become a chat request. An insertion error after capture lets a continuous session resume.

### Brave and Alacritty

- **Brave** pastes one line immediately in the address bar or a field on a page using Ctrl+V when direct editing is unavailable. This replaces the regular clipboard. It never presses Enter. To replace a URL, clear the field yourself first.
- **Alacritty** shows the text on the Voice panel. After **Paste in terminal?** appears, say **“Yes, confirm”** within ten seconds. A different reply or silence cancels the paste. The shortcut uses Shift+Insert and the primary selection, so your regular clipboard stays intact. It inserts one line without Enter. Check the line yourself before running anything.
- **Other accessible fields** use AT-SPI. Voice checks the field and caret and verifies the inserted text. Editing commands such as deleting a word still require review. If the app lacks the needed interface, dictate to the clipboard.

Voice rechecks the Mango window before insertion. When an app exposes no accessibility tree, Voice cannot tell which field inside that window has focus or detect a password prompt. **Never dictate passwords, tokens or payment details.** A clipboard manager can keep copied text.

Terminal confirmation uses local recognition and built-in speech support, independently of **Confirm actions by voice**. External speech input, a server voice or a voice plug-in disables this confirmation. The spoken response must match the input language.

## Conversations

For open questions, [choose a provider](#modes-and-ai-models). To practice, ask “What is a workspace?” and then “Explain that in one sentence”. If a question is mistaken for a command, start with “Question” and continue in the same breath. A short pause in an unfinished question can add up to three seconds of waiting.

| Say | Effect |
| --- | --- |
| “Show last answer” | Open the last completed answer in a scrollable window. Useful for code or long links. |
| “Cancel answer” | Stop the current stream or cancel the newest pending question. Keep listening. |
| “Cancel all answers” | Cancel all pending answers. |
| “Forget context” | Cancel pending work and clear the session’s chat, selected files and screenshot. |
| “Stop”, “Stop listening” or “Stop the agent” | End the conversation, stop the current reply and cancel queued answers. |

Say **“Stop”** on its own. It also ends the conversation during voice confirmation and discards an unfinished draft. To discard only the draft, say “Cancel dictation”. To stop by voice during playback, enable [voice interruption](#pauses-interruptions-and-media) with headphones. Speakers also require **Interrupt on speakers** and verified echo cancellation. If the microphone is paused, press **Super+Alt+V**.

You can have three questions in progress and still issue commands. The panel shows the pending count. The first available reply starts first. A streaming reply finishes before the next one starts. Built-in Qwen, Ollama, compatible streaming services, Claude CLI and Gemini CLI can return partial answers. Codex CLI returns a finished answer. Code blocks and long URLs stay on screen.

Only the current session holds conversational context. Ordinary answers use a short history per provider, separate from screen and project questions. Forgetting context locally cannot delete data already sent to a service.

[↑ Contents](#contents)

## Screen, apps and projects

Open **Screen, projects and apps** while idle for one-shot tasks. The microphone pauses during review unless the dialog offers voice confirmation. Esc cancels a dialog. For conversation examples in this section, keep local speech recognition enabled.

### Ask about an image

1. Choose a provider and model that accept images. Built-in Qwen and the Gemini CLI integration in Voice do not accept screenshots.
2. Say “Look at my screen, what does this error mean?” Confirm the named recipient. Drag over only the error message. The selected region is the image that will be shared.
3. Say “About that screenshot, which button should I use?” to reuse the same image. If the screen changed, request a fresh selection.

With **Ask about the screen** or `omvoid-voice screen`, select the region first and then ask one question. A normal screenshot command invokes the desktop capture tool separately.

### Work with the focused app

In **Control the active window**, say “List controls”. In a conversation, prefix the request with “In this window”. Try the following with an application that exposes AT-SPI controls. Use the label shown by the app, including its language.

| Example | What to expect |
| --- | --- |
| “In this window, list controls” | See numbered fields and buttons. |
| “In this window, find Save” or “In this window, read text” | Find a control by label or display visible text. |
| “In this window, click Save” | Confirm a button press. If labels repeat, use “In this window, click number 3”. |
| “In this window, fill Name with Anna” | Review a replacement of the whole field. |
| “Open Mousepad and type Hello” | Approve the launch, then insertion in a new matching window with an accessible field. Reused windows are rejected. |
| “Use my computer to fill Name with Anna then click Save” | Review each operation in order. The limit is six steps. |

Explicit control sequences work locally. For less structured goals a local model can choose among exposed controls one step at a time. A successful click means the press was sent. Check the result in the app. For **Plan desktop actions**, see [Combining actions](#combining-actions). A model-assisted plan asks separately before sharing the request and available actions, then again before running the proposed steps.

### Ask about a project or edit it

Start with a small project subfolder and a provider that can handle the files. The built-in models have a small input budget. For a first edit, use a project with a clean Git working tree so the resulting changes are easy to inspect.

| Say in a conversation | What happens |
| --- | --- |
| “Look at my project, how does it start?” | Choose a folder, review the proposed data and ask the question. |
| “About the project, where are the tests?” | Reuse the last approved file contents. |
| “Review the project again, what changed?” | Re-select files from the same folder and review them again. |
| “Edit the project, correct the heading in the README” | Review source files and the proposed diff. Only **Apply changes** writes files. Refresh the selection after a write. |

In a conversation, first ask about a project before requesting an edit in the same session. With the one-shot **Ask about a project** and **Propose code changes** entries, speak the request first, then choose a folder and check the file selection.

Voice uses ripgrep, honors ignore rules and skips hidden paths, links, build outputs and common secret filenames. **Inspect the preview yourself.** A normal source file may contain credentials.

If more than six files qualify, you can first approve an index of names for the model to choose from. Pick a smaller folder if the index exceeds 1,000 names or 50,000 bytes. The final selection is at most six text files totaling 96,000 bytes. The provider may have a smaller limit.

Edits must match the reviewed source. New files can be proposed in existing folders. Voice checks supported Python, JSON and Bash syntax and rejects stale edits. It does not run generated programs or commit changes. Writes are atomic per file. A later error can leave earlier edits applied.

### Freefall and Skydive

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
- **Piper** reads replies. While Voice is idle, open **Piper → a voice → Listen to a sample**. Confirm the download if needed. Sampling keeps your previous selection. **Choose this voice** enables local playback, replaces a server voice or plug-in and switches the reply language if necessary.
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
Disk usage**, pick an unused model and confirm **Remove from disk**. Active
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

Ordinary pauses work without Smart Turn. Voice can start transcribing locally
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

### Microphone and timing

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

With local recognition in Private or Hybrid, enable **Settings → Advanced → Command suggestions from Qwen** to try more flexible commands. After checking known commands and [requests for a plan](#combining-actions), Voice can ask local Qwen to suggest one action for an unclear command. You approve the suggestion. This setting affects only suggestions for unclear commands. **AI for answers and plans → Off** disables AI answers and model-assisted plans while leaving these suggestions available.

Try these examples in **Hybrid** with **Codex** selected.

| Phrase | Suggestions off | Suggestions on |
| --- | --- | --- |
| “Open the terminal” | Voice opens the terminal locally | Same action |
| “I need a terminal” | Voice asks you to repeat | Qwen can suggest opening the terminal, subject to your approval |
| “How do I open the terminal?” | Codex answers | Codex answers |
| [Set up a development workspace](#combining-actions) | Review the request to Codex, then its plan | Same two reviews |

```bash
omvoid-voice router on
omvoid-voice setup
omvoid-voice doctor
```

Check `router` and `local_model` in the output. Command suggestions use the selected built-in Qwen when available. With another provider, Voice prefers an installed 0.6B, then 4B. If neither is present, setup offers 0.6B. Run `omvoid-voice router off` to disable these suggestions. Questions and requests for plans still use your chosen provider.

**Confirm actions by voice** under **Advanced** is off by default. Run `omvoid-voice voice-confirm on` to approve [plans and browser searches](#combining-actions) by voice. This also works for [closing windows](#opening-and-arranging-apps) when **Confirm window closing** is on. Voice approval requires local recognition and built-in speech support. Sending a planning request to the model, editing files and using app controls still require manual approval. Alacritty has its own voice confirmation.

### Choose a provider

1. Open **Settings → AI for answers and plans**. Choose a provider and, where prompted, a model identifier. For Codex CLI and Claude CLI, **Check sign-in** tests the account separately from finding the executable.
2. Approving an external provider in the menu activates **Hybrid**. Selecting a local model keeps **Hybrid** if already active and otherwise activates **Private**. **Off** returns to **Private**. With an external provider, choose **Settings → Mode → Chat only** or run `omvoid-voice mode cloud` for free conversation.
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
| `omvoid-voice brain agent codex` | Installed, signed-in Codex CLI. Explicit live web research with review requires this provider and Hybrid. |
| `omvoid-voice brain agent claude` | Installed, signed-in Claude CLI. |
| `omvoid-voice brain agent gemini` | Installed Gemini CLI with `GEMINI_API_KEY`. |
| `omvoid-voice brain openai MODEL` | OpenAI API with `OPENAI_API_KEY`. |
| `omvoid-voice brain openrouter MODEL` | OpenRouter API with `OPENROUTER_API_KEY`. |
| `omvoid-voice brain custom MODEL --endpoint https://example.org/v1 --key-env VOICE_API_KEY` | A trusted HTTPS Chat Completions service. Omit credentials, query parameters and fragments from the URL. |

A model name after a CLI provider is optional. Voice never silently retries with another provider. Ordinary chat answers cannot run desktop actions. A request can include up to four recent question and answer pairs from the same conversation history. Stopping Voice clears its in-memory history. Outside providers can retain requests, apply account limits and charge for usage.

### Keys and returning to local use

For key-based providers the menu offers **Environment variable**, **Save or replace key in keyring** and **Use key from keyring**. The latter two require `secret-tool` and a working desktop keyring. Preferences store the variable name or `@keyring`. Custom service keys are scoped to their HTTPS host, port and API path. Voice uses only the chosen credential source.

Pass the **variable name** to `--key-env`. Keep secret values out of commands and `voice.json`. A variable exported in a terminal reaches `omvoid-voice start` launched from that terminal. The supervised service inherits its environment from runsvdir. If answers work only in your terminal, check the service environment or use the keyring.

To pause external AI without losing your provider, switch from **Hybrid** to **Settings → Mode → Private** or run `omvoid-voice mode local`. Voice uses an installed Qwen3 0.6B first, then 4B. If neither is installed, AI answers are off. The switch downloads nothing.

To use the same external provider again, choose **Mode → Hybrid** and approve the prompt, or run `omvoid-voice mode hybrid`. Choosing a different provider under **AI for answers and plans** replaces the saved choice.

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

Before enabling server recognition from the CLI, disable any server voice or plug-in with `omvoid-voice voice auto`. To switch back to local recognition, run `omvoid-voice remote-stt off` and `omvoid-voice setup`. With automatic reply language, Voice can follow a supported language reported by the server if its playback voice is installed. `omvoid-voice transcribe sample.wav` always uses local recognition. Voice confirmations require local recognition and built-in playback, so a server voice or plug-in prevents terminal pastes and voice approval of plans and window closures.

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
| `omvoid-voice setup` | Fetch missing files. Use `omvoid-voice setup --yes` only after checking the selected models and download size. |
| `omvoid-voice` or `omvoid-voice toggle` | Start or stop a conversation. If files are missing, run setup first and leave the microphone off. |
| `omvoid-voice start`, `omvoid-voice stop` | Run in the foreground to see errors, or stop an active session from another terminal. |
| `omvoid-voice once`, `omvoid-voice dictate`, `omvoid-voice type` | Listen for one request, dictate into the clipboard or type into the focused field. A terminal launching `type` can itself have focus. |
| `omvoid-voice screen`, `omvoid-voice computer`, `omvoid-voice plan` | Ask about a region, work with a window or review desktop actions. |
| `omvoid-voice project`, `omvoid-voice code` | Choose a folder to ask about or review proposed edits. |
| `omvoid-voice waybar` | Stream status updates for the bar. Press Ctrl+C to stop the stream. |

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

**If you tried Voice in a separate directory**, stop the conversation. To keep your preferences and downloads, copy `voice.json` to the settings directory and the contents of `models/` to the data directory in the table below. Back up any existing profile first. In your terminal, run `unset OMVOID_VOICE_HOME`, then `omvoid-voice doctor`. When `missing_assets` is empty and `download_mb` is zero, press **Super+Alt+V** to start.

OMVOID includes the controls. First setup downloads the Sherpa-ONNX CPU runtime, Silero, the recognizer and any selected voices or optional models. It checks SHA-256 hashes against the [speech catalog](../default/voice/catalog.json) and the [Qwen and llama.cpp download list](../default/voice/local_ai.py). Local speech needs glibc, x86_64 or aarch64, and CPython 3.11–3.14. The desktop uses Mango, PipeWire, Rofi, GTK and Cairo. On older installations check `gtk-layer-shell`, `python3-gobject`, `python3-cairo` and `at-spi2-core`. For programmatic paste shortcuts you also need `wl-clipboard` and `ydotool` with its daemon.

| Default location | Contents |
| --- | --- |
| `~/.config/omvoid/voice.json` | Preferences. Stop Voice and back up the file before editing. In addition to the [microphone settings](#microphone-and-timing), `timeout` controls provider wait time in seconds, 60 by default, range 1–300. |
| `~/.local/share/omvoid-voice/` | Downloaded models and runtimes. The settings and data directories follow `XDG_CONFIG_HOME` and `XDG_DATA_HOME`. |
| `$XDG_RUNTIME_DIR/omvoid/voice/status.json` | Operational status for the bar. The fallback directory is `~/.local/state/omvoid/voice/`. Conversation history stays in memory for the session. |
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
| Voice asks for a cursor, or pastes nothing | Keep the same window focused with an empty editable field. Check `at_spi`, `missing_tools` and [Brave and Alacritty](#brave-and-alacritty). If the field is unavailable, use **Ctrl+Super+V** and paste manually. |
| A review window appears or the microphone is busy | Check the listed steps. Approve the intended plan or cancel it with Esc before the next phrase. Use [explicit dictation](#dictation-and-editing) for a simple insertion. |
| The indicator is missing or shows the wallpaper | Check `hud`, the GTK packages and the Mango layer rule in [Appearance](#appearance). |

### Checking ydotoold

For Brave and Alacritty paste shortcuts on Void, check the daemon and your access from the same account that runs Voice.

```bash
sv status /var/service/ydotoold
ls -l "${YDOTOOL_SOCKET:-/run/ydotoold/socket}"
id -u
id -g
```

If the package is installed and the service is disabled, `omvoid-service-enable ydotoold` enables it. On the OMVOID package, check `YDOTOOL_SOCKET_OWNER` in `/etc/sv/ydotoold/conf`. Use the numeric user ID and group ID printed above, separated by a colon, for example `YDOTOOL_SOCKET_OWNER=1000:1000` **only if both IDs are 1000**. After a change, restart the enabled service with `sudo sv restart /var/service/ydotoold`. Check ownership again. The socket permits simulated input, so keep access limited to the intended user. If the socket path is custom, make `YDOTOOL_SOCKET` available to the process that launches Voice.

[↑ Contents](#contents)
