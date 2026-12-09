#!/usr/bin/env python3
"""
AI Radar local editor - raw footage in, finished edit out, on the user's own
computer. Needs ffmpeg/ffprobe on PATH; transcription needs faster-whisper
(pip install faster-whisper) or openai-whisper.

Subcommands (every one prints JSON the agent can read):
  probe      <video>                         duration, size, fps, audio
  frames     <video> --n 4 --out DIR         stills to look at (pick focus-x, check framing)
  transcribe <video> --out words.json        word-level transcript
  cuts       words.json --out edl.json       keep-list: pauses, um/uh and retakes removed
  render     <video> edl.json --out out.mp4  crop, camera changes, captions, hook, music, loudness
  review     <video> --out DIR               contact sheet + loudness + black/frozen checks
  auto       <video> --out out.mp4           all of the above with good defaults

Made by AI Radar (https://airadar.me). MIT licence.
"""
import argparse, json, math, os, random, re, shutil, subprocess, sys, tempfile, urllib.request

# ---------------------------------------------------------------- helpers

def die(msg):
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(1)

def need(tool):
    if not shutil.which(tool):
        die(f"{tool} was not found on PATH. Install FFmpeg (https://ffmpeg.org/download.html; "
            "Windows: winget install Gyan.FFmpeg, macOS: brew install ffmpeg, Linux: apt install ffmpeg).")

def run(cmd, cwd=None, quiet=True):
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = "\n".join(p.stderr.strip().splitlines()[-12:])
        die(f"command failed: {' '.join(cmd[:3])} ...\n{tail}")
    return p

def out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=1))

def probe(path):
    need("ffprobe")
    if not os.path.isfile(path):
        die(f"no such file: {path}")
    p = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path])
    j = json.loads(p.stdout)
    v = next((s for s in j["streams"] if s.get("codec_type") == "video"), None)
    a = next((s for s in j["streams"] if s.get("codec_type") == "audio"), None)
    if not v:
        die("that file has no video stream")
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    rot = int(v.get("tags", {}).get("rotate", rot) or rot)
    if abs(rot) % 180 == 90:
        w, h = h, w
    num, den = (v.get("avg_frame_rate") or "30/1").split("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    return {
        "path": os.path.abspath(path), "duration": float(j["format"].get("duration", 0)),
        "width": w, "height": h, "fps": round(fps, 3), "audio": bool(a),
        "size_mb": round(int(j["format"].get("size", 0)) / 1048576, 2),
    }

# ---------------------------------------------------------------- frames

def cmd_frames(a):
    need("ffmpeg")
    info = probe(a.video)
    os.makedirs(a.out, exist_ok=True)
    files = []
    for i in range(a.n):
        t = info["duration"] * (i + 0.5) / a.n
        f = os.path.join(a.out, f"frame_{i+1:02d}_{t:.1f}s.jpg")
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", a.video, "-frames:v", "1", "-vf", "scale=540:-2", f])
        files.append(f)
    out({"ok": True, "frames": files, "hint": "Look at them. --focus-x is where the speaker's face is across the width (0 left, 0.5 centre, 1 right); --focus-y the height of the eyes (about 0.35-0.45)."})

# ---------------------------------------------------------------- transcribe

FILLER_PROMPT = "Umm, let me think like, hmm... Okay, here's what I'm, uh, thinking."

