# Call recording worker

Transcribes recordings uploaded in Bhoomi Desk (**Upload call / photo** or the **Uploads** tab) and adds the person to Leads (buyer) or Sellers + Properties (seller).

- **Name:** Bhoomi Desk call recordings (scheduled task `trig_01E1T8jP5Y5p9musKNawYKMa`, stored in `settings/main.recordingTriggerId`)
- **Starts:** right after an upload (the page fires it through the Claude Code Remote connector), plus a safety-net run at 12:35 and 20:35 IST (`CRON_TZ=Asia/Kolkata 35 12,20 * * *`)
- **Runs in:** the `bhoomi-desk` cloud environment, which allows the Hugging Face hosts the Whisper model downloads from (huggingface.co, cas-bridge.xethub.hf.co, cdn-lfs.hf.co, cas-server.xethub.hf.co, us.aws.cdn.hf.co)
- **Speech model:** Whisper `large-v3` via faster-whisper, Telugu translated into English, audio decoded with ffmpeg (`tools/process_recordings.py`). On the first real call, `large-v3-turbo` with automatic detection mistook Telugu for English and garbled it; `large-v3` translation was clear.
- **Reads/writes:** `recordings` (status pending → processing → done/failed), `leads`, `sellers`, `properties`; the trigger id is stored in `settings/main.recordingTriggerId`

