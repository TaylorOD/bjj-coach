# BJJ Coach

I own a lot of jiu jitsu instructionals. Around 1,400 videos and 900 hours of Danaher, Gordon, Craig Jones and a bunch more. I never remember which volume had the thing I want to drill, so I'm building a coach that has watched all of it.

Right now this repo is the first step. It turns every video into a timestamped transcript and builds a search index over them.

## How it works so far

1. `scripts/transcribe.py` runs Whisper large v3 on my 5080 and writes one text file per video with a time on every line. It read the whole library in about 11 hours.
2. `scripts/build_index.py` cuts the transcripts into one minute windows, saves them in SQLite with a keyword index, and makes an embedding for each window with `bge-large-en-v1.5`.

The videos, transcripts and index never go in this repo. They're paid instructionals, so they stay on my NAS. Everything the scripts make goes in a data folder you point at with `BJJ_DATA`.

## Running it

```powershell
$env:BJJ_DATA = "C:\path\to\data"
python scripts/transcribe.py --library "M:\bjj"
python scripts/build_index.py
```