def cmd_transcribe(a):
    need("ffmpeg")
    info = probe(a.video)
    if not info["audio"]:
        die("the video has no sound - nothing to transcribe")
    tmp = tempfile.mkdtemp(prefix="arx_")
    wav = os.path.join(tmp, "a.wav")
    run(["ffmpeg", "-y", "-v", "error", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", wav])
    words, segs, lang = [], [], a.lang
    try:
        from faster_whisper import WhisperModel  # MIT
        try:  # a model already on disk must not wait on the network
            model = WhisperModel(a.model, device="cpu", compute_type="int8", local_files_only=True)
        except Exception:
            model = WhisperModel(a.model, device="cpu", compute_type="int8")
        it, meta = model.transcribe(wav, language=a.lang, word_timestamps=True, vad_filter=False,
                                    initial_prompt=FILLER_PROMPT if (a.lang or "en") == "en" else None)
        lang = meta.language
        for s in it:
            segs.append({"s": round(s.start, 3), "e": round(s.end, 3), "text": s.text.strip()})
            for w in (s.words or []):
                words.append({"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3), "p": round(w.probability, 3)})
        engine = "faster-whisper " + a.model
    except ImportError:
        try:
            import whisper  # openai-whisper, MIT
        except ImportError:
            die("No speech-to-text found. Install one: pip install faster-whisper   (or: pip install openai-whisper)")
        m = whisper.load_model(a.model)
        r = m.transcribe(wav, language=a.lang, word_timestamps=True)
        lang = r.get("language", a.lang)
        for s in r["segments"]:
            segs.append({"s": round(s["start"], 3), "e": round(s["end"], 3), "text": s["text"].strip()})
            for w in s.get("words", []):
                words.append({"w": w["word"].strip(), "s": round(w["start"], 3), "e": round(w["end"], 3), "p": round(w.get("probability", 1), 3)})
        engine = "openai-whisper " + a.model
    shutil.rmtree(tmp, ignore_errors=True)
    words = [w for w in words if w["w"]]
    doc = {"source": info["path"], "duration": info["duration"], "language": lang, "engine": engine, "words": words, "segments": segs}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=0)
    out({"ok": True, "out": os.path.abspath(a.out), "language": lang, "words": len(words),
         "text": " ".join(s["text"] for s in segs)[:4000]})

# ---------------------------------------------------------------- cuts

FILLERS = {
    "en": {"um", "umm", "uh", "uhh", "erm", "er", "ah", "ahh", "hmm", "hm", "mm", "mhm", "uh-huh"},
    "fa": {"اِم", "ام", "اوم", "آم", "ممم", "اممم", "اِ", "ا", "آآ", "اه"},
    "es": {"eh", "em", "ehm", "este", "mmm"},
    "de": {"äh", "ähm", "öh", "hm"},
    "fr": {"euh", "heu", "bah"},
    "ar": {"امم", "اه", "ممم"},
}
ALL_FILLERS = set().union(*FILLERS.values())

def norm(w):
    return re.sub(r"[^\w\u0600-\u06FF'-]", "", w.lower())

def is_filler(w, lang):
    n = norm(w["w"])
    return n in FILLERS.get(lang, set()) or n in FILLERS["en"] or (n in ALL_FILLERS and len(n) <= 3)

def phrases(words, gap=0.5):
    """Split into phrases on a pause or the end of a sentence."""
    out_, cur = [], []
    for i, w in enumerate(words):
        if cur and (w["s"] - cur[-1]["e"] >= gap or re.search(r"[.!?؟。]$", cur[-1]["w"])):
            out_.append(cur); cur = []
        cur.append(w)
    if cur:
        out_.append(cur)
    return out_

def first_n(ph, n=3):
    return [norm(w["w"]) for w in ph[:n]]

def cmd_cuts(a):
    doc = json.load(open(a.words, encoding="utf-8"))
    lang = (doc.get("language") or "en")[:2]
    words = doc["words"]
    removed = []
    ranges = []
    if a.ranges:
        for part in a.ranges.split(","):
            s, e = part.split("-")
            ranges.append((float(s), float(e)))
        words = [w for w in words if any(s <= w["s"] and w["e"] <= e + 0.05 for s, e in ranges)]
    if a.fillers:
        keep = []
        for w in words:
            if is_filler(w, lang):
                removed.append({"why": "filler", "w": w["w"], "s": w["s"]})
            else:
                keep.append(w)
        words = keep
    if a.retakes:
        ph = phrases(words)
        drop = set()
        for i in range(len(ph) - 1):
            a3, b3 = first_n(ph[i]), first_n(ph[i + 1])
            # the speaker started the same line again: keep the later take
            if len(a3) >= 2 and len(b3) >= 2 and a3[:2] == b3[:2] and len(ph[i]) <= len(ph[i + 1]) + 3:
                drop.add(i)
                removed.append({"why": "retake", "text": " ".join(w["w"] for w in ph[i]), "s": ph[i][0]["s"]})
            # a phrase cut off mid-word ("I was goi-") followed by a restart
            elif ph[i][-1]["w"].endswith("-") or ph[i][-1]["w"].endswith("—"):
                drop.add(i)
                removed.append({"why": "cut-off", "text": " ".join(w["w"] for w in ph[i]), "s": ph[i][0]["s"]})
        words = [w for i, p in enumerate(ph) if i not in drop for w in p]
        # a word said twice in a row ("the the")
        dedup = []
        for w in words:
            if dedup and norm(w["w"]) == norm(dedup[-1]["w"]) and w["s"] - dedup[-1]["e"] < 0.6 and len(norm(w["w"])) > 0:
                removed.append({"why": "repeat", "w": w["w"], "s": w["s"]})
                dedup[-1] = w  # keep the second, it is usually the clean one
                continue
            dedup.append(w)
        words = dedup
    if not words:
        die("nothing left to keep - is there speech in this part?")
    # keep-segments: words joined while the pause between them is short
    segs = []
    cur = None
    for w in words:
        if cur and w["s"] - cur["e"] <= a.pause:
            cur["e"] = w["e"]; cur["words"].append(w)
        else:
            if cur:
                segs.append(cur)
            cur = {"s": w["s"], "e": w["e"], "words": [w]}
    segs.append(cur)
    dur = doc.get("duration") or segs[-1]["e"] + 1
    for i, s in enumerate(segs):
        lo = segs[i - 1]["e"] if i else 0.0
        hi = segs[i + 1]["s"] if i + 1 < len(segs) else dur
        s["s"] = round(max(lo, s["s"] - a.lead), 3)
        s["e"] = round(min(hi, s["e"] + a.tail), 3)
    kept = sum(s["e"] - s["s"] for s in segs)
    edl = {"source": doc["source"], "language": lang, "segments": segs, "kept": round(kept, 2),
           "original": round(dur, 2), "removed": removed}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=0)
    out({"ok": True, "out": os.path.abspath(a.out), "segments": len(segs), "kept_seconds": round(kept, 1),
         "original_seconds": round(dur, 1), "removed": len(removed),
         "removed_examples": removed[:12]})

# ---------------------------------------------------------------- captions (ASS)

LOOKS = {
    # name: (font, size%, primary, highlight, outline, box, upper)
    "bold":    {"font": "Arial Black", "size": 0.062, "fg": "FFFFFF", "hi": "FFD23F", "ol": 6, "box": False, "upper": True},
    "lime":    {"font": "Arial Black", "size": 0.060, "fg": "FFFFFF", "hi": "C6FF3D", "ol": 7, "box": False, "upper": True},
    "clean":   {"font": "Arial",       "size": 0.046, "fg": "FFFFFF", "hi": "FFFFFF", "ol": 0, "box": True,  "upper": False},
    "karaoke": {"font": "Arial Black", "size": 0.058, "fg": "FFFFFF", "hi": "3DE1FF", "ol": 5, "box": False, "upper": False},
    "minimal": {"font": "Arial",       "size": 0.050, "fg": "FFFFFF", "hi": "FFFFFF", "ol": 3, "box": False, "upper": False},
}
RTL_LANGS = {"fa", "ar", "ur", "he"}

def ass_color(hexrgb, alpha="00"):
    h = hexrgb.lstrip("#")
    return f"&H{alpha}{h[4:6]}{h[2:4]}{h[0:2]}".upper()

def ass_time(t):
    t = max(0, t)
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"

def ass_escape(s):
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")")

def caption_lines(words, max_words, max_chars):
    # "6" + "%" or a lone comma: glue to the word before
    glued = []
    for w in words:
        if glued and re.fullmatch(r"[%.,!?;:'’)\]،؟]+", w["w"]):
            glued[-1] = {**glued[-1], "w": glued[-1]["w"] + w["w"], "e": w["e"]}
        else:
            glued.append(dict(w))
    words = glued
    lines, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or sum(len(x["w"]) + 1 for x in cur) + len(w["w"]) > max_chars
                    or w["s"] - cur[-1]["e"] > 0.35 or re.search(r"[.!?,;:؟،]$", cur[-1]["w"])):
            lines.append(cur); cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines

