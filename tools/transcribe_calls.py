#!/usr/bin/env python3
"""Transcribe call recordings for Bhoomi Desk.

Turns every recording in a folder into text on your own computer (nothing is
uploaded) and writes one file, bhoomi-transcripts.json, that you import in
Bhoomi Desk with Leads -> Import calls.

Usage (Windows PowerShell):
    python transcribe_calls.py "D:\\code_local\\call-recordings"
    python transcribe_calls.py "D:\\code_local\\call-recordings" --language te --model large-v3

Run it again after adding new recordings: files already transcribed are skipped.
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

AUDIO_EXT = {".mp3", ".m4a", ".amr", ".wav", ".aac", ".ogg", ".opus", ".3gp", ".mp4", ".wma", ".flac", ".awb"}
OUT_NAME = "bhoomi-transcripts.json"


def file_key(path):
    st = os.stat(path)
    return f"{os.path.basename(path)}|{st.st_size}|{int(st.st_mtime)}"


def parse_filename(stem):
    """Pull phone number, contact name and call time out of typical recorder file names, e.g.
    'Call recording Ravi Kumar_201125_103000', '+919848012345_20251120103000', 'Ravi_20251120_103000'."""
    compact = re.sub(r"[\s()\-]", "", stem)
    phone = ""
    m = re.search(r"(?:\+?91|0)?([6-9]\d{9})(?!\d)", compact)
    if m:
        phone = m.group(1)
    when = None
    m = re.search(r"(20\d{2})[-_.]?(\d{2})[-_.]?(\d{2})(?:[-_. T]?(\d{2})[-_.:]?(\d{2})(?:[-_.:]?(\d{2}))?)?", stem)
    if m:
        try:
            when = dt.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4) or 0), int(m.group(5) or 0), int(m.group(6) or 0))
        except ValueError:
            when = None
    if when is None:
        m = re.search(r"(?<!\d)(\d{2})(\d{2})(\d{2})[-_ ](\d{2})(\d{2})(\d{2})(?!\d)", stem)
        if m:
            try:
                when = dt.datetime(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), int(m.group(6)))
            except ValueError:
                when = None
    name = re.sub(r"\+?\d[\d\s_\-.:]{5,}", " ", stem)
    name = re.sub(r"[_\-.@()]+", " ", name)
    name = re.sub(r"(?i)\b(call\s*recording|recording|call|rec|audio|voice|record)\b", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    if not re.search(r"[A-Za-z\u0C00-\u0C7F]{2,}", name):
        name = ""
    return phone, name, when


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("Missing package. Run:  pip install imageio-ffmpeg")


def decode(path, ffmpeg):
    """Decode any audio format to 16 kHz mono samples (avoids PyAV version problems)."""
    import numpy as np
    raw = subprocess.run([ffmpeg, "-nostdin", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def load_existing(out_path):
    if os.path.exists(out_path):
        try:
            with open(out_path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("calls"), list):
                return data
        except (OSError, ValueError):
            print(f"Warning: couldn't read {out_path}; starting a new file.")
    return {"tool": "bhoomi-desk-transcribe", "version": 1, "calls": []}


def save(out_path, data):
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, out_path)


def main():
    ap = argparse.ArgumentParser(description="Transcribe call recordings for Bhoomi Desk.")
    ap.add_argument("folder", help="Folder with the call recordings")
    ap.add_argument("--out", help=f"Output file (default: {OUT_NAME} inside the folder)")
    ap.add_argument("--model", default="large-v3", help="Speech model: large-v3 (default, best for Telugu) or large-v3-turbo (faster, weak at Telugu)")
    ap.add_argument("--language", default="te", help="Spoken language: te (default, also handles Telugu-English mix), en, or auto")
    ap.add_argument("--task", default="translate", choices=["translate", "transcribe"], help="translate (default): English text; transcribe: Telugu text")
    ap.add_argument("--limit", type=int, default=0, help="Stop after this many new files (0 = all)")
    ap.add_argument("--fake", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()

    folder = os.path.abspath(args.folder)
    if not os.path.isdir(folder):
        sys.exit(f"Folder not found: {folder}")
    out_path = os.path.abspath(args.out or os.path.join(folder, OUT_NAME))
    data = load_existing(out_path)
    done = {c.get("key") for c in data["calls"]}

    files = []
    for root, _dirs, names in os.walk(folder):
        for n in names:
            if os.path.splitext(n)[1].lower() in AUDIO_EXT:
                files.append(os.path.join(root, n))
    files.sort()
    todo = [p for p in files if file_key(p) not in done]
    if args.limit:
        todo = todo[: args.limit]
    print(f"Found {len(files)} recordings, {len(files) - len(todo)} already done, {len(todo)} to transcribe.")
    if not todo:
        print(f"Nothing new. Import {out_path} in Bhoomi Desk.")
        return

    model = None
    if not args.fake:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            sys.exit("Missing package. Run:  pip install faster-whisper imageio-ffmpeg")
        ffmpeg = ffmpeg_exe()
        print(f"Loading the '{args.model}' speech model (the first time it downloads, which can take a few minutes)...")
        model = WhisperModel(args.model, device="cpu", compute_type="int8")

    for i, path in enumerate(todo, 1):
        name = os.path.basename(path)
        stem = os.path.splitext(name)[0]
        phone, contact, when = parse_filename(stem)
        if when is None:
            when = dt.datetime.fromtimestamp(os.stat(path).st_mtime)
        print(f"[{i}/{len(todo)}] {name} ...", end=" ", flush=True)
        t0 = time.time()
        try:
            if args.fake:
                text, lang, dur = f"Fake transcript for {stem}. Customer wants a 200 sq yd plot in Chirala, budget 30 lakhs.", "en", 60.0
            else:
                audio = decode(path, ffmpeg)
                segments, info = model.transcribe(audio, language=None if args.language == "auto" else args.language, task=args.task, vad_filter=True, beam_size=5, condition_on_previous_text=False)
                text = "\n".join(s.text.strip() for s in segments).strip()
                lang, dur = info.language, round(len(audio) / 16000, 1)
        except Exception as e:  # keep going with the other files
            print(f"failed ({e})")
            continue
        data["calls"].append({
            "id": re.sub(r"[^A-Za-z0-9]", "", f"{stem}{int(os.stat(path).st_mtime)}")[-80:],
            "key": file_key(path),
            "file": name,
            "date": when.isoformat(timespec="minutes"),
            "phone": phone,
            "contact": contact,
            "durationSec": dur,
            "language": lang,
            "text": text,
        })
        save(out_path, data)
        print(f"done in {int(time.time() - t0)} s, {len(text)} characters")

    print(f"\nSaved {out_path}\nNext: open Bhoomi Desk -> Leads -> Import calls, and choose this file.")


if __name__ == "__main__":
    main()
