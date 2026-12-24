---
name: long-to-shorts
description: Find the best moments in a long video (podcast, interview, webinar, YouTube video, livestream) and turn each into a finished vertical short with captions, a hook and clean cuts. Use when the user says make shorts/clips/reels from this, find the viral moments, cut this podcast into TikToks, or gives a long video and wants several short ones.
---

# Long video -> shorts (AI Radar)

Uses the same engine as `edit-raw-video`: `scripts/airadar_edit.py` at this plugin's root, two folders up from this skill (`${CLAUDE_PLUGIN_ROOT}/scripts/airadar_edit.py` where the agent sets that variable). Read that skill's section 2 if you have not used it in this conversation.

1. `probe` the video, then `transcribe <video> --out words.json` (long files take a while; tell the user once and wait).
2. Read the transcript with its times (`words.json` -> `segments`). Pick 3-8 moments, each 20-60 s, that **stand alone**: a clear opening line, one idea, a payoff (an answer, a number, a strong opinion, a story's turn, a laugh). Score each 1-10 on: hook in the first sentence, stands alone without context, payoff, emotion or surprise, usefulness. Drop anything under 6.
3. Show the user a short table (time range, the opening line, why it works, score) and make the top ones unless they want to choose. Do not wait if they said "just make them".
4. For each pick:
   - start on the first word of a strong sentence, end right after the payoff - never mid-thought;
   - `cuts words.json --ranges START-END --out short1.edl.json` (several ranges joined: `a-b,c-d` to skip a tangent);
   - `frames` once to find the speaker's face; for two people side by side, pick the one talking in that clip;
   - write the hook from what is said in that clip (3-7 words);
   - `render <video> short1.edl.json --out short1.mp4 --aspect 9:16 --focus-x .. --hook ".." --captions bold`;
   - `review short1.mp4` and look at the sheet.
5. Hand over the files with a one-line title and a caption idea for each.

Landscape sources with two speakers: one short per speaker framing; if the speaker changes mid-clip, split the range and render each part with its own `--focus-x`, then join the parts with ffmpeg's concat demuxer (same size and codec, so `-c copy`).

Only cut videos the user owns or has the right to use. To fetch their own video from a link, `yt-dlp` works if installed (`yt-dlp -f "bv*+ba/b" -o source.%(ext)s <url>`).
