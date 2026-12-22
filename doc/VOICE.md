# OMVOID Voice

Open **OMVOID → Controls → Voice** or run `omvoid-voice menu`. The first
setup asks for the input language, shows the download sizes for your computer
and offers two optional offline chat models. You can keep just the speech tools.
Start listening separately after setup. The home menu shows the input
language and where questions go. Choose **What can I say?** for examples.
**Settings** contains the input language, mode, provider, local models and
diagnostics. Open **Settings → Speech and voice** for the reply language,
voice, recognition model, playback, interruptions, media volume and smart pauses.

| Control | Action |
| --- | --- |
| Super+V or left click on the Waybar microphone | Start or stop a conversation, including during playback |
| Super+Shift+V or right click | Open the Voice menu |
| Ctrl+Super+V | Dictate one phrase directly to the clipboard, even in chat mode |
| Middle click | Listen for a single command or question |
| Screen, projects and apps → Ask about the screen | Confirm the provider, select a region and speak one question |
| Control the screen with Freefall | Open the separate Skydive control bar. Start a session from the bar when ready. |

If Freefall is missing, the same row reads **Install Freefall…** and opens
the interactive installer in a terminal. It asks whether to enable ydotoold
for your user. Open the Voice menu again after installation to launch the bar.
OMVOID uses its Mango tray helper when available. This shortcut is independent
of the selected Voice provider and does not pass along the conversation.

**Settings → Appearance** shows the current effect. Keep **Panel** (the
default), light up the bottom of the screen with **Edge glow**, or
choose **Halo** or **Ribbons** in the lower right. In a conversation the
change takes effect immediately. When idle, choosing an effect shows a
two-second preview with the microphone off. From the terminal, use
`omvoid-voice effect edge` or replace `edge` with `panel`, `halo` or `ribbons`.

The indicator uses the Pywal palette when available. While listening, its
animation follows microphone volume. It lets clicks through and keeps a fixed
size within each style. Long answers turn over two lines at a time.
Say “Show last answer” or “Покажи последний ответ” to read the most recent
completed reply in a scrollable window. With optimized Mango blur, keep the
`no_blur` layer rule for `omvoid-voice` so translucent areas show the window
underneath. Other layers keep their usual blur.

Optional user effects live in `~/.config/omvoid/voice/effects/NAME.py`.
Select one in Appearance or with `omvoid-voice effect user:NAME`. Only install
trusted code. It runs with your user privileges. Use a regular file owned by
you with no group or world write access. Define
`draw(cr, width, height, state, level, t, colors)`. The transparent Cairo layer
is 440 × 86, the level ranges from 0 to 1, time is in monotonic seconds and
colors are RGB triples for background, foreground, accent, cool and warm.
Voice draws captions at x=78…418. A broken effect falls back to Panel.

Wait for **Listening** before speaking. Voice shows it after the first audio
frame arrives from PipeWire. The heading shows who handled the last phrase,
such as **Local** or **Codex**. Pause briefly after a
phrase. Say “stop listening” or press Super+V to finish. The default idle
timeout is 45 seconds. Up to three questions can be in progress. The indicator
shows the count. You can switch desktops while the model works. The first
available reply plays first. A streaming reply finishes before the next starts.
“Cancel answer” or “Отмени ответ” stops the current stream or the newest pending
question. “Cancel all answers” or “Отмени все ответы” stops them all.
Voice allows one extra pause of up to three seconds in an
unfinished question before submitting it. An intervening command takes priority.

Built-in Qwen, Ollama, compatible streaming HTTP services, Claude and Gemini
can start speaking complete sentences as they arrive. Codex CLI returns a
finished answer. Code blocks and long web addresses stay on screen. When
Piper splits a long passage it prepares the next chunk during playback.

In a continuous conversation, **Interrupt replies by voice** lets you talk
over a spoken answer if PipeWire confirms headphones or a headset and a
physical microphone. Voice uses `pactl` to check the devices. One-shot tasks pause capture during playback. You can always stop with Super+V.

