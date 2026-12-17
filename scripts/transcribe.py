"""Transcribe every BJJ video to timestamped text. See the README."""
import argparse, csv, ctypes, msvcrt, os, random, re, shutil, subprocess, sys, sysconfig, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
# transcripts, logs and reports go here, outside the repo
DATA = Path(os.environ.get("BJJ_DATA", HERE.parent / "data"))
VIDEO = {".mp4", ".mkv", ".m4v", ".ts", ".mov", ".avi", ".wmv", ".webm", ".mpg", ".mpeg", ".flv"}
RATE = 16000

# ctranslate2 needs the CUDA dlls that pip put in site-packages
_nv = Path(sysconfig.get_paths()["purelib"]) / "nvidia"
for d in _nv.glob("*/bin"):
    os.add_dll_directory(str(d))
    os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def long(p):
    """Windows path that is allowed to be over 260 characters."""
    s = os.path.abspath(p)
    if s.startswith("\\\\?\\"):
        return s
    return "\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s


def stamp(sec):
    return str(timedelta(seconds=int(sec))).zfill(8)


def find_videos(root):
    def fail(err):
        raise err
    out = []
    for folder, _, names in os.walk(root, onerror=fail):
        out += [Path(folder) / n for n in names
                if Path(n).suffix.lower() in VIDEO and not n.startswith("._")]
    return sorted(out, key=lambda p: str(p).lower())