def build_ass(path, W, H, timeline_words, look, accent, font, lang, hook, hook_dur, max_words, total):
    L = dict(LOOKS.get(look, LOOKS["bold"]))
    if accent:
        L["hi"] = accent.lstrip("#")
    if font:
        L["font"] = font
    rtl = lang in RTL_LANGS
    if rtl and not font:
        L["font"] = "Vazirmatn" if look != "clean" else "Tahoma"
        L["upper"] = False
    size = int(H * L["size"] * (1.15 if W > H else 1))
    mv = int(H * (0.24 if H > W else 0.10))
    box = 3 if L["box"] else 1
    back = ass_color("000000", "60") if L["box"] else ass_color("000000", "80")
    hook_size = int(size * 1.0)
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Cap,{L['font']},{size},{ass_color(L['fg'])},{ass_color(L['hi'])},{ass_color('000000')},{back},-1,0,0,0,100,100,0,0,{box},{L['ol'] if not L['box'] else 14},{0 if L['box'] else 2},2,{int(W*0.08)},{int(W*0.08)},{mv},1",
        f"Style: Hook,{L['font']},{hook_size},{ass_color('111111')},{ass_color('111111')},{ass_color(L['hi'])},{ass_color(L['hi'])},-1,0,0,0,100,100,0,0,3,{int(hook_size*0.30)},0,2,{int(W*0.05)},{int(W*0.05)},{int(H*(0.13 if H > W else 0.08))},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    hi = ass_color(L["hi"]); fg = ass_color(L["fg"])
    if hook:
        txt = ass_escape(hook.upper() if L["upper"] and not rtl else hook)
        lines.append(f"Dialogue: 2,{ass_time(0.05)},{ass_time(hook_dur)},Hook,,0,0,0,,{{\\fad(180,220)}}{txt}")
    if look != "none":
        for ln in caption_lines(timeline_words, max_words, 18 if H > W else 34):
            start = ln[0]["s"]
            if hook and start < hook_dur:
                continue  # the hook card owns the first seconds
            end = ln[-1]["e"]
            nxt = [w for w in timeline_words if w["s"] > end]
            end = min(end + 0.25, nxt[0]["s"] if nxt else total) if nxt else min(end + 0.4, total)
            toks = [ass_escape(w["w"].upper() if L["upper"] else w["w"]) for w in ln]
            if look == "karaoke":
                parts = []
                for k, w in enumerate(ln):
                    d = max(1, int(round((w["e"] - w["s"]) * 100)))
                    gap = int(round(((ln[k + 1]["s"] if k + 1 < len(ln) else w["e"]) - w["e"]) * 100))
                    parts.append(f"{{\\kf{d}}}{toks[k]}" + (f"{{\\k{gap}}}" if gap > 0 else "") + " ")
                lines.append(f"Dialogue: 1,{ass_time(start)},{ass_time(end)},Cap,,0,0,0,,{{\\fad(60,60)}}{''.join(parts).strip()}")
                continue
            # one event per word: the line stays, the spoken word lights up
            for k, w in enumerate(ln):
                ws = w["s"] if k else start
                we = ln[k + 1]["s"] if k + 1 < len(ln) else end
                if we <= ws:
                    continue
                txt = " ".join((f"{{\\c{hi}}}{t}{{\\c{fg}}}" if j == k and look not in ("clean", "minimal") else t) for j, t in enumerate(toks))
                pop = "{\\fscx92\\fscy92\\t(0,90,\\fscx100\\fscy100)}" if k == 0 and look in ("bold", "lime") else ""
                lines.append(f"Dialogue: 1,{ass_time(ws)},{ass_time(we)},Cap,,0,0,0,,{pop}{txt}")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")