Two optional audio switches start off. **Interrupt on speakers** is experimental.
It needs voice interruption, a physical microphone, local PipeWire, `pactl`,
`pw-cli`, `pw-dump`, `setpriv` and the WebRTC echo cancellation module.
Voice checks the monitor and microphone links before using the filtered input.
An unverified route pauses capture during playback. Loud echo can still obscure
your words. **Lower media volume while listening** lowers active music, movie,
video and game streams by about 12 dB. It preserves channel balance and leaves
manual volume changes alone when restoring the original levels.

Voice starts recognizing speech locally during a pause. If you keep talking,
it discards the provisional result. Only a finished turn can run a command
or reach a provider. An incomplete command such as “Go to workspace…” gets
a little more time. **Smart pauses** adds a local model for less predictable
speech. It can also add about 0.6 seconds when it expects another word.

## Try it

Input, menus, commands and voices support English, Russian, German and Spanish.
The first setup suggests the desktop language, with English as the fallback.
**Settings → Input language** selects the recognizer, menu and command vocabulary.
**Reply language** can follow the input or stay fixed, with two voices per
language. Changing input preserves an independently selected reply language.

Open **Settings → Local models** to see what is selected, what is already
on disk and how much is left to download. Press Enter on a model to see how
it works and which languages it supports. Browsing leaves your settings
unchanged. The download row appears only when the current setup needs files.
The total includes shared dependencies. **Disk usage** lists allocated space
for the current catalogue. Select an unused model and confirm removal while
Voice is stopped. Shared runtime files and current selections are protected.
The recommendation considers the CPU count, total RAM and input language.
It does not change any settings. On systems with at least 8 GiB and four
logical CPUs it suggests the larger Qwen and, for German or Spanish,
Parakeet as an alternative to fixed-language Canary.

Choose **Piper → voice → Listen to a sample** to try a voice without saving
it. A missing voice needs a confirmed download. **Choose this voice** applies it.
Selecting a voice in a different language changes the reply language. Choosing
Qwen switches the answer provider to the built-in model and enables private mode.

