# Draft technique chapters

This reads an existing transcript and asks local Ollama to pick the lines where each technique starts and ends. The times come from those lines. A move can start halfway through a line, so check the draft against the video.

From the repo root with BJJ_DATA set and qwen3-16k installed in Ollama, run

```powershell
python -m scripts.build_lessons --video "Instructor/Course/Volume 1.mp4.txt"
python -m scripts.build_lessons --search "body lock pass"
```

Use a path inside the transcripts folder. The script skips the YouTube library and only talks to Ollama on this PC. It writes titles, descriptions, tags and times in seconds to BJJ_DATA/lessons.sqlite. Keep that file with the private transcripts.

Search looks through the draft titles, descriptions and tags and includes other names from the move dictionary. It returns up to 20 results. Running the same video again replaces just its drafts. Failed or empty results leave the previous draft alone.

Coach can cite chapters that have supporting transcript lines. Rebuild any older drafts once to include that speech. Copy lessons.sqlite into the app data folder alongside search-index. The original window IDs still work for saved clips and plans.

For competition questions the coach can search outlierdb/examples.sqlite too. Try asking how an instructor teaches a move and where they used it in competition. Only playable YouTube matches are included. A name in the match title by itself is not enough when searching for the athlete doing the move. Generic notes like "the top player" can be missed. The notes describe attempts too, so check the outcome in the video.

The local chapter builder uses Ollama. When the app answers a question, relevant speech and match notes go to the same model configured for Coach chat.
