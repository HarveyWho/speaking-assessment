"""English connected speech. Phone edits stay inside the original breath groups."""

import re
import numpy as np
from scipy.signal import butter, sosfiltfilt, resample_poly
from scipy.ndimage import gaussian_filter1d

S = 24000


def samples(t):
    return round(t * S)


def words(text):
    import unicodedata

    t = unicodedata.normalize("NFKD", text.lower().replace("’", "'"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    equivalents = {
        "practising": "practicing",
        "pyjamas": "pajamas",
        "colour": "color",
        "favourite": "favorite",
        "centre": "center",
        "neighbours": "neighbors",
        "learnt": "learned",
    }
    tokens = re.findall(r"[a-z0-9]+(?:'[a-z]+)*", t)
    return [equivalents.get(w, w) for w in tokens]


def align(a, text):
    from pocketsphinx import Decoder

    tokens = words(text)
    if not tokens:
        raise ValueError("Provide the matching English words for this segment.")
    b = resample_poly(a, 2, 3)
    error = "unknown"
    for pad, opts in [
        (0.42, {}),
        (0.25, {"remove_noise": True}),
        (0.26, {"beam": 1e-95, "wbeam": 1e-85}),
        (0.65, {"remove_noise": True, "beam": 1e-120, "wbeam": 1e-120}),
    ]:
        dec = Decoder(lm=None, loglevel="ERROR", cmn="batch", bestpath=False, fwdflat=False, **opts)
        missing = sorted({w for w in tokens if not dec.lookup_word(w)})
        if missing:
            raise ValueError(
                f"Unknown alignment tokens {missing}. Provide align_text with equivalent spoken spellings. Keep text unchanged."
            )
        buf = np.int16(np.pad(np.clip(b * 0.82, -1, 1) * 32767, round(16000 * pad))).tobytes()
        try:
            dec.set_align_text(" ".join(tokens))
            for step in [1, 2]:
                if step == 2:
                    dec.set_alignment()
                dec.start_utt()
                dec.process_raw(buf, False, True)
                dec.end_utt()
            alignment = dec.get_alignment()

            def pack(x):
                return [
                    x.name.split("(")[0],
                    round(x.start / 100 - pad, 3),
                    round((x.start + x.duration) / 100 - pad, 3),
                ]

            pts = [
                pack(w) + [[pack(ph) for ph in w]]
                for w in alignment
                if not w.name.startswith(("<", "["))
            ]
            if [w[0] for w in pts] == tokens and all(
                ps and -0.15 <= begin < r < len(a) / S + 0.15 for _, begin, r, ps in pts
            ):
                return pts
            error = "tokens or bounds differ from transcript"
        except RuntimeError as ex:
            error = str(ex)
    raise ValueError(f"Alignment failed ({error}). Check text and cut at a sentence boundary.")


def gaps(a, sr=24000, th=0.0025):
    f = sr // 100
    rms = np.sqrt(np.mean(a[: len(a) // f * f].reshape(-1, f) ** 2, axis=1))
    mask = rms > th
    pairs = np.where(np.diff(np.r_[False, mask, False].astype(int)) != 0)[0].reshape(-1, 2)
    groups = []
    for start, end in pairs:
        if end - start < 2:
            continue
        if groups and start - groups[-1][1] < 10:
            groups[-1][1] = end
        else:
            groups.append([start, end])
    groups = [(x / 100, y / 100) for x, y in groups if y - x >= 4]
    return list(zip([0] + [g[1] for g in groups], [g[0] for g in groups] + [len(a) / sr]))


def prepare(a, pauses, generated):
    """Trim a dry take. Keep breaths at both edges of adjusted gaps."""
    gs = gaps(a)
    if len(gs) < 2:
        raise ValueError("Audio contains no detected speech")
    edits = {}
    for near, target in pauses:
        candidates = [i for i, (x, y) in enumerate(gs[1:-1], 1) if x - 0.035 <= near <= y + 0.035]
        if len(candidates) != 1:
            raise ValueError(f"No unique internal break around {near}s")
        j = candidates[0]
        if not 0.065 <= target <= gs[j][1] - gs[j][0]:
            raise ValueError(f"Expected a shortened break of at least 65 ms near {near}")
        edits[j] = target
    parts = []
    start = max(0, samples(gs[0][1] - 0.052))
    for i, (x, y) in enumerate(gs[1:-1], 1):
        dur = y - x
        goal = edits.get(i, 0.54 if generated and dur > 0.8 else dur)
        if goal >= dur - 0.008:
            continue
        begin = samples(x + goal / 2)
        r = samples(y - goal / 2)
        n = round(0.009 * S)
        w = 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, 2 * n))
        parts.extend([a[start : begin - n], a[begin - n : begin + n] * w + a[r - n : r + n] * (1 - w)])
        start = r + n
    parts.append(a[start : samples(gs[-1][0] + 0.052)])
    z = np.concatenate(parts)
    if len(z) < 0.12 * S:
        raise ValueError("Silent or truncated take")
    n = samples(0.018)
    w = np.sin(np.linspace(0, np.pi / 2, n)) ** 2
    z[:n] *= w
    z[-n:] *= w[::-1]
    return z, [[round(float(x), 3), round(float(y - x), 3)] for x, y in gs[1:-1] if y - x > 0.17]


# Mark weak forms within a thought group. Keep negatives, lexical contrasts,
# answer words and phrase-final positions clear. The phone labels are ARPAbet.
weights = {
    w: q
    for q, group in [
        (1.00, "and of to for the"),
        (0.89, "a an from at or do did can could would have has had"),
        (0.73, "was were am been are is as than but he him her his them some that with"),
        (0.63, "it its in on us she you we their your our my they me into"),
        (0.45, "i there if when about it's there's he'd they'd you'd you've we'd"),
    ]
    for w in group.split()
}
vowels = set("AA AE AH AO AW AY EH ER EY IH IY OW OY UH UW".split())


def directions(a, aligned, focus):
    # Control curves in the clock of the original dry take.
    n = int(round(len(a) / S / 0.005)) + 1
    ts = np.linspace(0, len(a) / S, n)
    level = np.zeros(n)
    hf = np.zeros(n)
    shrink = np.zeros(n)
    room = np.zeros(n)

    def span(begin, r):
        return slice(max(0, round((begin + 0.018) * 200)), round((r + 0.018) * 200))

    edits = []
    a0 = aligned
    for j, (w, begin, r, ph) in enumerate(a0):
        prev = a0[j - 1] if j else None
        nx = a0[j + 1] if j + 1 < len(a0) else None
        start = not prev or begin - prev[2] > 0.079
        end = not nx or nx[1] - r > 0.079
        after = nx[0] if not end else ""
        nextp = nx[3][0][0] if not end else ""
        emph = w in focus
        protect = w in {"not", "no", "never", "none", "neither", "without"} or w.endswith("n't")
        q = weights.get(w, 0.0)
        if w in ["has", "have", "had"] and after in ["a", "the", "my", "our", "one"]:
            q = 0.36
        if w in ["that", "there"] and after in ("was", "is", "are", "one"):
            q = 0.24
        if w in ("and", "of", "to", "at", "from", "for") and r - begin > 0.37:
            q *= 0.64
        if start:
            q *= 0.65
        if w in ("do", "did", "would", "could", "can") and after in (
            "you",
            "he",
            "your",
            "we",
            "i",
            "she",
            "the",
            "they",
        ):
            q = 0.86
        if w in ("a", "an", "the", "to", "of") and r - begin < 0.105:
            q *= 0.65
        if w in ("he", "her", "him", "his") and not start and not end:
            q = 0.86
        if end or emph or protect:
            q = 0.0
        u = span(begin, r)
        if q:
            level[u] -= 2.35 * q
            hf[u] -= 1.05 * q
            shrink[u] += (0.205 if r - begin > 0.13 else 0.12) * q
            edits.append([j, w, "weak", round(q, 2)])
        else:
            room[u] = 1.25 if emph else 0.60
            if emph:
                level[u] += 0.72
        for pi, (phone, left, right) in enumerate(ph):
            sl = span(left, right)
            if phone in vowels and not q:
                room[sl] = 2.4 if emph else 1.35
            # Fast joins. Reduce a release or aspiration, not the voicing of the whole word.
            cut = 0
            kind = ""
            if pi == len(ph) - 1 and not end:
                if phone in ["T", "D"] and nextp not in vowels:
                    cut = (
                        1.0
                        if w in ("and", "would", "could", "did", "that", "it", "at", "what", "but")
                        else 0.61
                    )
                    if nextp in ("D", "T", "DH", "Y"):
                        cut += 0.13
                    kind = "release"
                elif (
                    phone in ["T", "D"]
                    and nextp in vowels
                    and after
                    in ("of", "it", "a", "an", "and", "in", "on", "up", "us", "about", "i", "at", "is")
                ):
                    cut = 0.52
                    kind = "join"
                elif (phone == "V" and w in ("of", "have")) or (phone == "DH" and w == "with"):
                    cut = 0.76
                    kind = "weak coda"
            if pi == 0:
                if (
                    phone == "HH"
                    and not start
                    and w in ("he", "him", "his", "her", "had", "has", "have")
                    and not end
                ):
                    cut = 1.06
                    kind = "light h"
                if phone == "DH" and not start and q and w in ("the", "their", "them", "that", "they"):
                    cut = 0.61
                    kind = "light th"
                if phone in ("T", "D") and not start and q and w in ("to", "do", "did"):
                    cut = 0.81
                    kind = "unstressed onset"
            if cut and not protect and not end:
                if emph:
                    cut *= 0.48
                if right - left > 0.165:
                    cut *= 0.72
                if kind == "release" and right - left > 0.09:
                    sl = span(max(left, right - 0.10), right)
                level[sl] -= 2.30 * cut
                hf[sl] -= 4.8 * cut
                shrink[sl] += 0.16 * cut
                room[sl] = 0
                edits.append([j, w, phone, kind, after])
    # Conserve duration over every spoken phrase. Do not borrow time from the pauses.
    raw = gaussian_filter1d(np.minimum(0.31, shrink), 2.65)
    supply = gaussian_filter1d(room, 3.5)
    curve = np.ones(n)
    gs = gaps(a)
    for left, right in zip(gs, gs[1:]):
        b = left[1]
        e = right[0]
        idx = np.nonzero((ts > b) & (ts < e))[0]
        if len(idx) < 22:
            continue
        ramp = np.clip(np.minimum(ts[idx] - b, e - ts[idx]) / 0.037, 0, 1)
        minus = raw[idx] * ramp
        plus = supply[idx] * ramp
        if np.sum(plus) < 0.01:
            continue
        add = plus * (minus.sum() / plus.sum())
        # Limit stretching the vowels that carry sentence stress.
        change = (add - minus) * min(1.0, 0.131 / max(0.001, max(add)))
        curve[idx] += change
    if abs(np.sum(curve - 1)) > 0.001:
        raise ArithmeticError("Duration budget drift")
    return ts, curve, gaussian_filter1d(level, 3.15), gaussian_filter1d(hf, 1.87), edits


def render(a, scale, row, controls, amount, source=False):
    import parselmouth as pm
    from parselmouth.praat import call

    host = row.get("low", row.get("voice") == "host")
    if amount:
        ts, curve, level, hf, edits = controls
    else:
        ts = np.array([0, len(a) / S])
        curve = np.ones(2)
        level = hf = np.zeros(2)
        edits = []
    if not amount and scale == 1 and source and not row.get("rise_hz"):
        return a.copy(), edits
    rates = scale * (1 + (curve - 1) * amount)
    snd = pm.Sound(np.ascontiguousarray(a), S)
    m = call(snd, "To Manipulation", 0.01, 72 if host else 112, 335 if host else 465)
    # Preserve the original pitch tier unless a specific question ending needs a lift.
    if row.get("rise_hz"):
        pt = call(m, "Extract pitch tier")
        num = call(pt, "Get number of points")
        if num == 0:
            raise ValueError("No voiced ending for this rise")
        tlast = call(pt, "Get time from index", num)
        duration, goal, amt = 0.33, float(row["rise_hz"]), 0.74
        new = call("Create PitchTier", "Pitch", 0.0, len(a) / S)
        for i in range(1, num + 1):
            t = call(pt, "Get time from index", i)
            f0 = call(pt, "Get value at index", i)
            u = (t - tlast + duration) / duration
            if u > 0:
                weight = amt * (0.5 - 0.5 * np.cos(np.pi * min(u * 1.8, 1)))
                melody = 113 + (goal - 113) * (0.5 - 0.5 * np.cos(np.pi * max(0, (u - 0.23) / 0.77)))
                f0 = f0 ** (1.0 - weight) * melody**weight
            call(new, "Add point", t, f0)
        call([new, m], "Replace pitch tier")
    dt = call("Create DurationTier", "duration", 0.0, len(a) / S)
    for tt, rate in zip(ts, rates):
        call(dt, "Add point", float(tt), float(rate))
    call([dt, m], "Replace duration tier")
    z = call(m, "Get resynthesis (overlap-add)").values[0].copy()
    warp = np.r_[0, np.cumsum(0.5 * (rates[1:] + rates[:-1]) * np.diff(ts))]
    if abs(warp[-1] - len(z) / S) > 0.005:
        raise ArithmeticError("Synthesis time mismatch")
    time = np.arange(len(z)) / S
    gain = 10.0 ** (amount * np.interp(time, warp, level) / 20)
    bright = 10.0 ** (amount * np.interp(time, warp, hf) / 20)
    if not source:
        z = sosfiltfilt(butter(2, 52, fs=S, btype="highpass", output="sos"), z)
    upper = sosfiltfilt(butter(2, 2050 if host else 2500, fs=S, btype="highpass", output="sos"), z)
    z = (z + (bright - 1) * upper) * gain
    rms = np.sqrt(np.mean(z * z))
    if rms < 1e-5 or not np.isfinite(rms):
        raise ValueError("No usable speech in take")
    goal = np.sqrt(np.mean(a * a)) if source else 10 ** ((-20.7 if host else -21.25) / 20)
    z *= goal / rms
    return z, edits


def peak(x):
    a = np.abs(x)
    return np.sign(x) * np.where(a < 0.61, a, 0.61 + 0.17 * np.tanh((a - 0.61) / 0.17))