**Speech and voice → Speech recognition → By language** (CLI profile `auto`) uses
[Canary 180M](https://huggingface.co/nvidia/canary-180m-flash) for English,
German and Spanish, with the same input and output language, and
[GigaAM v3](https://github.com/salute-developers/GigaAM) for Russian.
The Canary download is shared across its three languages. **Whisper Tiny**
also uses the chosen language. **Parakeet v3** detects speech language on
each phrase, which can be unreliable on short commands. Voice remembers
**By language** or **Whisper Tiny** separately for each input language.
Explicitly selecting an input language leaves Parakeet and restores that
language's last fixed choice. Downloaded models stay available. Check
`omvoid-voice doctor` for the effective profile and `recognition_language`.

If a transcript for English, German or Spanish includes Cyrillic, Voice
rejects the entire phrase before displaying it, taking actions, copying
text or contacting a provider. Repeat the phrase when prompted.

| Try saying | Result |
| --- | --- |
| “Workspace three”, “Переключись на восьмой рабочий стол” | Switch Mango tags |
| “Enter fullscreen”, “Exit fullscreen” | Set the requested state and verify the same window |
| “Включи ночной свет”, “Turn off night light” | Start or stop the Voice instance of Gammastep at 4000 K on compatible displays |
| “Switch to the next workspace”, “Go to the previous desktop” | Move one tag right or left |
| “Wechsle zur dritten Arbeitsfläche”, “¿Puedes cambiar al escritorio número tres?” | Go to tag 3 |
| “Open browser”, “Öffne Dateien”, “Abre la terminal” | Launch a known application |
| “Open Brave”, “Открой VLC” | Open a visible installed application by name |
| “Switch to Brave”, “Вернись в Telegram” | Focus one matching window, even on another tag |
| “Обзор окон”, “Focus right” | Toggle the overview or move focus |
| “Сделай тише”, “Next track”, “Aumenta el brillo” | Control volume, playback or brightness |
| “How much disk space is free?”, “Какой заряд батареи?” | Read a local value without asking AI |
| “Запиши в буфер, привет, мир” | Copy the recognized text for manual pasting |
| “Set volume to thirty-five percent”, “Яркость 70 процентов” | Set an absolute level from 0 to 100 |
| “What is the date?”, “Сколько будет два плюс два?” | Answer locally, including simple arithmetic |
| “Set a timer for five minutes called coffee”, “Отмени таймер” | Start a countdown or cancel the latest timer |
| “Show timers”, “Cancel timer coffee”, “Отмени все таймеры” | List, cancel by name or cancel all |
| “Что сейчас играет?”, “Stop playback” | Read the current track or stop playback with playerctl |
| “Смени голос на Дмитрия”, “Change voice to Ryan” | Switch Piper voice and reply language, keeping input unchanged |
| “Move this window to workspace three”, “Переключи полноэкранный режим” | Move a Mango client or toggle fullscreen |
| “Toggle floating”, “Center this window”, “Swap left”, “Next layout” | Use the current Mango layout and window controls |
| “Close both terminal windows”, “Закрой это окно” | Review the exact Mango clients, then close the approved windows |
| “Открой настройки звука”, “Open power menu”, “Open clipboard history” | Open the matching desktop control |
| “Toggle the bar”, “Включи энергосбережение”, “Next wallpaper” | Toggle Waybar, select a power profile or change the background |
| “Set theme to Rain World”, “Pick a color” | Apply an exact installed theme or copy a selected pixel as hex |
| “Open example dot org”, “Search GitHub for Mango” | Review the HTTPS destination, then open it in the default browser |
| “Найди в Википедии Linux”, “Read news about astronomy” | In hybrid mode, review the query, then hear an extract or headlines |

Timers last from one second to 24 hours and accept a single-word label.
They continue after Voice stops, using a private cancellation pipe and
`notify-send`. A running notification daemon is needed to see the alarm.
Power profiles, Dunst, Caffeine, wdisplays and other desktop controls depend
on the corresponding local programs. “Keep awake for an hour” asks before
starting Caffeine. “Start screensaver” locks the screen with a black background.
Animation changes use Mango's runtime setoption and can reapply `exec=` entries.

Browser searches support Google, GitHub and YouTube. Weather and network
speed open a website after confirmation. Opening a website shares the
request with that site even in private mode. Direct Wikipedia and Google
News lookups are available only in hybrid mode and have a separate prompt.
Their replies stay outside model history.

**Search on a specific workspace.** Try “Open the browser on workspace eight
and search for MangoWC documentation” or “Открой браузер на восьмом рабочем
столе и найди документацию по Манго”. Review the destination, search site
and query together. Voice switches to the requested tag and opens one new
window with the results. This uses the default browser and Google for a
plain search. No AI is involved. The browser must support `--new-window`.

“Открой браузер на восьмом столе, терминал на девятом и верни меня обратно”
also returns to the original workspace. Start with one tag selected. Voice
checks that the expected new window appeared on the requested monitor and
tag before continuing. If an app reuses another window or reports an
unexpected app ID, Voice stops the plan. Completed steps stay in effect.

**Search and explain.** In Hybrid mode with Codex, try “Find the official
MangoWC docs and explain how blur works” or “Найди документацию MangoWC
и расскажи, как настраивается размытие”. A separate confirmation shows the
request. Only this phrase goes to Codex, with live web search enabled for
that answer. No files, screenshot or earlier chat are included. The answer
can be read with “Show last answer”. Ordinary Codex replies have web search
disabled. Both web actions require manual approval even with voice confirmation on.

Voice checks installed desktop entries for an exact, unambiguous match and
opens the application with no arguments. Hidden entries, terminal launchers
and elevated shortcuts are excluded. To focus an existing window, Voice uses
Mango's client ID and verifies the result. Multiple matching windows leave
focus unchanged.

Numbers from one through nine work as digits, words and ordinals. After
Mango accepts a workspace change, the next phrase within eight seconds
can be just a number. Try “Workspace three” followed by “Now five”, or
“Переключи меня на третий рабочий стол” followed by “А теперь на пятый”.
Other phrases clear this shortcut. It never carries over between sessions.

Repeating “Open terminal, open terminal” in one breath launches it once.
Use “Open terminal and then open terminal” to review two launches.
Try “Go to workspace three, open the browser and
lower the volume” for a local three-step plan. Check the steps and choose
**Run actions**. If any part is unrecognized, no partial plan runs.
`omvoid-voice examples` lists phrases for the current input language.
`omvoid-voice test "open browser"` previews routing and the argument list
without executing anything. Recognition can make mistakes. Closing windows requires confirmation. Voice checks the same client IDs,
processes, application IDs, titles and Wayland handles again before closing.
A group must have a single application ID and at most ten windows. Voice
never runs an arbitrary spoken shell command. Clipboard
history such as cliphist can retain dictated text. Use the dedicated dictation
shortcut for private text so a misheard prefix cannot turn it into a question.

## Typing and dictation

Click in an editable field with no selection. In a local or hybrid conversation
say “Type hello world” or “Напечатай вот это вот”. You can also say “Type”
or “Напечатай”, wait for the text prompt, then dictate one phrase. Voice
inserts the text immediately in ordinary fields and Brave. Recognition may
add punctuation or quotes.

| English | Русский | Effect |
| --- | --- | --- |
| “Begin dictation” | «Начни диктовку» | Collect several phrases locally. Wait for the dictation indicator. |
| “New line” | «Перейди на новую строку» | Insert a line break in a multiline field or the current draft. |
| “New paragraph” | «Новый абзац» | Separate paragraphs in the draft. |
| “Delete the last word” | «Удали последнее слово» | Remove the word before the cursor or at the end of the draft. |
| “Stop dictation” | «Закончи диктовку» | Finish the draft and insert it in the original field. |
| “Cancel dictation” | «Отмени диктовку» | Discard the draft and resume normal listening. |
| “Select all” | «Выдели всё» | Select all the text in the focused field. |
| “Paste from clipboard” | «Вставь из буфера обмена» | After approval, read plain text with `wl-paste` and insert it. |

Say dictation controls as separate phrases. Other speech, including “Open
the browser”, is literal text while dictating. Voice holds back pending
answers until dictation ends. Silence up to the idle timeout is fine. After
that, Voice inserts a nonempty draft. “Stop” or stopping Voice discards
the draft. The limit is 4,096 characters per insertion. If Voice cannot
start dictation in the selected field it stops listening, so the next phrase
cannot become a chat request. An insertion error after recording lets the
conversation continue.

**Brave** uses Ctrl+V when direct editing is unavailable. This replaces the
clipboard. **Alacritty** asks “Paste in terminal?” on the Voice panel. Say
“Yes, confirm”, “Да, подтверждаю”, “Ja, bestätigen” or “Sí, confirmo” in the
input language within ten seconds. Any other reply or silence cancels the
paste. This local check is independent of the action plan setting. Alacritty
uses Shift+Insert and the primary selection, keeping the regular clipboard intact.

Both shortcuts paste one line and never press Enter. Voice checks the Mango
window again. Without an accessibility tree it cannot identify the field
or detect a password prompt. Check the cursor before speaking. These shortcuts
need `wl-copy`, `wl-paste` and access to `ydotoold` through
`YDOTOOL_SOCKET` or the Void service socket `/run/ydotoold/socket`.

## Screen, projects and apps

For **Dictate into the focused field** and **Control the active window**, focus
the target first. Voice snapshots the active Mango client and AT-SPI focus before
recording. These two tasks are local, including in chat mode. Try “List controls”,
“Find Save”, “Click Save”, “Fill Name with Anna” or “Read text”. In an ordinary
private or hybrid conversation use “In this window, click Save” or
“В этом окне, заполни Имя текстом Анна”. Window control still asks you to
review each action and checks focus again after confirmation. It rejects password
fields, terminals, ambiguous matches and direct insertion over a selection.
It requires AT-SPI controls, `at-spi2-core` and Python GObject introspection.

“Open Mousepad and type Hello” waits for a new window with the expected
application ID and a focused, accessible text field. A reused window or
unexpected focus change cancels the insertion. Each write is verified.
“Use my computer to fill Name with Anna then click Save” or “Управляй
компьютером, заполни Имя текстом Анна, затем нажми Сохранить” requests a
sequence. A numbered control can distinguish two identical labels. Explicit
steps work without AI. For other requests after this prefix, an available
local model can choose from the current exposed controls. Voice refreshes the
controls between actions and limits the sequence to six steps. Check each
proposed operation. A confirmed click only proves that the press was sent.

This submenu offers separate, one-shot tasks. For a project or desktop task,
wait for the listening indicator, speak your request, then review the result.
The microphone closes for dialogs except for explicitly enabled voice
confirmation of a desktop plan. Escape cancels.
Voice waits for Mango to dismiss the dialog before running a plan or
listening again.

| Command | What happens |
| --- | --- |
| `omvoid-voice type` | Dictate literal text into the focused field. Alacritty requires voice confirmation. |
| `omvoid-voice computer` | List or find accessible controls, read visible labels, press a named button or replace a named field after review. |
| `omvoid-voice screen` | Share one region with a vision-capable provider for one question. |
| `omvoid-voice project` | Ask a question, choose a project folder and inspect the files that would be shared. The response opens in a scrollable window. |
| `omvoid-voice code` | Propose file edits in the selected folder. Review the colored diff and choose **Apply changes** to write them. |
| `omvoid-voice plan` | Review up to five desktop actions. Known steps stay local. If needed, you can approve sharing your request and a list of available actions and app names with the selected model. Review the resulting plan separately before running it. |

For a project, Voice uses ripgrep to list likely source files. It skips hidden
files, ignored paths, links and common secret names, including API keys
and service accounts. Always check the preview
for sensitive data. If there are more than six files you can first share an
index of names so the model can suggest a subset. The final request contains
up to six reviewed text files totaling 96 KB. For large projects, choose a
subfolder. Both built-in Qwen models have a 3,600-byte input budget including
instructions. Voice checks the file index and contents before review.
The 0.6B model can produce invalid suggestions even for very small inputs.

Edits must match the reviewed source exactly. Voice can also propose a new
source file in an existing directory. It checks Python, JSON and Bash syntax
where applicable, including extensionless scripts with a Bash shebang,
and refuses stale edits. It does not run the generated
program, execute a model-provided shell command or commit changes. Writes
are atomic per file. A later failure can leave earlier steps completed.

### Continuing a conversation

| Say in a conversation | What is shared |
| --- | --- |
| “Look at my screen, what is this error?” / “Посмотри на экран, что за ошибка?” | After confirmation, select a region for a provider that accepts images. |
| “About that screenshot…” / “По снимку…” | Send the same selection with a new question. No new capture is taken. |
| “Look at my project…” / “Посмотри проект…” | Choose a folder and review the files. The final answer runs in the background. |
| “About the project…” / “По проекту…” | Ask about the previously approved file contents. |
| “Review the project again…” / “Перечитай проект…” | Select files again in the same folder, with a new review. |
| “Edit the project…” / “Измени проект…” | Request changes in that folder. Review the files and approve the diff by hand. Ask for a fresh selection after a write. |
| “Forget context” / “Забудь контекст” | Cancel pending answers and clear the in-memory histories, files and screenshot. |

Only an explicit follow-up reuses the selected files or image. Ordinary chat
has separate history. The selection and conversation disappear when you stop
Voice. A provider can retain the data it has already received.

## Choose where questions go

| Mode | Behavior |
| --- | --- |
| Local (default) | Match commands and system questions on the device. Other phrases can use the optional built-in model or a selected loopback service. External providers stay disabled. |
| Hybrid | Run commands and answer system questions locally. Send recognized questions and reasoning requests as text to the selected provider. Ask for a repeat when unsure. |
| Chat only (`cloud`) | Send chat to the selected external provider. Stop and cancel remain local. Explicit window-control and project-editing commands are rejected. |

Hybrid checks how a phrase begins in the selected input language. For example,
“Open Brave” stays on the device, while “How do I open Brave?” asks the model.
An unknown app, an incomplete command or a question mark alone does not
trigger a request. If recognition fails, read the transcript on the panel
and repeat the command when **Listening** returns. For a free-form question,
say “Question”, “Вопрос”, “Frage” or “Pregunta” followed by the request in
one phrase. A mistaken transcription can still change the meaning. Choose
**Private** to disable external answers or **Chat only** for open conversation.

**Settings → Advanced → Local intent model** is optional. Known commands
still run first. For unfamiliar phrases an installed Qwen can suggest a
reviewable action or answer locally. In hybrid mode only a recognized question
classified as coding or research may go to the selected external provider.
The router can be wrong. Ambiguous results request a repeat. The CLI
`test` command skips model inference. Run `omvoid-voice router on` followed by
`omvoid-voice setup` to install missing files or upgrade an older runner.
The session reuses Qwen on a private Unix socket and shuts it down on exit.
Older installations can still use the one-shot runner.

**Confirm action plans by voice** is off by default. When the microphone
symbol appears on an eligible desktop plan, say “Yes, confirm”, “Да, подтверждаю”,
“Ja, bestätigen” or “Sí, confirmo” in the input language. Other answers and
a ten-second timeout cancel. This option requires local recognition and
uses the built-in playback path. Window closure, file changes, data sharing
and app controls still need their own manual confirmation.

The default provider is off. The menu asks for consent before enabling an
external provider. Selecting a provider on the command line resets the mode
to local. Enable external answers in a separate step.

```bash
# A small offline assistant with no server or account
omvoid-voice language ru
omvoid-voice brain builtin
omvoid-voice setup
omvoid-voice ask "Сколько дней в неделе?"

# Use the larger offline model with the same CPU runtime
omvoid-voice brain builtin 4b
omvoid-voice setup

# A model already installed in Ollama, or a local OpenAI-compatible service
omvoid-voice brain ollama qwen3:4b
omvoid-voice brain local MODEL --endpoint http://127.0.0.1:1234/v1

# An installed, signed-in CLI. A model name after the CLI is optional.
omvoid-voice brain agent codex
omvoid-voice mode hybrid
omvoid-voice test "Объясни, что такое Wayland"

# Disable external answers immediately
omvoid-voice mode local
```

The CLI choices are Codex, Claude and Gemini. Gemini uses `GEMINI_API_KEY`.
The API choices are `brain openai MODEL` (`OPENAI_API_KEY`),
`brain openrouter MODEL` (`OPENROUTER_API_KEY`) and
`brain custom MODEL --endpoint https://example.org/v1 --key-env VOICE_API_KEY`.
The menu can check sign-in for Codex and Claude separately from CLI detection.
For API keys, choose an environment variable or the desktop keyring via
`secret-tool`. Keyring mode stores only `@keyring` in preferences. A custom
service uses a separate key for each HTTPS host, port and API path.
Missing keys never cause a switch to a different source.

For environment variables, a service inherits its
environment from runsvdir. A key exported in a later terminal is available
to `omvoid-voice start` in that terminal. External providers can charge for
use, apply account limits and retain requests according to their own settings.

Speech input and synthesis run locally by default. The provider gets the question
and up to four recent question/answer pairs from this session. Ordinary chat
replies cannot run actions. Screen input requires an explicit request and a
region selection. The built-in Qwen model and Gemini CLI accept text only.
For loopback services, check how the service itself handles data and which
model it runs. Voice does not automatically switch providers after an error.

### Optional speech backends

**Advanced → Speech server** accepts a trusted HTTPS URL for a server
compatible with Omarchy Local AI. Set `OMVOID_VOICE_SERVER_KEY` in the
environment that starts Voice. Configuring an address alone sends nothing.
Select **Send audio to server** to transmit completed speech segments.
Desktop actions, dictation, external AI, speculative uploads and interruption
are disabled. Voice displays transcripts and can answer questions with the
selected local AI. If the server reports a supported language and reply
language is automatic, Voice can answer in that language. Playback needs an
installed voice. File transcription with `transcribe` stays local.

With local recognition you can instead select **Server voice**. This sends
reply text to the configured server for synthesis, including replies from a
private AI. Use Piper to keep both speech directions on the device.

For a trusted voice plug-in, put an executable named `NAME` in
`~/.config/omvoid/voice/voices/` and list supported language codes separated
by spaces in `NAME.languages` (default `en`). The executable receives UTF-8
text on stdin and `OMVOID_VOICE_LANGUAGE`, `OMVOID_VOICE_NAME` and
`OMVOID_VOICE_SPEED` in the environment. Write mono signed 16-bit WAV or
raw 24 kHz signed 16-bit little-endian PCM to stdout. Select it in Advanced.
Plug-ins run with your privileges and can send text elsewhere.

## Installation and diagnostics

New installations include the controls and a dormant user service. Setup
downloads [Sherpa-ONNX](https://github.com/k2-fsa/sherpa-onnx), Silero VAD,
a recognizer and the selected Piper voice. With the default voice on x86_64
the first download is about 190 MB for English or 207 MB for Russian.
Whisper Tiny is smaller and can struggle with short commands.

Optional [Smart Turn 3.2](https://huggingface.co/pipecat-ai/smart-turn-v3)
adds about 43 MB on x86_64, including NumPy and ONNX Runtime. Turning on
**Smart pauses** in the menu offers the download. From the CLI, run
`omvoid-voice smart-turn on` and then `omvoid-voice setup`. Ordinary pauses
work without these files.

Optional [Qwen3 0.6B](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF)
with [llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13368)
adds about 421 MB on x86_64. [Qwen3 4B](https://huggingface.co/unsloth/Qwen3-4B-GGUF)
uses the same runtime and about 2.50 GB of weights. Both are CPU-only Q4_K_M
models, limited to 128 generated tokens per reply.
Setup verifies each download against pinned SHA-256 values. It requires
glibc, x86_64 or aarch64 and CPython 3.11–3.14. The desktop uses PipeWire,
Mango, Rofi and GTK layer shell. On older systems the overlay packages are
`gtk-layer-shell python3-gobject python3-cairo`.

```bash
omvoid-voice models                     # local models, selection and missing files
omvoid-voice doctor                     # tools, languages and pending downloads
omvoid-voice profile auto               # by language, or choose tiny or parakeet
omvoid-voice reply-language en
omvoid-voice voice off                  # use on to restore speech
omvoid-voice once --voice ru-irina      # override playback for one invocation
omvoid-voice say --language en "Hello"
omvoid-voice voice-confirm on
omvoid-voice speech-server off         # also turn off server input and playback
omvoid-voice interrupt on               # enable voice interruption on a verified route
omvoid-voice speaker-interrupt on       # opt in to WebRTC on speakers
omvoid-voice duck on                    # lower media volume during the session
omvoid-voice smart-turn off             # use ordinary pauses and command prefixes
omvoid-voice setup --yes               # fetch only the configured assets
omvoid-voice start                      # run in this terminal
omvoid-voice stop
omvoid-voice transcribe sample.wav      # mono 16 kHz 16-bit PCM, up to 30 s
omvoid-voice voice on
omvoid-voice setup
omvoid-voice say --output test.wav "Hello"
```

Preferences live in `~/.config/omvoid/voice.json`. The optional `microphone`
field selects a PipeWire target. Other adjustments include `idle_timeout`
and provider `timeout` in seconds, `silence_ms` for pauses and `speed` for
speech. Models live under `~/.local/share/omvoid-voice/`. The XDG configuration
and data directories are respected. Voice keeps conversation history in
memory for the current session. Waybar reads only operational status from
the runtime directory.

The service in `~/.config/service/omvoid-voice/` has a `down` marker.
The installed toggle uses `sv once` when the user supervisor is available.
A separate checkout runs in the foreground, so you can try its
`bin/omvoid-voice menu` before deploying keybindings or starting a service.
Set `OMVOID_VOICE_HOME` to an absolute, private directory to keep a preview's
`voice.json` and `models/` separate from the installed desktop.
To run the offline tests from the checkout, use
`python3 -IB -m unittest discover -s default/voice/tests`.
