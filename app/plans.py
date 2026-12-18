"""Study plans: an ordered playlist of clips across instructors for one topic.

The model first turns the topic into a few searches that cover it from basics to details,
then picks and orders clips from what those searches found, with a line on why each one is there.
Then a few live examples from real matches, and a drill to practice it. Clips it didnt pick are kept
as spares, so one bad step can be swapped without making the whole plan again.
"""
import json

from .index import stamp

QUERIES = """You plan jiu jitsu study sessions from the user's library of instructional videos.
Turn the topic into 3 to 6 searches that together teach it in order: the basic setup or position first,
then the main technique, then details and common problems, then what to do when they defend or counter.
Write each search like a coach describing the moment, for example: getting the underhook from bottom half guard.
Keep the user's side of the position. Answer with JSON only: {"title": "a short plan title", "searches": ["...", ...]}"""

ORDER = """You build a study plan from clips of the user's instructional videos. Each clip is a one minute transcript.
Pick 6 to 10 clips that teach the topic best, in the order to watch them, basics first. Mix instructors when they
add something different, and skip clips that repeat each other or are intro and chit chat.
For each pick give a short title for what it teaches and one short sentence on why it's in the plan.
Write the sentence like a coach, and dont start it with "This clip".
The transcripts are speech to text, so names and terms can be misspelled. Use the right spelling.
Then give one partner drill to practice it: where it starts, what each partner does, how many reps and how hard
the partner resists. Two or three sentences, built from what the clips teach.
Answer with JSON only: {"title": "...", "steps": [{"clip": 3, "title": "...", "why": "..."}, ...], "drill": "..."}"""

EXAMPLES = 3  # live examples in a plan
SPARES = 8  # kept back of each kind for swaps


def example_step(hit):
    note = hit.get("text") or ""
    return {**hit, "title": hit.get("video") or "In competition",
            "why": note[:200] + ("..." if len(note) > 200 else "")}


def ask_json(coach, system, user):
    r = coach.client.chat.completions.create(model=coach.model, temperature=0.2,
                                             response_format={"type": "json_object"},
                                             messages=[{"role": "system", "content": system},
                                                       {"role": "user", "content": user}], **coach.extra)
    text = r.choices[0].message.content
    return json.loads(text[text.find("{"):text.rfind("}") + 1])


def make_plan(coach, topic, only="", source=""):
    """Yields what it's doing as it goes, then the finished plan."""
    yield {"status": "planning the searches"}
    q = ask_json(coach, QUERIES, topic + (f"\n(Only courses with \"{only}\" in the name.)" if only else ""))
    searches = [s for s in q.get("searches", []) if isinstance(s, str) and s.strip()][:6] or [topic]

    pool, seen = [], set()
    for s in searches:
        yield {"status": f"searching: {s}"}
        for hit in coach.index.search(s, only, n=8, source=source)[:6]:
            if hit["id"] not in seen:
                seen.add(hit["id"])
                pool.append(hit)
    if not pool:
        yield {"error": "nothing in the library matched that topic"}
        return

    yield {"status": f"picking the order from {len(pool)} clips"}
    listing = "\n\n".join(f"clip {i + 1} ({h['course']}, {stamp(h['start'])}):\n{h['text'][:1000]}"
                          for i, h in enumerate(pool))
    plan = ask_json(coach, ORDER, f"Topic: {topic}\n\n{listing}")
    steps, used = [], set()
    for s in plan.get("steps", []):
        try:
            n = int(s["clip"]) - 1
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= n < len(pool) and n not in used:
            used.add(n)
            steps.append({**pool[n], "title": str(s.get("title", ""))[:120], "why": str(s.get("why", ""))[:400]})
    if not steps:
        yield {"error": "the coach couldnt put a plan together, try wording it differently"}
        return
    spares = {"lesson": [{**h, "title": "", "why": ""} for i, h in enumerate(pool) if i not in used][:SPARES], "example": []}

    evidence = getattr(coach, "evidence", None)
    if evidence:
        yield {"status": "finding live examples"}
        found = evidence.matches(topic, source=source, limit=EXAMPLES + SPARES)
        steps += [example_step(h) for h in found[:EXAMPLES]]
        spares["example"] = [example_step(h) for h in found[EXAMPLES:]]
    yield {"plan": {"title": str(plan.get("title") or q.get("title") or topic)[:120], "topic": topic, "steps": steps,
                    "drill": str(plan.get("drill") or "")[:800], "spares": spares}}