# ---------------------------------------------------------------- music

MUSIC_BASE = "https://airadar.me/music/"
UA = {"User-Agent": "AIRadar-plugin/1.0 (+https://airadar.me/plugin/)"}

def fetch(url, dst=None):
    r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30)
    data = r.read()
    if dst:
        with open(dst, "wb") as f:
            f.write(data)
    return data

def fetch_music(choice, workdir, mood):
    """A local file, or one of AI Radar's CC0 tracks (https://airadar.me/music/)."""
    if not choice or choice == "none":
        return None
    if os.path.isfile(choice):
        return choice
    try:
        lib = json.loads(fetch(MUSIC_BASE + "library.json"))
    except Exception:
        return None
    ids = [t["id"] for t in lib]
    if choice in ids:
        pick = choice
    else:
        pool = [i for i in ids if i.startswith((mood or "lofi") + "-")] or ids
        pick = random.choice(pool)
    dst = os.path.join(workdir, pick + ".mp3")
    try:
        fetch(MUSIC_BASE + pick + ".mp3", dst)
    except Exception:
        return None
    return dst

# ---------------------------------------------------------------- render

ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080), "4:5": (1080, 1350)}

def even(x):
    return int(x) // 2 * 2

def shot_plan(n, punch, seed):
    """Camera per cut: wide / medium / close, never the same twice in a row, mostly medium."""
    rnd = random.Random(seed)
    zs = [1.0, punch, punch * 1.18]
    plan, last = [], None
    for i in range(n):
        opts = [z for z in zs if z != last]
        z = rnd.choices(opts, weights=[3 if z == 1.0 else 4 if z == punch else 1.5 for z in opts])[0]
        if i == 0:
            z = punch  # open a little close: the hook
        plan.append(z); last = z
    return plan

