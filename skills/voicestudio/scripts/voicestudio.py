#!/usr/bin/env python3
"""Produce and check local English listening tracks without modifying their sources."""

import argparse
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
import studio  # noqa: E402

studio.configure()


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="mode")
    commands.add_parser("doctor", help="Show available local assets and dependencies")
    for name, helptext in [
        ("render", "Render new takes or a time-aligned recording from a JSON plan"),
        ("speed", "Pitch-preserving speed changes for a finished recording"),
    ]:
        p = commands.add_parser(name, help=helptext)
        p.add_argument("input", type=Path)
        p.add_argument(
            "--out", type=Path, required=True, help="Output directory. Refuses filename collisions."
        )
        p.add_argument(
            "--speeds",
            type=float,
            nargs="+",
            required=name == "speed",
            help="Multipliers relative to the original, e.g. 1.2 1.3",
        )
        p.add_argument("--zip", action="store_true", help="Bundle final tracks only")
        if name == "render":
            p.add_argument(
                "--work", type=Path, help="Reusable dry WAVs and QA reports (default beside the plan)"
            )
            p.add_argument(
                "--asr",
                action="store_true",
                help="Compare each encoded turn with the text using local Parakeet",
            )
            p.add_argument(
                "--compare", type=int, help="1-based turn for a before/after MP3, at the first speed"
            )
        else:
            p.add_argument("--title", help="Override the source file stem")
    return parser.parse_args()


def require(test, message):
    if not test:
        raise ValueError(message)


def validate(plan):
    rows = plan["turns"]
    require(isinstance(rows, list) and rows, "Provide at least one turn")
    if "source" in plan:
        require(
            not {"target_seconds", "lead", "tail"} & plan.keys(), "Master edits use the source duration"
        )
    for i, row in enumerate(rows, 1):
        studio.spoken(row)
        require(
            isinstance(row.get("focus", []), list)
            and all(isinstance(w, str) for w in row.get("focus", [])),
            f"Turn {i}: focus must be an array of stressed words",
        )
        dose = row.get("strength", plan.get("strength", 1.27))
        require(0 <= dose <= 1.5, f"Turn {i}: strength must be between 0 and 1.5")
        require(not row.get("rise_hz") or 75 <= row["rise_hz"] <= 400, f"Turn {i}: invalid rise_hz")
        if "source" in plan:
            require(
                not {"audio", "gap", "pauses", "seconds", "start"} & row.keys(),
                f"Turn {i}: source is continuous. Use only end times, in seconds.",
            )
            require(i == len(rows) or "end" in row, f"Turn {i} needs an end time in the pause")
        else:
            require("end" not in row and "start" not in row, "Use source for time markers")
            require("voice" in row or "audio" in row, f"Turn {i} requires voice or audio")
            require(row.get("seconds", 1) > 0 and row.get("gap", 0) >= 0, f"Turn {i}: invalid timing")
            if "audio" not in row:
                v = row["voice"]
                require(
                    v in studio.VOICES or (v.startswith("preset:") and v[7:] in studio.presets()),
                    f"Unknown voice {v}",
                )


