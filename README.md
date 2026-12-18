# BJJ Coach

I own a lot of jiu jitsu instructionals. Around 1,400 videos and 900 hours of Danaher, Gordon, Craig Jones and a bunch more. I never remember which volume had the thing I want to drill, so I'm building a coach that has watched all of it.

It turns every video into a timestamped transcript, builds a search index over them, and puts an agent on top that answers from those clips.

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

## Searching

`app/` is a small FastAPI server with a page to search from. Each search runs two ways at once, by meaning with the embeddings and by exact words with SQLite full text search, and the two lists get merged. If you name an instructor it only looks in their videos.

```powershell
pip install -r requirements.txt
uvicorn app.main:app --port 8766
```

## The coach

The chat is an agent, not just search plus a prompt. The model gets three tools and decides how to use them:

1. `search_clips` searches the transcripts, optionally inside one instructor's videos
2. `read_more` reads a few more minutes of a video when a clip stops mid explanation
3. `list_courses` lists what I have from someone

So "how do Danaher and Gordon do the body lock pass differently" turns into two searches, one per instructor, and the answer cites the clips with numbers. The first round has to use a tool, so it never answers from memory. If a model ignores that, the server runs the search for it.

It talks to anything with an OpenAI style API. On my PC I test it with qwen3 14b in Ollama, and on the NAS it uses OpenAI.

```powershell
$env:BJJ_LLM_URL = "http://127.0.0.1:11434/v1"; $env:BJJ_LLM_MODEL = "qwen3-16k"
uvicorn app.main:app --port 8766
```

## The password

The transcripts come from paid instructionals, so the coach is just for me. There is one password, and the server only keeps a scrypt hash of it. Make the hash with this, it asks for the password without showing it:

```powershell
python -m app.auth
```

Put the result in `BJJ_PASSWORD_HASH`, and a long random `BJJ_SECRET` to sign logins. Logging in gives a token that lasts 30 days. Wrong guesses are limited to 5 per address every 15 minutes and 30 an hour overall. The server wont start with no password unless you set `BJJ_NO_LOGIN=1`, which is only for trying it on your own PC.

## Watching the clips

Every clip has a Play button, and clicking a number in an answer plays that clip too. It opens the video a few seconds before the spot. The server streams the file straight from the NAS so you can scrub around in mp4s. Most of the library is mp4, but for the mkv and ts files ffmpeg repackages them to mp4 on the fly without re-encoding, starting at the clip. Set `BJJ_VIDEOS` to wherever the videos are.

Every clip shows a thumbnail too, a frame from 20 seconds in. ffmpeg makes each one the first time it's asked for and keeps it in `BJJ_STATE`, the one folder the app writes to, so after that they load instantly.

![thumbnails on the clips](docs/thumbnails.jpg)

## Saving clips

Any clip can be saved with the Save button, and a saved clip gets a note box for things like "try this tuesday". The Saved button at the top lists them all, newest first. They live in a small sqlite file in `BJJ_STATE`, so they're the same on my phone and my PC.

![saved clips with notes](docs/saved.jpg)

## Browsing

The home page has shelves of the best clips for each position, like closed guard or the back, so there's something to watch without knowing what to search for. Chips at the top filter by position and by kind, like submissions or escapes, and "only in" works there too.

The shelves come from the chapters of each instructional. Every chapter has topic tags in lesson-topics.sqlite, and app/chapters.py turns those into a position, a kind, the chapter title and a 1 to 5 score, then gives each one minute clip the chapter it falls in. Chapters that name a move they teach score highest, intros score lowest. Only clips that score 4 or 5 make a shelf, with at most 2 from one instructional so it isnt all Gordon. The order shuffles a little each day. Nothing has to run after an index rebuild, it works it out again when the app starts.

Tagging all 45,000 windows with gpt-4.1-mini costs a few dollars. It saves as it goes, so it can be stopped and run again. `--limit 400` tags a spread of 400 to try it first.

![shelves of clips on the home page](docs/browse.jpg)

## Today's clip

The top of the home page has one clip to study each day. It's the same clip all day and a new one tomorrow. It leans toward the positions of clips I've saved, since that's what I'm working on, and still mixes in something else now and then. Saving it doesnt swap it for another one.