def cmd_render(a):
    need("ffmpeg")
    info = probe(a.video)
    edl = json.load(open(a.edl, encoding="utf-8"))
    segs = edl["segments"]
    lang = edl.get("language", "en")
    sw, sh = info["width"], info["height"]
    if a.aspect == "source":
        W, H = even(sw), even(sh)
    else:
        W, H = ASPECTS[a.aspect]
    if a.max_height and H > a.max_height:
        W, H = even(W * a.max_height / H), even(a.max_height)
    tar = W / H
    # base crop to the target shape around the speaker
    if sw / sh > tar:
        ch, cw = sh, sh * tar
    else:
        cw, ch = sw, sw / tar
    fx, fy = a.focus_x, a.focus_y
    zooms = shot_plan(len(segs), a.punch, a.seed) if a.punch > 1.0 else [1.0] * len(segs)
    work = tempfile.mkdtemp(prefix="arx_")
    inputs = ["-i", info["path"]]
    fc = []
    vlabels, alabels = [], []
    tl_words, t0 = [], 0.0
    for i, s in enumerate(segs):
        z = zooms[i]
        w, h = cw / z, ch / z
        x = min(max(fx * sw - w / 2, 0), sw - w)
        # keep the eyes at about a third from the top as we push in
        y = min(max(fy * sh - h * 0.38, 0), sh - h)
        d = s["e"] - s["s"]
        fc.append(f"[0:v]trim={s['s']:.3f}:{s['e']:.3f},setpts=PTS-STARTPTS,crop={even(w)}:{even(h)}:{int(x)}:{int(y)},"
                  f"scale={W}:{H}:flags=lanczos,setsar=1,fps={a.fps}[v{i}]")
        fade = min(0.012, d / 4)
        fc.append(f"[0:a]atrim={s['s']:.3f}:{s['e']:.3f},asetpts=PTS-STARTPTS,afade=t=in:d={fade:.3f},afade=t=out:st={max(0, d - fade):.3f}:d={fade:.3f}[a{i}]")
        vlabels.append(f"[v{i}]"); alabels.append(f"[a{i}]")
        for w_ in s["words"]:
            tl_words.append({"w": w_["w"], "s": round(t0 + w_["s"] - s["s"], 3), "e": round(t0 + w_["e"] - s["s"], 3)})
        t0 += d
    total = t0
    n = len(segs)
    fc.append("".join(f"{vlabels[i]}{alabels[i]}" for i in range(n)) + f"concat=n={n}:v=1:a=1[vc][ac]")
    vlast, alast = "[vc]", "[ac]"
    # cutaways: the user's own clips/photos over the speaker while the voice runs on
    inserts = json.load(open(a.inserts, encoding="utf-8")) if a.inserts else []
    for k, ins in enumerate(inserts):
        idx = 1 + k
        f = ins["file"]
        is_img = f.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
        inputs += (["-loop", "1", "-t", str(ins["dur"] + 0.5)] if is_img else []) + ["-i", f]
        at, du = float(ins["at"]), float(ins["dur"])
        src = float(ins.get("from", 0))
        push = "zoompan=z='min(1.0+on*0.0009,1.12)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=%dx%d:fps=%s," % (W, H, a.fps) if is_img else ""
        fc.append(f"[{idx}:v]trim={src:.3f}:{src + du:.3f},setpts=PTS-STARTPTS,scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},{push}setsar=1,fps={a.fps},"
                  f"format=yuva420p,fade=t=in:d=0.18:alpha=1,fade=t=out:st={max(0, du - 0.18):.3f}:d=0.18:alpha=1,setpts=PTS+{at:.3f}/TB[ins{k}]")
        fc.append(f"{vlast}[ins{k}]overlay=eof_action=pass:enable='between(t,{at:.3f},{at + du:.3f})'[vi{k}]")
        vlast = f"[vi{k}]"
    # captions + hook
    hook = a.hook or ""
    if a.captions != "none" or hook:
        ass = os.path.join(work, "cap.ass")
        build_ass(ass, W, H, tl_words, a.captions, a.accent, a.font, lang, hook, a.hook_seconds, a.words_per_line, total)
        fontsdir = f":fontsdir='{a.fonts_dir}'" if a.fonts_dir else ""
        fc.append(f"{vlast}subtitles=cap.ass{fontsdir}[vs]")
        vlast = "[vs]"
    fc.append(f"{vlast}format=yuv420p[vout]")
    # voice: clean-up chain, then music under it, then loudness
    voice = "highpass=f=75,lowpass=f=15000" + (",afftdn=nf=-28,acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=2" if a.clean_voice else "")
    fc.append(f"{alast}{voice}[vo]")
    music = fetch_music(a.music, work, a.mood) if a.music else None
    if music:
        mi = len([x for x in inputs if x == "-i"])
        inputs += ["-stream_loop", "-1", "-i", music]
        fc.append(f"[{mi}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,volume={a.music_db}dB,afade=t=in:d=0.8,afade=t=out:st={max(0, total - 1.8):.3f}:d=1.8[mu]")
        fc.append("[vo]asplit=2[vo1][vo2]")
        fc.append("[mu][vo2]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[mud]")
        fc.append("[vo1][mud]amix=inputs=2:duration=first:normalize=0[mx]")
        alast = "[mx]"
    else:
        alast = "[vo]"
    fc.append(f"{alast}loudnorm=I={a.lufs}:TP=-1.5:LRA=11,aresample=48000[aout]")
    script = os.path.join(work, "graph.txt")
    with open(script, "w", encoding="utf-8") as f:
        f.write(";\n".join(fc))
    outp = os.path.abspath(a.out)
    cmd = ["ffmpeg", "-y", "-v", "error", "-stats"] + inputs + ["-filter_complex_script", script, "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", a.preset, "-crf", str(a.crf), "-pix_fmt", "yuv420p", "-r", str(a.fps),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{total:.3f}", outp]
    run(cmd, cwd=work)
    shutil.rmtree(work, ignore_errors=True)
    out({"ok": True, "out": outp, "seconds": round(total, 2), "size": f"{W}x{H}", "cuts": n - 1,
         "shots": {"wide": zooms.count(1.0), "medium": zooms.count(a.punch), "close": len(zooms) - zooms.count(1.0) - zooms.count(a.punch)},
         "music": os.path.basename(music) if music else None, "captions": a.captions, "hook": hook or None})

# ---------------------------------------------------------------- review

def cmd_review(a):
    need("ffmpeg")
    info = probe(a.video)
    os.makedirs(a.out, exist_ok=True)
    d = info["duration"]
    cols = 6
    nfr = 18
    sheet = os.path.join(a.out, "contact_sheet.jpg")
    rate = nfr / max(d, 0.1)
    run(["ffmpeg", "-y", "-v", "error", "-i", info["path"], "-vf",
         f"fps={rate:.5f},scale=240:-2,tile={cols}x{math.ceil(nfr / cols)}:padding=4:color=black", "-frames:v", "1", sheet])
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", info["path"], "-vf", "blackdetect=d=0.4:pix_th=0.08,freezedetect=n=0.003:d=1.5",
                        "-af", "ebur128=framelog=quiet", "-f", "null", "-"], stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    log = p.stderr
    black = re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log)
    frozen = re.findall(r"freeze_start: ([\d.]+)", log)
    lufs = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
    peak = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", log)
    issues = []
    if black:
        issues.append(f"black frames at {', '.join(s for s, _ in black[:5])} s")
    if frozen:
        issues.append(f"picture frozen from {', '.join(frozen[:5])} s (fine if it is a still photo)")
    if lufs and not (-17 <= float(lufs[-1]) <= -11):
        issues.append(f"loudness {lufs[-1]} LUFS - social apps want about -14")
    if not info["audio"]:
        issues.append("no sound track")
    out({"ok": True, "video": info, "contact_sheet": sheet, "loudness_lufs": float(lufs[-1]) if lufs else None,
         "issues": issues, "next": "Open the contact sheet and look: framing, captions inside the frame, faces not cut off."})

