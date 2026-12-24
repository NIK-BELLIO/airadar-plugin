# AI Radar Video Editor - plugin for Claude Code and Codex

Give your agent raw footage, get a finished edit back.

- **edit-raw-video** - pauses, um/uh and retakes cut; a different camera framing on every cut (wide / medium / close); word-timed captions in 5 looks with the spoken word lit up; a hook card in the first seconds; your own clips and photos as cutaways; CC0 music ducked under the voice; voice clean-up and -14 LUFS for Reels, TikTok and Shorts. Runs on your computer with FFmpeg - any length, nothing uploaded. Or sends the video to AI Radar's studio for designed looks with motion-graphic cards, icons and B-roll.
- **long-to-shorts** - finds the moments in a podcast, interview or long video that stand on their own, and makes each one a finished vertical short.
- **airadar-studio** - AI Radar's studio tools from your agent: thumbnails from your video (person cut out, big words), videos from a script, carousels, quote cards, logos, infographics, photo stories, and swapping the text or footage in a finished video while keeping its design.

## Install

**Claude Code**

```
/plugin marketplace add https://airadar.me/plugin/marketplace.json
/plugin install airadar@airadar
```

**Codex** - download https://airadar.me/plugin/airadar-marketplace.zip, unzip it, then:

```
codex plugin marketplace add ./airadar-marketplace
```

and pick **airadar** in `/plugins`.

**ChatGPT and Claude.ai** - no plugin needed: add the connector `https://airadar.me/mcp` (ChatGPT: Plugins > + > Add custom MCP server; Claude: Settings > Connectors > Add custom connector) and sign in with your AI Radar account. In ChatGPT you can attach the video straight in the chat.

## What it needs

- For local editing: [FFmpeg](https://ffmpeg.org/download.html) and Python 3.9+ with `pip install faster-whisper` (MIT). The first transcription downloads the speech model (about 500 MB for `small`). `openai-whisper` works too.
- For the studio tools: an AI Radar account; sign in when your agent first uses the `airadar` server.
- Optional: `yt-dlp` to fetch your own videos from a link.

Then just say: *"edit C:\videos\take1.mp4 into a reel"*, *"make 5 shorts from this podcast"*, *"make a thumbnail for the edit"*.

## The engine

`scripts/airadar_edit.py` - one file, standard library plus FFmpeg and a Whisper engine. Subcommands `probe`, `frames`, `transcribe`, `cuts`, `render`, `review`, `auto`; each prints JSON. Run `python scripts/airadar_edit.py render -h` for every option.

Music comes from AI Radar's CC0 library (https://airadar.me/music/) - public domain, use it anywhere, no attribution needed.

Privacy: local editing never leaves your computer. Files you send to AI Radar's tools are kept two days for the edit and then deleted. See https://airadar.me/privacy/.

MIT licence. Made by [AI Radar](https://airadar.me).