def duration(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", str(path)], capture_output=True, text=True, timeout=180)
        return float(r.stdout.strip())
    except (ValueError, subprocess.TimeoutExpired):
        return 0.0


def load_audio(path, start=0, seconds=None):
    """Copies the video to a temp file in big chunks, then pulls the sound out of it.
    ffmpeg reading straight off the NAS crawls when anything else is using it."""
    t = time.time()
    fd, tmp = tempfile.mkstemp(suffix=path.suffix, prefix="bjj_")
    try:
        with os.fdopen(fd, "wb") as dst, open(long(path), "rb") as src:
            shutil.copyfileobj(src, dst, 8 << 20)
        return decode(tmp, start, seconds), time.time() - t
    finally:
        os.unlink(tmp)


def decode(path, start=0, seconds=None):
    import numpy as np
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if start:
        cmd += ["-ss", str(start)]
    cmd += ["-i", str(path)]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd += ["-map", "0:a:0", "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=3600)
    if r.returncode:
        err = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise RuntimeError("ffmpeg: " + (err[-1] if err else f"exit {r.returncode}"))
    if not r.stdout:
        raise RuntimeError("ffmpeg: no audio came out")
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768


def lines(segs, target=8, most=15):
    """Cuts whisper's 30 second blocks into short lines, at sentence ends or pauses."""
    out, cur = [], []

    def flush():
        text = "".join(w.word for w in cur).strip()
        if text:
            out.append((cur[0].start, cur[-1].end, text))
        cur.clear()

    for seg in segs:
        for w in seg.words or []:
            if cur:
                span, gap = cur[-1].end - cur[0].start, w.start - cur[-1].end
                ended = cur[-1].word.rstrip().endswith((".", "?", "!"))
                if gap > 1.5 or span >= most or (span >= target and (gap > 0.25 or ended)):
                    flush()
            cur.append(w)
    if cur:
        flush()
    return out


class Whisper:
    def __init__(self, a):
        from faster_whisper import BatchedInferencePipeline, WhisperModel
        print(f"loading {a.model} on the GPU")
        self.model = WhisperModel(a.model, device="cuda", compute_type="float16")
        self.pipe = BatchedInferencePipeline(self.model)
        self.batch = a.batch
        raw = (HERE / "terms.txt").read_text(encoding="utf-8").splitlines()
        self.terms = " ".join(x.strip() for x in raw if x.strip() and not x.startswith("#"))
        n = len(self.model.hf_tokenizer.encode(self.terms, add_special_tokens=False).ids)
        print(f"terms list is {n} tokens" + (", over 220 so the end gets cut off" if n > 220 else ""))

    def run(self, audio):
        batch = self.batch
        while True:
            try:
                segs, _ = self.pipe.transcribe(
                    audio, language="en", batch_size=batch, beam_size=5, hotwords=self.terms,
                    vad_filter=True, word_timestamps=True, condition_on_previous_text=False)
                return lines(segs)
            except RuntimeError as e:
                if "out of memory" not in str(e).lower() or batch == 1:
                    raise
                batch //= 2
                print(f"  GPU memory is full, trying batch {batch}")


def write(out, src, secs, segs, model):
    os.makedirs(long(out.parent), exist_ok=True)
    part = long(str(out) + ".part")
    with open(part, "w", encoding="utf-8") as f:
        f.write(f"# source: {src}\n# length: {stamp(secs)}\n# model: {model}\n# file: {fingerprint(src)}\n\n")
        for s, e, text in segs:
            f.write(f"[{stamp(s)} to {stamp(e)}] {text}\n")
        f.flush()
        os.fsync(f.fileno())  # really on the disk, in case the power goes
    os.replace(part, long(out))  # only a finished file ever gets the real name


def fingerprint(video):
    st = os.stat(long(video))
    return f"{st.st_size} {int(st.st_mtime)}"


def done(out, video):
    """Done if the transcript exists and the video hasnt been replaced since."""
    try:
        with open(long(out), encoding="utf-8") as f:
            head = [next(f, "") for _ in range(8)]
    except FileNotFoundError:
        return False
    old = [x[8:].strip() for x in head if x.startswith("# file: ")]
    return not old or old[0] == fingerprint(video)


def out_path(out, root, video):
    # keeps the video extension so a.mp4 and a.mkv dont overwrite each other
    rel = video.relative_to(root)
    return out / rel.parent / (rel.name + ".txt")


def wait_for(root):
    told = False
    while not os.path.isdir(root):
        if not told:
            print(f"cant reach {root}, waiting for it to come back")
            told = True
        time.sleep(30)


def scan(a, videos):
    with ThreadPoolExecutor(8) as ex:
        secs = list(ex.map(lambda v: duration(v), videos))
    with open(DATA / "library.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["path", "seconds", "bytes"])
        w.writerows((v, round(s, 1), v.stat().st_size) for v, s in zip(videos, secs))
    print(f"{len(videos)} videos, {sum(secs)/3600:.0f} hours, {secs.count(0.0)} with no readable length")


def blank_mb(path):
    """Counts 1 MB blocks that are all zeros. Unfinished downloads look like this."""
    blank, total, zero = 0, 0, bytes(1 << 20)
    with open(long(path), "rb") as f:
        while b := f.read(1 << 20):
            total += 1
            blank += b == zero[:len(b)]
    return blank, total


def check(a, root, videos):
    """Reads every video looking for blank sections and lists the bad ones in damaged.csv."""
    def one(v):
        try:
            return v, *blank_mb(v), ""
        except OSError as e:
            return v, 0, 0, str(e)
    bad = []
    with ThreadPoolExecutor(2) as ex:
        for i, (v, blank, total, err) in enumerate(ex.map(one, videos), 1):
            if blank >= 2 or err:
                bad.append((v, blank, total, err))
                print(f"[{i}/{len(videos)}] BAD {v.relative_to(root)}: {err or f'{blank} of {total} MB blank'}")
            elif i % 50 == 0:
                print(f"[{i}/{len(videos)}] checked")
    with open(DATA / "damaged.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["path", "blank MB", "total MB", "error"])
        w.writerows(bad)
    print(f"{len(videos)} checked, {len(bad)} look damaged, see damaged.csv")


def test(a, root, videos):
    picks = random.Random(a.seed).sample(videos, min(a.test, len(videos)))
    w = Whisper(a)
    audio_s = gpu_s = load_s = 0
    for v in picks:
        print(f"\n{v}")
        try:
            start = min(60, duration(v) / 4)
            audio, load = load_audio(v, start, a.test_minutes * 60)
            t = time.time()
            segs = w.run(audio)
            gpu = time.time() - t
        except Exception as e:
            print(f"  FAILED {e}")
            continue
        secs = len(audio) / RATE
        audio_s, gpu_s, load_s = audio_s + secs, gpu_s + gpu, load_s + load
        segs = [(s + start, e + start, x) for s, e, x in segs]
        write(out_path(DATA / "test-output" / a.model, root, v), v, secs, segs, a.model)
        print(f"  {secs/60:.1f} min of audio, GPU {gpu:.1f}s ({secs/gpu:.0f}x real time), NAS read {load:.1f}s")
        for s, _, x in segs[:6]:
            print(f"  [{stamp(s)}] {x[:150]}")
    if gpu_s:
        print(f"\ntotal {audio_s/60:.1f} min of audio, GPU {gpu_s:.1f}s = {audio_s/gpu_s:.0f}x real time, NAS read {load_s:.1f}s")


class Tee:
    """Prints to the window and to progress.log."""
    def __init__(self, f):
        self.screen, self.f = sys.stdout, f

    def write(self, x):
        self.screen.write(x)
        self.f.write(x)

    def flush(self):
        self.screen.flush()
        self.f.flush()


def only_one():
    """Stops a second copy from doing the same work. Windows drops the lock if this dies."""
    f = open(DATA / ".lock", "a+")
    f.seek(0)
    try:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        sys.exit("its already running in another window")
    return f


def full(a, root, out, videos):
    sys.stdout = Tee(open(DATA / "progress.log", "a", encoding="utf-8", buffering=1))
    print(f"started {datetime.now():%Y-%m-%d %H:%M}")
    for old in Path(tempfile.gettempdir()).glob("bjj_*"):  # video copies left by a sudden stop
        try:
            old.unlink()
        except OSError:
            pass
    todo = [v for v in videos if not done(out_path(out, root, v), v)]
    print(f"{len(videos)} videos, {len(videos)-len(todo)} already done, {len(todo)} to go")
    if a.limit:
        todo = todo[:a.limit]
    if not todo:
        return
    # ask windows not to sleep while this runs
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    w = Whisper(a)
    began, audio_s, ok, bad = time.time(), 0, 0, 0
    with ThreadPoolExecutor(1) as ex:  # reads the next video while the GPU works on this one
        ahead = ex.submit(load_audio, todo[0])
        for i, v in enumerate(todo):
            job = ahead
            ahead = ex.submit(load_audio, todo[i + 1]) if i + 1 < len(todo) else None
            try:
                try:
                    audio, _ = job.result()
                except Exception:
                    if os.path.isfile(long(v)):
                        raise
                    wait_for(root)
                    audio, _ = load_audio(v)
                secs = len(audio) / RATE
                write(out_path(out, root, v), v, secs, w.run(audio), a.model)
                audio, job = None, None
                ok, audio_s = ok + 1, audio_s + secs
                speed = audio_s / (time.time() - began)
                print(f"[{i+1}/{len(todo)}] {stamp(secs)} {speed:.0f}x  {v.relative_to(root)}")
            except Exception as e:
                bad += 1
                msg = re.sub(r"\s+", " ", str(e))
                print(f"[{i+1}/{len(todo)}] FAILED {v.relative_to(root)}: {msg}")
                with open(DATA / "failures.log", "a", encoding="utf-8") as f:
                    f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}\t{v}\t{msg}\n")
    print(f"finished, {ok} done, {bad} failed" + (", see failures.log" if bad else ""))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--library", default=r"M:\bjj")
    p.add_argument("--only", default="", help=r"one folder inside the library, like Craig Jones\Just Stand Up")
    p.add_argument("--out", default=str(DATA / "transcripts"))
    p.add_argument("--model", default="large-v3")
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--scan", action="store_true", help="just add up the hours")
    p.add_argument("--check", action="store_true", help="look for damaged videos")
    p.add_argument("--test", type=int, nargs="?", const=3, help="try a few random videos")
    p.add_argument("--test-minutes", type=float, default=10)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--limit", type=int, help="stop after this many videos")
    a = p.parse_args()
    lock = None if a.scan or a.test or a.check else only_one()
    root = Path(a.library)
    wait_for(root)
    videos = find_videos(root / a.only)
    if not videos:
        sys.exit(f"no videos in {root / a.only}")
    if a.scan:
        scan(a, videos)
    elif a.check:
        check(a, root, videos)
    elif a.test:
        test(a, root, videos)
    else:
        full(a, root, Path(a.out), videos)


if __name__ == "__main__":
    main()