def prepare(plan, folder, work):
    from mastering import decode
    import speech as sp
    import numpy as np

    rows = plan["turns"]
    fixed = "source" in plan
    if fixed:
        master = decode(folder / plan["source"])
        cursor = 0
        offset = 0.0
    else:
        offset = float(plan.get("lead", 0.32))
        require(offset >= 0, "Negative lead")
        for r in rows:
            if "audio" in r:
                require((folder / r["audio"]).is_file(), f"Missing {r['audio']}")
        takes = studio.record(rows, work / "takes") if any("audio" not in r for r in rows) else {}
    prepared = []
    for ix, r in enumerate(rows):
        if fixed:
            path = folder / plan["source"]
            stop = sp.samples(r["end"]) if "end" in r else len(master)
            if ix == len(rows) - 1 and abs(stop - len(master)) <= sp.samples(0.006):
                stop = len(master)
            require(cursor < stop <= len(master), f"Turn {ix + 1}: invalid source end")
            if stop < len(master):
                mid = master[stop - sp.samples(0.012) : stop + sp.samples(0.012)]
                require(
                    len(mid) > 0 and np.sqrt(np.mean(mid**2)) < 0.018,
                    f"Turn {ix + 1} ends in speech. Move end into the gap.",
                )
            a = master[cursor:stop]
            cursor = stop
            gaps = []
        else:
            path = folder / r["audio"] if "audio" in r else takes[ix]
            raw = decode(path)
            a, gaps = sp.prepare(raw, r.get("pauses", []), "audio" not in r)
        require(
            len(a) > sp.S * 0.12 and np.max(abs(a)) > 0.005, f"Turn {ix + 1} is silent or too short"
        )
        amount = float(r.get("strength", plan.get("strength", 1.27)))
        ctrl = None
        if amount:
            try:
                aligned = sp.align(a, r.get("align_text", r["text"]))
            except ValueError as e:
                raise ValueError(f"Turn {ix + 1}: {e}") from e
            focus = set(sp.words(" ".join(r.get("focus", []))))
            ctrl = sp.directions(a, aligned, focus)
        end = offset + len(a) / sp.S
        prepared.append(
            dict(row=r, a=a, start=offset, end=end, ctrl=ctrl, amount=amount, path=str(path), gaps=gaps)
        )
        offset = end
        if not fixed and ix < len(rows) - 1:
            offset += r.get("gap", 0.31 if r["text"].strip().endswith("?") else 0.45)
    if fixed:
        require(cursor == len(master), "The last turn must include the end of the recording")
        return prepared, len(master) / sp.S, 1.0
    length = offset + float(plan.get("tail", 0.62))
    require(length >= offset, "Negative tail")
    target = float(plan.get("target_seconds", length))
    require(math.isfinite(target) and target > 0, "Invalid target_seconds")
    return prepared, target, target / length


def mix(plan, prepared, target, factor, speed, asr, stage, comparison):
    import numpy as np
    import speech as sp
    from mastering import write_mp3, check_text

    fixed = "source" in plan
    scale = factor / speed
    frames = np.zeros(sp.samples(target / speed))
    log = []
    for i, d in enumerate(prepared, 1):
        r = d["row"]
        st = sp.samples(d["start"] * scale)
        en = sp.samples(d["end"] * scale)
        z, edits = sp.render(d["a"], scale, r, d["ctrl"], d["amount"], fixed)
        require(abs(len(z) - (en - st)) <= sp.samples(0.005), f"Turn {i} duration drift")
        frames[st:en] = np.pad(z[: en - st], (0, max(0, en - st - len(z))))
        log.append(
            dict(
                turn=i,
                voice=r.get("voice", "recorded"),
                text=r["text"],
                take=d["path"],
                start=st / sp.S,
                end=en / sp.S,
                strength=d["amount"],
                raw_gaps=d["gaps"],
                edits=edits,
            )
        )
        if comparison == i:
            base, _ = sp.render(d["a"], scale, r, None, 0, fixed)
            preview = np.r_[base, np.zeros(sp.samples(0.85)), z]
            preview_file = stage / (plan["title"] + f" - Compare turn {i} {speed:g}x.mp3")
            write_mp3(preview_file, preview if fixed else sp.peak(preview))
            log[-1]["compare_after_seconds"] = round(len(base) / sp.S + 0.85, 3)
    dest = stage / (plan["title"] + f" {speed:g}x.mp3")
    b, entry = write_mp3(dest, frames if fixed else sp.peak(frames))
    for turn in log:
        segment = b[sp.samples(turn["start"]) : sp.samples(turn["end"])]
        require(np.max(abs(segment)) > 0.005, f"Turn {turn['turn']} missing from encoded audio")
        if asr is not None:
            result = check_text(asr, segment, turn["text"])
            turn.update(result)
            if result["review"]:
                print("Listen back", entry["file"], "turn", turn["turn"], result["review"])
    entry.update(
        turns=log,
        words_per_minute=round(60 * sum(len(t["text"].split()) for t in log) / entry["seconds"], 1),
    )
    return dest, entry