# ---------------------------------------------------------------- auto

def cmd_auto(a):
    base = os.path.splitext(os.path.abspath(a.out))[0]
    words = base + ".words.json"
    edl = base + ".edl.json"
    ns = argparse.Namespace
    if not os.path.exists(words) or a.fresh:
        cmd_transcribe(ns(video=a.video, out=words, model=a.model, lang=a.lang))
    cmd_cuts(ns(words=words, out=edl, pause=a.pause, lead=0.06, tail=0.10, fillers=True, retakes=True, ranges=a.ranges))
    cmd_render(ns(video=a.video, edl=edl, out=a.out, aspect=a.aspect, focus_x=a.focus_x, focus_y=a.focus_y, punch=a.punch, seed=a.seed,
                  captions=a.captions, accent=a.accent, font=a.font, fonts_dir=a.fonts_dir, hook=a.hook, hook_seconds=a.hook_seconds,
                  words_per_line=a.words_per_line, music=a.music, mood=a.mood, music_db=a.music_db, clean_voice=a.clean_voice,
                  lufs=a.lufs, fps=a.fps, crf=a.crf, preset=a.preset, inserts=a.inserts, max_height=a.max_height))
    cmd_review(ns(video=a.out, out=base + "_review"))

# ---------------------------------------------------------------- cli

