# Draft technique chapters

This reads an existing transcript and asks local Ollama to pick the lines where each technique starts and ends. The times come from those lines. A move can start halfway through a line, so check the draft against the video.

From the repo root with BJJ_DATA set and qwen3-16k installed in Ollama, run

```powershell
python -m scripts.build_lessons --video "Instructor/Course/Volume 1.mp4.txt"
python -m scripts.build_lessons --search "body lock pass"
```

Use a path inside the transcripts folder. The script skips the YouTube library and only talks to Ollama on this PC. It writes titles, descriptions, tags and times in seconds to BJJ_DATA/lessons.sqlite. Keep that file with the private transcripts.

Search looks through the draft titles, descriptions and tags and includes other names from the move dictionary. It returns up to 20 results. Running the same video again replaces just its drafts. Failed or empty results leave the previous draft alone.

The app still uses the original clips for answers, saved notes and plans. Matching the drafts to competition examples and owned course links is separate work.