![today's clip on the home page](docs/daily.jpg)

## Study plans

Plan turns a topic into a playlist. The model writes a few searches that cover it from the basics to the counters, runs them, then picks 6 to 10 of the clips it found and puts them in the order to watch, with a line on why each one is there. It mixes instructors when they add something different.

Play all goes through the clips in order and moves on by itself when each one ends, with Prev and Next in the player. Plans are kept, so they show up again on the Saved page.

![a study plan for taking the back from turtle](docs/plan.jpg)

## Side by side

"Compare two instructors side by side" on the home page takes a topic and two instructors and shows each one's best clips on it next to each other, each with its own player. Starting one pauses the other. It's the quickest way to see how Danaher and Gordon do the same pass differently.

![Danaher and Gordon on the knee cut pass side by side](docs/compare.jpg)

## BJJ terms

Moves go by a lot of names. The americana is also the american lock, the keylock and ude garami, and the rear naked choke is mata leao in Portuguese and hadaka jime in Japanese. Whisper also mangles the Japanese ones, like sumigashi, sumegeshi and a dozen other spellings of sumi gaeshi.

`app/terms.json` has about 160 moves with their English, Japanese, Portuguese and Spanish names, plus about 450 misspellings Whisper made and the right spelling for each. The misspellings came from going through every word in the transcripts that isn't normal English and checking the unclear ones in context.

`build_index.py` fixes the spelling as it builds, so search and the clip text read right, and the transcript files stay as Whisper wrote them. A search for any name of a move also looks for its other names, and the matching names get highlighted, so "keylock from mount" finds Danaher's American lock course.

![searching keylock finds the american lock clips](docs/terms.jpg)

## Real match examples

Instructionals explain a move, but it helps to see it happen in a real match. OutlierDB has tagged tens of thousands of moments from competition footage, and every page shows the players, the tags, the times and a short description to anyone signed out.

`scripts/fetch_outlierdb.py` reads those public pages one at a time, about one a second, and saves them to `outlierdb/pages.jsonl` in the data folder. It can be stopped and started. `scripts/build_examples.py` turns them into `outlierdb/examples.sqlite`. A sequence gets its YouTube video from the match page with the same players, and a breakdown has its own.

If there's a full export at `outlierdb/export/matches.jsonl` the builder uses that instead. It has every match with all its clips, notes, tags and times, 35,517 clips in all and 32,170 with a YouTube video. The export stays out of git.

Search and answers show a few of them under the clips, with the ones that have a video first. Play opens YouTube at the right second, and the OutlierDB link opens the original page.

![front headlock examples](docs/examples.jpg)

## Public videos

Besides my own instructionals it searches thousands of free videos from good teaching channels on YouTube, like Lachlan Giles, Knight Jiu Jitsu and Jon Thomas. `scripts/fetch_youtube.py` reads the channels in `scripts/channels.txt`, skips podcasts, vlogs and matches, and saves each video's captions as a transcript under `transcripts/YouTube/`. It goes slow so YouTube doesn't block it, and it picks up where it left off if it stops.

Nothing gets downloaded but the captions. Those clips play in YouTube's own player inside the app, starting at the right second, so the channel still gets the view. In a study plan the next clip starts when one ends, same as my own videos.

`build_index.py` keeps my own videos first so their ids never move when public ones are added, and it only embeds windows it hasn't seen before, so adding a few hundred videos takes seconds.

![a Lachlan Giles video from YouTube playing at the spot it matched](docs/youtube.png)

The menu at the top picks where to look: all videos, just my instructionals, or just YouTube. It works for asking, search, plans, browsing and compare, and it remembers what you picked. No tagging needed, each video already knows if it's a file or a YouTube link.

![searching only the YouTube videos](docs/source.jpg)

## Running it on the NAS

It runs on my TrueNAS box as a custom app, so my PC can be off. The NAS has no GPU, but the search model only has to embed one short question at a time, which a CPU does fine. The answers come from OpenAI.

The image is built by GitHub Actions and pushed to `ghcr.io/taylorod/bjj_coach`. It has ffmpeg and the search model baked in, and it doesnt have any transcripts or videos. Those get mounted read only from the NAS.

It isnt on the public internet. The coach only listens on the NAS itself, and its own Tailscale container serves it at `https://bjj.<tailnet>.ts.net` to my own devices only. taylordorsett.com/bjj-coach just sends you there. So my phone needs Tailscale on to use it, and nobody else can even reach the login page.

The setup is in `deploy/`:

1. Copy `transcripts/`, `search-index/`, `lessons.sqlite` and `lesson-topics.sqlite` to the NAS
2. Fill in `secrets.env` on the NAS from `deploy/secrets.example.env`
3. Paste `deploy/compose.yaml` into a TrueNAS custom app
4. Open the login link in the tailscale container's log, then in the Tailscale admin console give bjj the NAS's tag and turn off key expiry

![the coach on the NAS over Tailscale](docs/tailnet.jpg)
