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

## Process the library

Run `python -m scripts.batch_lessons` from the repo root with BJJ_DATA set. Use `--limit 3` for a small run or `--first "Body Lock"` to put matching filenames first.

One local worker handles the queue. On Windows it asks the PC to stay awake during the run. The screen can still turn off. The script skips YouTube and videos already saved with speech. It tries smaller groups of lines when the model returns invalid chapter numbers. A partial video only covers the speech we have.

Progress goes to `lesson-progress.jsonl` under BJJ_DATA. To pause after the current video, create a file named `pause-lessons` there. Remove that file and run the same command to resume. The script also stops after five consecutive errors. Check the log and local Ollama before restarting. A reboot requires a restart of the command.

Each successful video commits separately to `lessons.sqlite`. Keep the database and log private. Check the results before copying the database to the NAS.

## Use the competition tags on lessons

Run `python -m scripts.lesson_tags` with the local vocabulary in `BJJ_DATA/outlierdb/tags.txt`. Each line has a tag and a clip count separated by a tab. Use `--follow` while the chapter queue is running to scan new chapters every three minutes and once more when the queue stops.

The scan runs on the CPU. It checks words and move aliases in the speech, then ranks them by the chapter title, description, original tags and repeated mentions. It keeps up to six matches with the phrase that supported each one. A mention can still be a comparison or a defense. Unclassified chapters keep their original search terms.

Copy `lesson-tags.sqlite` alongside the matching `lessons.sqlite` after the scan. Coach can use the original chapters without that file. Both files and the tag list stay outside git.