def run(args):
    if args.mode == "doctor":
        return studio.doctor()
    from mastering import bundle, recognizer, decode, tempo, write_mp3

    src = args.input.expanduser().resolve(strict=True)
    if args.mode == "render":
        plan = json.loads(src.read_text(encoding="utf-8-sig"))
        validate(plan)
        if args.compare is not None:
            require(1 <= args.compare <= len(plan["turns"]), "Comparison turn out of range")
    else:
        plan = {"title": args.title or src.stem}
    title = plan["title"]
    require(
        title.strip()
        and title not in [".", ".."]
        and Path(title).name == title
        and not any(ord(ch) < 32 for ch in title),
        "Provide a plain filename for title",
    )
    speeds = [float(x) for x in args.speeds or plan.get("speeds", [1.0])]
    require(
        speeds
        and all(0.5 <= v <= 2 for v in speeds)
        and len({f"{v:g}" for v in speeds}) == len(speeds),
        "Use distinct speeds between 0.5 and 2",
    )
    for command in ("ffmpeg", "ffprobe"):
        require(shutil.which(command), f"Missing {command} on PATH")
    if args.mode == "render" and args.asr:
        require(studio.parakeet_path(), "Run doctor to check Parakeet or omit --asr for manual review")
    out = args.out.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = (getattr(args, "work", None) or src.parent / (src.stem + " work")).expanduser().resolve()
    work.mkdir(parents=True, exist_ok=True)
    names = [title + f" {v:g}x.mp3" for v in speeds]
    if args.zip:
        names.append(title + " - MP3.zip")
    if getattr(args, "compare", None):
        names.append(title + f" - Compare turn {args.compare} {speeds[0]:g}x.mp3")
    for name in names:
        if (out / name).exists():
            raise FileExistsError(
                f"Already exists: {out / name}. Choose another output folder or title."
            )
    info = dict(mode=args.mode, source=str(src), input_sha256=studio.digest(src), tracks=[])
    if args.mode == "render":
        prepared, target, factor = prepare(plan, src.parent, work)
        info.update(baseline_seconds=target, fit_ratio=factor)
        if not 0.85 <= factor <= 1.20:
            print("Large duration adjustment. Check pace and consider retaking.")
        asr = recognizer() if args.asr else None
    else:
        raw = decode(src)
    with tempfile.TemporaryDirectory(prefix=".render-", dir=out) as tmp:
        stage = Path(tmp)
        tracks = []
        for v in speeds:
            if args.mode == "render":
                track, entry = mix(
                    plan,
                    prepared,
                    target,
                    factor,
                    v,
                    asr,
                    stage,
                    args.compare if v == speeds[0] else None,
                )
            else:
                track = stage / (title + f" {v:g}x.mp3")
                _, entry = write_mp3(track, tempo(raw, v))
            tracks.append(track)
            info["tracks"].append(dict(speed=v, **entry))
            print(track.name, entry["seconds"], "s", entry["peak_dbfs"], "dBFS", flush=True)
        if args.zip:
            bundle(stage / (title + " - MP3.zip"), tracks)
        for name in names:
            with (stage / name).open("rb") as a, (out / name).open("xb") as b:
                shutil.copyfileobj(a, b)
            require(studio.digest(out / name) == studio.digest(stage / name), "Final copy mismatch")
    import hashlib

    info["output"] = str(out)
    body = json.dumps(info, indent=2, ensure_ascii=False)
    report = work / (title + " " + hashlib.sha256(body.encode()).hexdigest()[:12] + " QA.json")
    if not report.exists():
        report.write_text(body, encoding="utf-8")
    print("Output", out)
    print("QA", report)


if __name__ == "__main__":
    try:
        run(arguments())
    except (
        ValueError,
        KeyError,
        FileNotFoundError,
        FileExistsError,
        ModuleNotFoundError,
        TimeoutError,
    ) as exc:
        raise SystemExit(f"VoiceStudio: {exc}")
