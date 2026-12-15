# Call recordings → Bhoomi Desk

`transcribe_calls.py` turns the call recordings in a folder on your computer into text. Everything runs on your computer; the audio is never uploaded. It writes one file, `bhoomi-transcripts.json`, which you import in Bhoomi Desk (**Leads → Import calls**). Claude then picks out each customer's name, town, mobile, budget, preferred sites, size, facing and timeline, and saves the conversation summary and full transcript on the lead.

## One-time setup (Windows)

1. Install **Python 3.11 or newer** from https://www.python.org/downloads/. On the first installer screen, tick **"Add python.exe to PATH"**.
2. Open **PowerShell** and install the speech-to-text package:

   ```powershell
   pip install faster-whisper imageio-ffmpeg
   ```

3. Get this project (if you haven't): `git clone https://github.com/sivarama835/bhoomi-desk.git` inside `D:\code_local`.

## Each time you have new recordings

1. Copy the recordings into one folder, for example `D:\code_local\call-recordings`. Most Android recorders save `.m4a`, `.mp3` or `.amr` files; all of these work. Keep the original file names: they often contain the mobile number and call time, which the program reads.
2. In PowerShell:

   ```powershell
   cd D:\code_local\bhoomi-desk\tools
   python transcribe_calls.py "D:\code_local\call-recordings"
   ```

   - The language is detected per call, which works best for Telugu-English mix (Telugu often comes out in English letters, which Claude reads fine). Add `--language te` only if you want Telugu script.
   - The first run downloads the speech model (about 1.6 GB), once.
   - Speed: roughly 1–2× the call length on a normal laptop with the default `large-v3-turbo` model. Use `--model small` for faster but rougher text.
   - Running it again later only processes new recordings.
3. Open Bhoomi Desk → **Leads** → **Import calls** → **Choose transcripts file**, pick `D:\code_local\call-recordings\bhoomi-transcripts.json`, and press **Read calls**.
4. Check the list, untick anything that isn't a customer call, and press **Save**. A call from a mobile number already in Bhoomi Desk is added to that lead; others become new leads in the **Contacted** stage.

Up to 40 calls are read per import; import the same file again for the next 40 (already-imported calls are skipped).

## Notes

- Keep the recordings folder and `bhoomi-transcripts.json` **out of the GitHub repository**: the repository is public and these contain customers' conversations. The project's `.gitignore` already ignores `bhoomi-transcripts.json` and `call-recordings/` if you put them inside the project folder.
- Speech-to-text makes mistakes with names and places. Check names and numbers in the review screen before saving.
- Let customers know calls may be recorded.
