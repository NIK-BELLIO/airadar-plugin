---
name: edit-raw-video
description: Turn the user's raw footage (talking head, vlog, interview, podcast clip, phone video) into a finished, hand-made-looking edit - pauses, um/uh and retakes cut, camera changes on the cuts, word-timed captions, a hook in the first seconds, cutaways, music under the voice, loudness for social apps. Use whenever the user gives a video file or link and says edit this, make a reel/short/TikTok, clean it up, add captions, cut the pauses, or "make it look pro". Works two ways - on the user's computer with FFmpeg (any length, nothing uploaded), or in AI Radar's studio (designed looks, motion cards, B-roll) through the airadar MCP tools.
---

# Edit raw video (AI Radar)

The user hands over footage; you hand back a finished video. You are the editor: decide, do, check, then show. Ask at most one question, and only when the answer changes the edit (usually: which platform/shape, if they did not say).

## 1. Pick the route once

| Route | When | How |
|---|---|---|
| **AI Radar studio** (cloud) | they want a designed reel: the speaker cut out on a designed set, motion-graphic cards, icons, B-roll, 18 looks, Persian/Arabic captions done right; file up to 24 MB | `edit_my_video` tool (section 3) |
| **Local** | long videos, privacy, offline, many files, YouTube long-form, or no AI Radar account | `airadar_edit.py` (section 2) |

If the airadar tools are not connected, use Local. If both work and they asked for a "reel" with no other hint, use the studio and say Local is there for full control.

## 2. Local route

The engine is `scripts/airadar_edit.py` at this plugin's root, two folders up from this skill (`${CLAUDE_PLUGIN_ROOT}/scripts/airadar_edit.py` where the agent sets that variable). Every command prints JSON. Needs `ffmpeg`/`ffprobe` and `pip install faster-whisper` (first run downloads the speech model, ~500 MB for `small`). Run `python airadar_edit.py probe <video>` first; it tells you what is missing.

Work in a folder next to the video (`<name>_edit/`). Steps:

1. **Look.** `probe <video>`, then `frames <video> --n 4 --out frames` and open the frames. Note where the face is: `--focus-x` (0 left … 1 right) and `--focus-y` (eye height, usually 0.35-0.5).
2. **Hear.** `transcribe <video> --out words.json` (`--model small` default; `medium` for Persian/Arabic or noisy rooms; `--lang fa` to force a language). Read the text it prints.
3. **Cut.** `cuts words.json --out edl.json` removes pauses over 0.35 s, um/uh in 6 languages, restarted sentences (keeps the later take) and doubled words. Read `removed_examples`; if a real word was cut, rerun with `--no-fillers` or `--no-retakes`. For a short from a long video, `--ranges 63.2-118.5` (several: `a-b,c-d`).
4. **Write the hook.** 3-7 words, true to what is said, in the video's language. Never clickbait they did not say.
5. **Render.**
   ```
   python airadar_edit.py render <video> edl.json --out final.mp4 --aspect 9:16 \
     --focus-x 0.5 --focus-y 0.45 --hook "..." --captions bold --music airadar --mood lofi
   ```
   - `--aspect` 9:16 (Reels/TikTok/Shorts), 16:9 (YouTube), 1:1, 4:5, or `source`.
   - `--captions` bold | lime | karaoke | clean | minimal | none. `--accent "#FFD23F"` sets the spoken-word colour and hook card. Persian/Arabic switch to an RTL font automatically (install Vazirmatn for the best result, or pass `--font`).
   - `--punch 1.14` gives each cut its own camera (wide / medium / close, never the same twice) so jump cuts read as edits. `--punch 1` turns it off.
   - `--music airadar` fetches a CC0 track from airadar.me (`--mood` lofi, upbeat, epic, chill, funk, electro, phonk, rnb, happy, disco), or pass a file, or leave out. Music is ducked under the voice.
   - `--inserts cut.json` lays the user's own clips or photos over the speaker while the voice runs on: `[{"at": 6.2, "dur": 2.4, "file": "house.mp4", "from": 3}]` (`at` is on the EDITED timeline - take it from the word times you read).
   - Voice clean-up and -14 LUFS are on by default (`--no-clean-voice` to skip).
6. **Check.** `review final.mp4 --out review` writes a contact sheet and checks loudness, black and frozen frames. Open the sheet and look at it yourself: face never covered by text, captions inside the frame, nothing cut mid-word. Fix and render again before you show anything.
7. **Show.** Give the path, length, what you removed (in seconds) and one line on the choices you made. Offer one next step (another look, a 16:9 version, shorts from it).

`auto <video> --out final.mp4 [render options]` runs steps 2-6 in one go when the user wants it fast.

## 3. AI Radar studio route

1. A link (Drive/Dropbox set to anyone-with-link, or a direct file): `edit_my_video` with `video_url`.
   A file attached in the chat: pass it as `file`.
   A file on this computer: `get_upload_link`, then `curl -sS -T "<file>" "<upload_url>"`, then `edit_my_video` with `upload_id`. Over 24 MB: shrink first, `ffmpeg -i in.mp4 -vf scale=-2:720 -c:v libx264 -crf 26 -preset veryfast -c:a aac -b:a 128k small.mp4`.
2. Choose for them from what they said: `style` (leave it out and AI Radar's director picks the look from what is said; or name one the tool lists, e.g. `pro-ink`, `pro-glass`, `pro-candle`, `pro-blue`, `pro-crimson`, `pro-collage`, `pro-museum`, `pro-pixel`), `mode: graphic` for a voice-over-graphics video with no person, `aspect`, `hook`, `name`/`role` for a lower third, `cta`, `captions_language` to translate captions.
3. Give them the link. Opening it runs the edit in their browser (about a minute); they press Export for the MP4. `render_video` + `get_video_status` render it on the server when that service is on.

## 4. Editing rules (both routes)

Read `reference.md` in this folder before a first edit for a user - it holds the cut, caption, camera, sound and pacing rules that make an edit look hand-made rather than machine-made.
