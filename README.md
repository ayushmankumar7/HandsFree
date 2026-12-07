<div align="center">

<img src="docs/assets/logo-128.png" width="110" alt="HandsFree orb logo">

# HandsFree

### Talk. Watch it appear. Press Enter.

**Voice typing for _every_ text box on Windows**: Gmail, Google Forms, Word, Slack, WhatsApp, VS Code, anything.<br>
Powered by [Whisper](https://github.com/SYSTRAN/faster-whisper), running **100% offline** on your own PC.

[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](#-install)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Whisper](https://img.shields.io/badge/Speech-Whisper-8A2BE2)](https://github.com/SYSTRAN/faster-whisper)
[![Offline](https://img.shields.io/badge/Privacy-100%25%20offline-2ea44f)](#-privacy)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Stars](https://img.shields.io/github/stars/ayushmankumar7/HandsFree?style=social)](https://github.com/ayushmankumar7/HandsFree/stargazers)

**[🎙️ Try it live in your browser](https://ayushmankumar7.github.io/HandsFree/)** · **[⬇ Install](#-install)** · **[⚙ Settings](#-settings)**

<br>

<img src="docs/assets/demo.gif" width="760" alt="HandsFree demo: the orb appears at the cursor, faded text fills in as you talk, Enter types it">

</div>

<br>

## ✨ Why HandsFree?

Keyboards are slow, tiring, and for many people painful or impossible to use. Built-in dictation tools are
clunky, cloud-based, or locked to one app. HandsFree is a tiny tray app that adds a **voice layer on top of
all of Windows**:

| | |
|---|---|
| 🪟 **Works everywhere** | If it has a text cursor, HandsFree can type into it: browsers, desktop apps, forms, chats and editors. |
| 👻 **Preview before it types** | Your words appear as *faded ghost text* while you speak. Nothing is typed until you press **Enter**. |
| 🔮 **A living orb** | A Siri-style glass orb follows your cursor. It swells and throws off sparks as you talk, turns amber while thinking and teal when ready. |
| 🔒 **Private by design** | Whisper runs locally. No account, no cloud, no telemetry. Your voice never leaves your PC. |
| ⚡ **Instant on a GPU** | About 60 ms to transcribe 8 s of speech on an RTX card. A CPU works too. |
| 🙌 **Truly hands-free** | It stops by itself when you pause. Turn on auto-insert and you never touch the keyboard. |
| 🌍 **99 languages** | Switch to a multilingual model for Hindi, Spanish, German, Japanese and more, with auto-detect. |

## 🎬 How it looks

<table>
<tr>
<td width="50%"><img src="docs/assets/listening.png" alt="Listening: faded live text"><br><sub><b>1. Listening.</b> Live text appears faded while the orb reacts to your voice.</sub></td>
<td width="50%"><img src="docs/assets/preview.png" alt="Ready: final text, press Enter"><br><sub><b>2. Ready.</b> The orb turns teal. Press <kbd>Enter</kbd> or click to type it, <kbd>Esc</kbd> to discard.</sub></td>
</tr>
</table>

<div align="center"><img src="docs/assets/logo.png" width="260" alt="The HandsFree orb"></div>

## ⬇ Install

> **Requirements:** Windows 10/11, [Python 3.10+](https://www.python.org/downloads/) (tick *"Add python.exe to PATH"*), and a microphone.

```bash
git clone https://github.com/ayushmankumar7/HandsFree.git
cd HandsFree
install.bat
```

Or [download the ZIP](https://github.com/ayushmankumar7/HandsFree/archive/refs/heads/main.zip), unzip it and
**double-click `install.bat`**. The installer:

1. creates a private Python environment (it doesn't touch your system Python),
2. installs everything, plus GPU acceleration if it finds an NVIDIA card,
3. adds **HandsFree** to the Start menu and starts it with Windows,
4. launches it. Look for the orb in your system tray.

The first launch downloads the speech model (about 500 MB), and after that it works fully offline.

## 🎙️ Use

Click into any text box, then:

| Action | What happens |
|---|---|
| **Tap** <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Space</kbd> | Start listening. It stops by itself after a ~2 s pause. |
| **Hold** <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Space</kbd> | Push-to-talk: it listens while the keys are held down. |
| <kbd>Enter</kbd> or **click the bubble** | Type the text where your cursor was. |
| <kbd>Esc</kbd> or **×** | Throw it away. |
| Hotkey again while the bubble shows | Keep talking: new words are added to the end. |

**No keyboard at all?** Tray icon → **"Insert as soon as I stop talking"**. Then you talk, pause, and it's typed.

## ⚙ Settings

Tray icon → **Open settings** (`%APPDATA%\HandsFree\config.json`). Restart HandsFree after editing.

| Setting | Default | What it does |
|---|---|---|
| `hotkey` | `"ctrl+shift+space"` | Any combo, e.g. `"f9"`, `"ctrl+alt+d"`. |
| `insert_mode` | `"preview"` | `"preview"` (Enter to confirm) or `"auto"` (type on pause). |
| `model` | `"auto"` | `small.en` on a GPU, `base.en` on the CPU. Try `"large-v3-turbo"` for the best accuracy. |
| `language` | `"en"` | Use a multilingual model (`"small"`, `"large-v3-turbo"`) with `null` to auto-detect, or a code such as `"hi"`. |
| `vocabulary_hint` | `""` | Names and jargon to spell right, e.g. `"Priya, Kubernetes, PyTorch"`. |
| `auto_stop_silence_seconds` | `2.0` | The pause that ends dictation. `0` = stop only by hotkey. |
| `insert_method` | `"paste"` | `"paste"` (most compatible; your clipboard is restored) or `"type"` (keystrokes, for apps that block paste). |
| `device` | `"auto"` | `"cuda"`, `"cpu"` or `"auto"` (GPU if available, else CPU). |
| `microphone` | `null` | The system default, or a device name or index. |

## 🧠 How it works

```mermaid
flowchart LR
    A[🎙️ Hotkey] --> B[Mic capture<br/>16 kHz]
    B --> C{Voice activity<br/>+ silence detection}
    C -- every 350 ms --> D[Whisper<br/>fast pass]
    D --> E[👻 Faded live text<br/>+ 🔮 orb]
    C -- pause / hotkey --> F[Whisper<br/>accurate pass + VAD]
    F --> G[Preview]
    G -- Enter / click --> H[⌨️ Typed into<br/>the focused app]
    G -- Esc --> I[🗑️ Discarded]
```

- **Overlay:** a per-pixel-alpha *layered window* that never takes focus, so the app you're typing in keeps
  its cursor. The orb is rendered with numpy at 60 fps (about 3 ms per frame) and composited with
  `UpdateLayeredWindow`.
- **Placement:** the overlay goes under the text caret (`GetGUIThreadInfo`), or next to the mouse in apps that
  don't report a caret.
- **Typing:** clipboard + <kbd>Ctrl</kbd>+<kbd>V</kbd> into the window that was focused when you started. Your clipboard is restored afterwards.
- **Accuracy:** a quick greedy pass for the live preview, then beam search with voice-activity filtering for
  the final text. Hallucinations on silence ("Thank you.") are filtered out.

<details>
<summary><b>📁 Project layout</b></summary>

```
HandsFree.pyw          launcher (no console window)
install.bat            one-click installer · uninstall.bat
handsfree/
  app.py               state machine, hotkeys, tray, typing into apps
  overlay.py           layered-window bubble with faded text
  orb.py               the animated orb and its particles (numpy)
  engine.py            Whisper loading (GPU → CPU fallback) and transcription
  audio.py             microphone capture and silence detection
  winapi.py            Win32 helpers: caret, focus, autostart
docs/                  landing page (GitHub Pages) and assets
tools/                 make_brand.py (logo/banner) · record_demo.py (demo GIF)
```
</details>

## 🔒 Privacy

Audio is processed in memory on your machine and then discarded. HandsFree makes exactly one kind of network
request: downloading the open Whisper model from Hugging Face the first time you use it.

## ❓ FAQ

<details><summary><b>It doesn't type into some program.</b></summary>

Windows blocks normal apps from typing into windows that are *Run as administrator*. Run HandsFree as
administrator too. For apps that block pasting, set `"insert_method": "type"`.
</details>

<details><summary><b>Can I use it in Hindi / Hinglish?</b></summary>

Yes. Set `"model": "large-v3-turbo"` (or `"small"` for a lighter one) and `"language": null` for auto-detect,
or `"hi"` to force Hindi.
</details>

<details><summary><b>Does it need a GPU?</b></summary>

No. On the CPU it uses the lighter `base.en` model and still feels quick for short messages. An NVIDIA GPU makes
it near-instant and lets you run the big models.
</details>

<details><summary><b>Something's wrong. Where are the logs?</b></summary>

Tray icon → **Open log** (`%APPDATA%\HandsFree\handsfree.log`).
</details>

## 🗺️ Roadmap

- [ ] One-file `.exe` installer (no Python needed)
- [ ] Voice commands: "new line", "delete that", "send"
- [ ] AI clean-up mode: fix grammar and filler words before typing
- [ ] macOS and Linux support
- [ ] Settings window (no JSON editing)

## 🤝 Contributing

PRs and ideas are very welcome. Open an [issue](https://github.com/ayushmankumar7/HandsFree/issues) or send a pull request.
To regenerate the logo/banner, run `python tools/make_brand.py`. To re-record the demo GIF, run `python tools/record_demo.py speech.wav docs/assets`.

## 📄 License

[MIT](LICENSE) © Ayushman Kumar. Built on [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and OpenAI's Whisper.

<div align="center"><br><b>If HandsFree saves your hands, give it a ⭐. It helps others find it.</b></div>
