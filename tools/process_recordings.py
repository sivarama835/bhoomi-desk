#!/usr/bin/env python3
"""Transcribe recordings uploaded to Bhoomi Desk (used by the cloud worker).

Each input is either an audio file (m4a, mp3, amr, aac, 3gp, opus, ogg, wav, ...) or the
JSON wrapper Bhoomi Desk uploads ({"bhoomiAudio": 1, "name", "mime", "b64"}).
Prints one JSON object: {"results": [{"input", "name", "durationSec", "language", "text"} | {"input", "error"}]}.

    pip install faster-whisper imageio-ffmpeg
    python process_recordings.py upload1.json upload2.m4a --out transcripts.json
"""
import argparse, base64, json, os, shutil, subprocess, sys, tempfile, time


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("ffmpeg not found. Run:  pip install imageio-ffmpeg")


def unwrap(path, tmpdir):
    """Return (audio_path, display_name) for an audio file or a Bhoomi Desk JSON wrapper."""
    with open(path, "rb") as f:
        head = f.read(64).lstrip()
    if not head.startswith(b"{"):
        return path, os.path.basename(path)
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict) or "b64" not in d:
        raise ValueError("not a Bhoomi Desk audio upload")
    name = os.path.basename(str(d.get("name") or "recording"))
    ext = os.path.splitext(name)[1] or ".audio"
    out = os.path.join(tmpdir, "rec" + ext)
    with open(out, "wb") as f:
        f.write(base64.b64decode(d["b64"]))
    return out, name


def decode(path, ffmpeg):
    import numpy as np
    raw = subprocess.run([ffmpeg, "-nostdin", "-loglevel", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--model", default="large-v3", help="large-v3 (default, best for Telugu) or large-v3-turbo (faster, weak at Telugu)")
    ap.add_argument("--language", default="te", help="Spoken language; te (default) also handles Telugu-English mix. Use 'auto' to detect.")
    ap.add_argument("--task", default="translate", choices=["translate", "transcribe"], help="translate (default): English text, best for reading the details; transcribe: text in the spoken language")
    ap.add_argument("--with-telugu", action="store_true", help="Also add the Telugu-script transcript (doubles the time)")
    args = ap.parse_args()
    from faster_whisper import WhisperModel
    ffmpeg = ffmpeg_exe()
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        for p in args.inputs:
            t0 = time.time()
            try:
                audio_path, name = unwrap(p, tmp)
                audio = decode(audio_path, ffmpeg)
                if not len(audio):
                    raise ValueError("no audio found in the file")
                lang = None if args.language in (None, "", "auto") else args.language
                opts = dict(language=lang, vad_filter=True, beam_size=5, condition_on_previous_text=False)
                segs, info = model.transcribe(audio, task=args.task, **opts)
                text = "\n".join(s.text.strip() for s in segs).strip()
                item = {"input": p, "name": name, "durationSec": round(len(audio) / 16000, 1), "language": info.language, "task": args.task, "text": text}
                if args.with_telugu and args.task == "translate":
                    segs2, _ = model.transcribe(audio, task="transcribe", **opts)
                    item["teluguText"] = "\n".join(s.text.strip() for s in segs2).strip()
                results.append(item)
                print(f"{name}: {len(audio) / 16000:.0f}s audio, {info.language}, {len(text)} chars in {time.time() - t0:.0f}s", file=sys.stderr)
            except Exception as e:
                results.append({"input": p, "error": str(e)[:300]})
                print(f"{p}: failed: {e}", file=sys.stderr)
    out = json.dumps({"results": results}, ensure_ascii=False, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)
    else:
        print(out)


if __name__ == "__main__":
    main()
