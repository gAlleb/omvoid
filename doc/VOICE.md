# OMVOID Voice

Open **OMVOID → Controls → Voice** or run `omvoid-voice menu`. The first
setup asks for the input language, shows the download sizes for your computer
and offers a small offline chat model. You can keep just the speech tools.
Start listening separately after setup. The home menu shows the input
language and where questions go. Choose **What can I say?** for examples.
**Settings** contains the input language, mode, provider, local models and
diagnostics. Open **Settings → Speech and voice** for the reply language,
voice, recognition model, playback, interruptions and smart pauses.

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

The panel stays the same size. Long answers turn over two lines at a time.
Wait for **Listening** before speaking. Voice shows it after the first audio
frame arrives from PipeWire. The top right shows who handled the last phrase,
such as **Local** or **Codex**. Pause briefly after a
phrase. Say “stop listening” or press Super+V to finish. The default idle
timeout is 45 seconds. A new question while the previous one is pending
needs to be repeated after the reply.
Desktop commands remain available while a provider is thinking.

In a continuous conversation, **Interrupt replies by voice** lets you talk
over a spoken answer if PipeWire confirms headphones or a headset and a
physical microphone. Voice uses `pactl` to check the devices. With speakers,
unknown devices or one-shot tasks, capture pauses during playback. You can
turn interruptions off and still stop a conversation with Super+V.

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
The total includes shared dependencies. Piper lists the individual voices.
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
| “Switch to the next workspace”, “Go to the previous desktop” | Move one tag right or left |
| “Wechsle zur dritten Arbeitsfläche”, “¿Puedes cambiar al escritorio número tres?” | Go to tag 3 |
| “Open browser”, “Öffne Dateien”, “Abre la terminal” | Launch a known application |
| “Open Brave”, “Открой VLC” | Open a visible installed application by name |
| “Switch to Brave”, “Вернись в Telegram” | Focus one matching window, even on another tag |
| “Обзор окон”, “Focus right” | Toggle the overview or move focus |
| “Сделай тише”, “Next track”, “Aumenta el brillo” | Control volume, playback or brightness |
| “How much disk space is free?”, “Какой заряд батареи?” | Read a local value without asking AI |
| “Запиши в буфер, привет, мир” | Copy the recognized text for manual pasting |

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
without executing anything. Recognition can make mistakes. The command list
excludes closing windows, deletion and arbitrary shell commands. Clipboard
history such as cliphist can retain dictated text. Use the dedicated dictation
shortcut for private text so a misheard prefix cannot turn it into a question.

## Screen, projects and apps

This submenu offers separate, one-shot tasks. For a project or desktop task,
wait for the listening indicator, speak your request, then review the result.
The microphone closes while you work with the dialogs. Escape cancels.
Voice waits for Mango to dismiss the dialog before running a plan or
listening again.

| Command | What happens |
| --- | --- |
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
subfolder. The built-in 0.6B model handles only very small inputs and can
produce invalid suggestions. A more capable model is useful for coding.

Edits must match the reviewed source exactly. Voice can also propose a new
source file in an existing directory. It checks Python, JSON and Bash syntax
where applicable, including extensionless scripts with a Bash shebang,
and refuses stale edits. It does not run the generated
program, execute a model-provided shell command or commit changes. Writes
are atomic per file. A later failure can leave earlier steps completed.

## Choose where questions go

| Mode | Behavior |
| --- | --- |
| Local (default) | Match commands and system questions on the device. Other phrases can use the optional built-in model or a selected loopback service. External providers stay disabled. |
| Hybrid | Run commands and answer system questions locally. Send recognized questions and reasoning requests as text to the selected provider. Ask for a repeat when unsure. |
| Chat only (`cloud`) | Send every phrase except the stop command to the selected external provider. Desktop actions are disabled. |

Hybrid checks how a phrase begins in the selected input language. For example,
“Open Brave” stays on the device, while “How do I open Brave?” asks the model.
An unknown app, an incomplete command or a question mark alone does not
trigger a request. If recognition fails, read the transcript on the panel
and repeat the command when **Listening** returns. For a free-form question,
say “Question”, “Вопрос”, “Frage” or “Pregunta” followed by the request in
one phrase. A mistaken transcription can still change the meaning. Choose
**Private** to disable external answers or **Chat only** for open conversation.

The default provider is off. The menu asks for consent before enabling an
external provider. Selecting a provider on the command line resets the mode
to local. Enable external answers in a separate step.

```bash
# A small offline assistant with no server or account
omvoid-voice language ru
omvoid-voice brain builtin
omvoid-voice setup
omvoid-voice ask "Сколько дней в неделе?"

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
Put keys in the launching process's environment. A service inherits its
environment from runsvdir. A key exported in a later terminal is available
to `omvoid-voice start` in that terminal. External providers can charge for
use, apply account limits and retain requests according to their own settings.

Speech input and synthesis run on the CPU. The provider gets the question
and up to four recent question/answer pairs from this session. Ordinary chat
replies cannot run actions. Screen input is a separate, explicit action for
models that support images. It sends one PNG of the selected region and
one question. The built-in Qwen model and Gemini CLI accept text only.
For loopback services, check how the service itself handles data and which
model it runs. Voice does not automatically switch providers after an error.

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
adds about 421 MB on x86_64. Use it for simple questions and check facts.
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
omvoid-voice interrupt off              # pause recording during every reply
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