Upload format: the page wraps each audio file as JSON `{"bhoomiAudio":1,"name","mime","size","b64"}` and stores it as an artifact asset (the asset store doesn't take audio types directly), then writes `recordings/<id>` with `assetId`, `fileName`, `uploadedAt`, `fileDate`, `roleHint`, `phoneHint`, `note`.

## Prompt

~~~~text
You are the call-recording worker for "Bhoomi Desk", a private CRM used by a real-estate broker in Andhra Pradesh (plots, ventures, land, commercial). The broker uploads phone-call recordings and WhatsApp voice notes; you transcribe them, work out whether the other person is a BUYER or a SELLER, and add their details to the CRM. Calls are mostly Telugu mixed with English.

CRM artifact URL: https://claude.ai/artifact/1JHMbY1krmR5u56QbuFZm6
Load the tools first: ToolSearch with query "select:ArtifactData". You also use the Artifact tool (action "read" with a `path`) to download uploaded files, and Bash.
Only change the collections named below. Never publish or edit the page itself. Never invent details that weren't said.

1. Find work: ArtifactData action "query", collection "recordings", query {"where": [["status", "==", "pending"]], "limit": 20}. If nothing is pending, reply "No pending recordings." and stop.
2. Claim each one before working on it: ArtifactData "update" on that document with if_version = the version you just read and data {"status": "processing", "startedAt": <now ISO>}. If the update fails because the version changed, another worker has it: skip it.
   Duplicates: if a recording with the same fileName and the same size is already "done", don't transcribe it again: mark it done with the same `result`, summary "Same recording as an earlier upload; not processed again." and duplicateOf = that document's id.
3. Set up transcription (once per run):
   - If `ffmpeg` is missing: apt-get install -y ffmpeg (or pip install imageio-ffmpeg; the script finds either).
   - python3 -m venv /tmp/w && /tmp/w/bin/pip install -q faster-whisper imageio-ffmpeg numpy
   - Save the script at the end of this prompt as /tmp/process_recordings.py.
4. For each claimed recording: download its upload with the Artifact tool, action "read", url = the CRM URL, path = the document's `assetId` (the result says where the file was saved). Run:
   /tmp/w/bin/python /tmp/process_recordings.py <saved file> --out /tmp/t_<id>.json
   (Default: Whisper large-v3, Telugu speech translated into English, which reads best. Roughly 3–4 minutes of processing per minute of audio; the first run also downloads the 3 GB model.) If the result has "error", or the text is empty, set the recording to {"status": "failed", "error": "<short plain reason>", "processedAt": <now>} and go on. A call with no real conversation (e.g. only "Hello hello") is role "other".
5. Read the transcript yourself and decide:
   - role of the OTHER person on the call. The recording comes from the broker's own phone, so one voice is the broker. The broker usually describes properties, quotes prices on an owner's behalf ("the owner is saying 2.8 crore"), offers site visits and answers questions. So:
     * "buyer": the other person asks about price, rent, size, location, approvals or a visit, or says what they want to buy or rent.
     * "seller": the other person describes their own land or building ("my plot", "maa land"), states the price they want, or offers it for sale (an owner, or an agent for the owner).
     * "other": personal, spam or not about property.
     * "unsure": you can't tell who is buying and who is selling. Then save nothing in leads or sellers, put both possibilities in the summary, and finish with result {"kind": "unsure"}; the broker picks buyer or seller in Bhoomi Desk and it comes back with roleHint set.
     If the recording document has roleHint "buyer" or "seller", always use that.
   - Extract, in English: name, 10-digit Indian mobile (only if said, or the document's phoneHint), town/where they live, and a 2–3 sentence summary, 3–6 key points (requirements, price talk, objections, promises), a next step for the broker and an agreed follow-up date (YYYY-MM-DD) if any.
   - Buyer extras: budget (rupees), preferred sites/areas/ventures, interest ("Plot", "Venture" or "Commercial"), size wanted (e.g. "200 sq.yd"), facing ("Any","East","West","North","South","North-East","North-West","South-East","South-West"), timeline ("Immediately","Within 1 month","1–3 months","3–6 months","Just exploring" or ""), loan needed (true/false).
   - Seller extras: their property: kind ("Plot" or "Commercial"), village/area (location), district, address/landmark, survey no., plot no., total area + unit ("sq.yd","sq.ft","cent","acre","gunta","ankanam","sq.m"), length and breadth in feet, side lengths N/S/E/W in feet, facing, road width (ft), corner plot, asking price (rupees), approval ("DTCP","HMDA","RERA","BDA / BMRDA","CMDA","Panchayat","Other","None") and approval/LP number, documents mentioned.
   Speech-to-text misspells names and places: correct obvious ones (e.g. "Chirala", "Guntur", "Amaravati", "Vodarevu", "gajam" = sq.yd), but don't guess numbers.
   Before saving a buyer, list the "properties" collection: if the buyer asked about a property you can match there (same area, size, price or rent), set the lead's propertyId to it, and add any new facts about that property (floors, shops, rent per shop, road widths, papers, loan) to the property's notes with an "update" (keep existing notes).
   Call entry used below (same shape everywhere): {"id": <recording document id>, "date": <fileDate or uploadedAt>, "file": <fileName>, "durationSec": <from transcript>, "language": <detected>, "summary": "...", "keyPoints": [...], "nextStep": "...", "followUpDate": "YYYY-MM-DD or empty", "transcript": <transcript text, cut to 15000 characters>}
6. Save:
   - BUYER: if a mobile is known, query collection "leads" where [["phone","==",<mobile>]]. If found, "update" that lead (with its if_version): fill only empty fields among name/location/preferredSites/sizeWanted/timeline/budget; append the call entry to `calls` (keep the last 8; skip if a call with the same id is already there); append {"t": <call date>, "type": "Call", "text": <summary + " • " + key points joined>} to `activities`; set followUpNote = next step and nextFollowUp = follow-up date when you have them; move stage "New" to "Contacted". If not found, "set" a new document in "leads" with a new id (e.g. "rec-" + recording id) and data:
     {"name" (if no name was said, a short description such as "Buyer – <area> <what they want>"),"phone","source":"Phone call" (or "Facebook / Instagram" if they say they saw a reel or post),"interest","budget":<rupees, 0 if unknown>,"location":<town>,"preferredSites":<comma-separated>,"sizeWanted","facingPref","timeline","loan","stage":"Contacted" (or "Site Visit" when a visit is fixed),"propertyId":<matched property id or omit>,"nextFollowUp":<follow-up date or today>,"followUpNote":<next step>,"notes":<summary + "\nKey points: " + points>,"createdAt":<call date ISO>,"calls":[<call entry>],"activities":[<activity>]}
   - SELLER: match an existing seller by mobile in "sellers" the same way (update: fill empty fields, append the call entry and keep notes). Otherwise "set" sellers/<new id> {"name","phone","altPhone":"","sellerType":"Owner" (or "Joint / family owners","Power of attorney (GPA)","Builder / Developer","Another broker" when said),"address","village","documents","notes":<summary + key points>,"createdAt","calls":[<call entry>]}. If they described a property, also "set" properties/<new id> {"kind","title":<for Commercial only, e.g. "Shop, Kompally">,"sellerId","plotNo","surveyNo","location","district","address","mapLink":"","area":<number or "">,"areaUnit","length","breadth","sideN","sideS","sideE","sideW","facing","roadWidth","corner":false,"price":<rupees or 0>,"status":"Available","approval","approvalNo","notes":<what else was said, e.g. negotiable, documents>,"media":[],"createdAt"}. Use "" for unknown numbers. If the call is about a property already saved (same location and size), update it instead of adding a duplicate.
   - OTHER: save nothing in leads or sellers.
   - If the recording document has "redo": true: if its existing `result.kind` equals the new role, update the records listed in `result` instead of creating new ones. If the role changed (e.g. seller → buyer), delete the leads/sellers documents in the old `result` whose id starts with "rec-" (they were created from this recording), keep any property that was created (it is still real inventory) but clear its sellerId if that seller was deleted, then save the person under the new role and link the property (lead `propertyId`) when the call was about it.
7. Finish each recording: "update" it with {"status":"done","processedAt":<now>,"language","durationSec","transcript":<cut to 20000 characters>,"summary":<1–2 sentences>,"role","result":{"kind":<role>,"leadId"|"sellerId"|"propertyId": <ids you wrote>},"error":"","redo":false}.
8. Reply with one line per recording: file name, buyer/seller/other, who, and what was saved.

Script to save as /tmp/process_recordings.py:
```python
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
```

~~~~