def render_args(p):
    p.add_argument("--aspect", default="9:16", choices=list(ASPECTS) + ["source"])
    p.add_argument("--focus-x", type=float, default=0.5, help="speaker's face across the width, 0..1")
    p.add_argument("--focus-y", type=float, default=0.40, help="height of the eyes, 0..1")
    p.add_argument("--punch", type=float, default=1.14, help="medium-shot zoom on cuts (1 = no camera changes)")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--captions", default="bold", choices=list(LOOKS) + ["none"])
    p.add_argument("--accent", default=None, help="#RRGGBB for the spoken word and the hook card")
    p.add_argument("--font", default=None)
    p.add_argument("--fonts-dir", default=None)
    p.add_argument("--hook", default=None, help="3-7 words shown in the first seconds")
    p.add_argument("--hook-seconds", type=float, default=2.6)
    p.add_argument("--words-per-line", type=int, default=3)
    p.add_argument("--music", default=None, help="a file, an AI Radar track id, 'airadar' for a random CC0 track, or none")
    p.add_argument("--mood", default="lofi", help="lofi | upbeat | epic | chill | funk | electro | phonk | rnb | happy | disco")
    p.add_argument("--music-db", type=float, default=-20)
    p.add_argument("--clean-voice", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--lufs", type=float, default=-14)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--crf", type=int, default=19)
    p.add_argument("--preset", default="medium")
    p.add_argument("--inserts", default=None, help='JSON file: [{"at": 4.2, "dur": 2.5, "file": "broll.mp4", "from": 0}]')
    p.add_argument("--max-height", type=int, default=None)

def main():
    ap = argparse.ArgumentParser(description="AI Radar local editor")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("probe"); p.add_argument("video")
    p = sp.add_parser("frames"); p.add_argument("video"); p.add_argument("--n", type=int, default=4); p.add_argument("--out", default="frames")
    p = sp.add_parser("transcribe"); p.add_argument("video"); p.add_argument("--out", default="words.json")
    p.add_argument("--model", default="small"); p.add_argument("--lang", default=None)
    p = sp.add_parser("cuts"); p.add_argument("words"); p.add_argument("--out", default="edl.json")
    p.add_argument("--pause", type=float, default=0.35); p.add_argument("--lead", type=float, default=0.06); p.add_argument("--tail", type=float, default=0.10)
    p.add_argument("--fillers", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--retakes", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--ranges", default=None, help="only these parts of the source, e.g. 12.5-41,63-80 (for shorts)")
    p = sp.add_parser("render"); p.add_argument("video"); p.add_argument("edl"); p.add_argument("--out", default="edit.mp4"); render_args(p)
    p = sp.add_parser("review"); p.add_argument("video"); p.add_argument("--out", default="review")
    p = sp.add_parser("auto"); p.add_argument("video"); p.add_argument("--out", default="edit.mp4"); render_args(p)
    p.add_argument("--model", default="small"); p.add_argument("--lang", default=None); p.add_argument("--pause", type=float, default=0.35)
    p.add_argument("--ranges", default=None); p.add_argument("--fresh", action="store_true")
    a = ap.parse_args()
    if a.cmd == "probe":
        out({"ok": True, **probe(a.video)})
    else:
        {"frames": cmd_frames, "transcribe": cmd_transcribe, "cuts": cmd_cuts, "render": cmd_render, "review": cmd_review, "auto": cmd_auto}[a.cmd](a)

if __name__ == "__main__":
    main()
