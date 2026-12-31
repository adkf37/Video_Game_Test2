"""Original 16-bar scores, arcade Foley, ambience and CC0 sample processing.
Regeneration needs numpy and ffmpeg; players and exports use the checked-in
Ogg files, with no runtime dependencies. CC0 sources live in tools/audio_sources."""
from pathlib import Path
import json
import re
import numpy as np
import subprocess

RATE = 44100
ROOT = Path(__file__).resolve().parent
SRC = ROOT / "audio_sources"
OUT = ROOT.parent / "godot/assets/audio"
OUT.mkdir(parents=True, exist_ok=True)
RNG = np.random.default_rng(240115)
REPORT = {}
PEAK_LIMIT = 10 ** (-1 / 20)  # keep every decoded file under -1 dBFS

def voice(midi, duration, kind="pluck"):
    t = np.arange(int(RATE * duration)) / RATE
    phase = 2 * np.pi * (440 * 2 ** ((midi - 69) / 12)) * t
    if kind == "bell":
        tone = np.sin(phase) + .32*np.sin(phase*2.01)*np.exp(-t*7) + .15*np.sin(phase*3.99)*np.exp(-t*12)
        env = np.exp(-t*3.5)
    elif kind == "flute":
        tone = np.sin(phase + .025*np.sin(2*np.pi*5*t)) + .15*np.sin(phase*2)
        env = np.exp(-t*1.3)
    elif kind == "bass":
        tone = np.sin(phase) + .22*np.sin(phase*2) + .08*np.sin(phase*3)
        env = np.exp(-t*3)
    elif kind == "keys":
        tone = np.sin(phase + .6*np.sin(phase*2)*np.exp(-t*6)) + .1*np.sin(phase*3)
        env = np.exp(-t*2.7)
    elif kind == "synth":
        # Detuned, band-limited saw stack with a short filter sweep.
        tone = sum((np.sin(phase*k*.996) + np.sin(phase*k*1.004)) *
                   np.exp(-t*(k-1)*2.4)/(2*k) for k in range(1, 10))
        env = .7 + .3*np.exp(-t*14)
    elif kind == "mallet":
        tone = np.sin(phase) + .45*np.sin(phase*4.02)*np.exp(-t*32)
        env = np.exp(-t*8)
    elif kind == "pixel":
        tone = sum(np.sin(phase*k)/k for k in (1, 3, 5, 7))
        env = np.exp(-t*4)
    else:
        tone = np.sin(phase) + .3*np.sin(phase*2) + .14*np.sin(phase*3) + .05*np.sin(phase*5)
        env = np.exp(-t*5)
    return tone * env * np.minimum(t/.009, 1) * np.clip((duration-t)/.06, 0, 1)

def drum(kind):
    t = np.arange(int(RATE*.24))/RATE
    noise = RNG.uniform(-1, 1, len(t))
    if kind == "kick":
        return np.sin(2*np.pi*(52*t + 6*(1-np.exp(-t*35))))*np.exp(-t*20)
    if kind == "club":
        return np.tanh(1.8*np.sin(2*np.pi*(49*t + 4*(1-np.exp(-t*48)))))*np.exp(-t*12)
    if kind == "clap":
        bursts = sum(np.where(t >= dt, np.exp(-(t-dt)*160), 0) for dt in (0, .011, .023))
        return (noise - .55*np.roll(noise, 1))*(bursts + .35*np.exp(-t*21))
    if kind in ("low", "high"):
        freq = 145 if kind == "low" else 215
        return (np.sin(2*np.pi*(freq*t + .5*(1-np.exp(-t*60)))) + .22*noise)*np.exp(-t*24)
    if kind == "open":
        return (noise - np.roll(noise, 1))*np.exp(-t*24)*.5
    if kind == "snare":
        return (.65*noise + .35*np.sin(2*np.pi*185*t))*np.exp(-t*30)
    if kind == "wood":
        return (np.sin(2*np.pi*830*t) + .4*np.sin(2*np.pi*1270*t))*np.exp(-t*75)
    return (noise - np.roll(noise, 1))*np.exp(-t*90)*.45

def place(mix, sample, seconds, gain, pan=0, wrap=False):
    indices = np.arange(len(sample)) + round(seconds*RATE)
    if sample.ndim == 1:
        values = sample[:, None]*gain*np.array([np.sqrt((1-pan)/2), np.sqrt((1+pan)/2)])
    else:
        values = sample*gain
    if wrap:
        np.add.at(mix, indices % len(mix), values)
    else:
        valid = indices < len(mix)
        mix[indices[valid]] += values[valid]

def loudness(path):
    result = subprocess.run(["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
                            capture_output=True, text=True)
    found = re.findall(r"I:\s+(-?\d+\.\d) LUFS", result.stderr)
    return float(found[-1]) if found else None

def save(name, mix, peak=.8, quality=4, gain=None):
    """Writes Ogg Vorbis, checks the decoded file and returns the gain used."""
    mix = np.asarray(mix, dtype=float)
    if gain is None:
        gain = peak / max(.001, np.max(np.abs(mix)))
    mix = mix * gain
    path = OUT / f"{name}.ogg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", str(mix.shape[1]),
                    "-i", "pipe:0", "-c:a", "libvorbis", "-q:a", str(quality), str(path)],
                   input=mix.astype("<f4").tobytes(), check=True)
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "pipe:1"])
    decoded = np.frombuffer(raw, dtype="<f4")
    assert np.isfinite(decoded).all()
    assert np.max(np.abs(decoded)) < PEAK_LIMIT, name
    seconds = len(mix) / RATE
    REPORT[name] = {"seconds": round(seconds, 3), "peak": round(float(np.max(np.abs(decoded))), 4),
                    "rms": round(float(np.sqrt(np.mean(decoded**2))), 4), "bytes": path.stat().st_size}
    if seconds >= 3:
        REPORT[name]["lufs"] = loudness(path)
    return gain

def sample(relative, seconds=None, floor_db=-50, release=.04):
    """Trimmed, peak-normalised stereo copy of a CC0 source recording."""
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(SRC / relative), "-f", "f32le",
                                   "-ac", "2", "-ar", str(RATE), "pipe:1"])
    return _trim(np.frombuffer(raw, dtype="<f4").reshape(-1, 2).astype(float), seconds, floor_db, release)

def _trim(x, seconds=None, floor_db=-50, release=.04):
    level = np.abs(x).max(axis=1)
    loud = np.nonzero(level > level.max() * 10 ** (floor_db / 20))[0]
    x = x[loud[0]:loud[-1] + 1]
    if seconds:
        x = x[:round(seconds * RATE)]
    x = x / max(np.abs(x).max(), 1e-6)
    attack = min(len(x) // 4, round(RATE * .004))
    if attack:
        x[:attack] *= np.linspace(0, 1, attack)[:, None]
    fade = min(len(x) // 2, round(RATE * release))
    x[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return x

def alpine_score():
    root, beat = 62, 60/126
    shape = (round(64*beat*RATE), 2)
    base, drive = np.zeros(shape), np.zeros(shape)
    phrases = [[0,4,7,9,7,4,2,4], [5,9,12,9,7,5,4,2], [9,12,14,12,9,7,4,7], [7,11,14,12,11,7,2,-1],
               [12,7,9,7,4,2,0,4], [5,7,9,12,9,5,4,2], [9,7,4,7,12,14,12,9], [7,4,2,-1,2,7,4,0]]
    chords = [(0,4,7), (5,9,12), (9,12,16), (7,11,14)]
    for bar in range(16):
        chord = chords[bar % 4]
        for step, note in enumerate(phrases[bar % 8]):
            octave = 12 if bar >= 8 and step in (2,6) else 0
            place(base, voice(root+12+note+octave, beat*.75), (bar*4+step*.5)*beat, .24, -.15, True)
            if step % 2:
                place(base, voice(root+chord[(step//2)%3], beat*.7, "keys"), (bar*4+step*.5)*beat, .11, .48, True)
        for b in (0,1.5,2,3.5):
            note = root-12+(chord[0] if b < 2 else chord[2]-12)
            place(base, voice(note, beat*.85, "bass"), (bar*4+b)*beat, .35, 0, True)
        for b in (0,2):
            for note in chord:
                place(base, voice(root+note, beat*1.8, "keys"), (bar*4+b)*beat, .075, -.5, True)
            place(drive, drum("kick"), (bar*4+b)*beat, .3, 0, True)
        for b in (1,3):
            place(drive, drum("snare"), (bar*4+b)*beat, .17, .1, True)
        for b in np.arange(0,4,.5):
            place(drive, drum("hat"), (bar*4+b)*beat, .07 if b % 1 else .11, -.3, True)
    save_score("alpine", base, drive, beat)

def save_score(theme, base, drive, beat):
    # Circular room taps preserve tails across the loop boundary.
    for stem in (base, drive):
        stem += np.roll(stem[:, ::-1], round(beat*.75*RATE), axis=0)*.14
        stem += np.roll(stem, round(beat*1.5*RATE), axis=0)*.07
    gain = .72 / np.max(np.abs(base + drive))
    save(f"music_{theme}", base, quality=4, gain=gain)
    save(f"music_{theme}_drive", drive, quality=4, gain=gain)

def score(theme, bpm, steps, chords, phrases, arrange):
    """16 bars on an eighth-note grid. Chords are voiced low to high, melody in MIDI."""
    step = 30/bpm
    shape = (round(16*steps*step*RATE), 2)
    base, drive = np.zeros(shape), np.zeros(shape)
    for bar in range(16):
        chord = chords[bar % len(chords)]
        phrase = phrases[bar % len(phrases)]

        def note(at, pitch, length, timbre, gain, pan=0):
            place(base, voice(pitch, length*step, timbre), (bar*steps+at)*step, gain, pan, True)

        def hits(kind, times, gain, pan=0):
            for at in times:
                place(drive, drum(kind), (bar*steps+at)*step, gain, pan, True)

        arrange(bar, chord, phrase, note, hits)
    if theme == "city":
        # Duck on every kick and swell into the offbeat, locked to the drum layer.
        phase = np.arange(len(base))*64/len(base) % 1
        base *= (.31 + .69*(1 - np.exp(-phase*6)))[:, None]
    save_score(theme, base, drive, 2*step)

def city(bar, chord, phrase, note, hits):
    hits("club", (0, 2, 4, 6), .56)
    hits("clap", (2, 6), .24)
    hits("open", (1, 3, 5, 7), .17, .25)
    if bar >= 8:
        hits("hat", (1.5, 3.5, 5.5, 7.5), .11, -.3)
    if bar % 8 == 7:
        hits("snare", (6.5, 7, 7.5, 7.75), .16)
    for at in (1, 3, 5, 7):
        note(at, chord[0]-24, .95, "synth", .34)
    for at in (0, 3.5, 6):
        for pitch in chord:
            note(at, pitch, 1.4, "synth", .095, -.45)
    for at, pitch in phrase:
        note(at, pitch, 1.15, "synth", .21, .15)
        if bar >= 8:
            note(at+.5, pitch+12, .64, "keys", .115, .6)

def jungle(bar, chord, phrase, note, hits):
    hits("kick", (0, 3, 5.5), .42)
    hits("wood", (0, 3, 6) if bar % 2 == 0 else (2, 4), .24, -.4)
    hits("high", (1.5, 4.5, 7), .23, .4)
    hits("low", (2.5, 6.5), .33, .2)
    hits("hat", np.arange(.5, 8), .12, -.25)
    if bar % 4 == 3:
        hits("high", (5, 5.5, 6, 7.5), .22, -.25)
    for at, pitch in [(0, chord[0]), (3, chord[2]), (5.5, chord[0])]:
        note(at, pitch-24, 1.9, "bass", .45)
    for i, at in enumerate((0, 1.5, 2.5, 4, 5.5, 7)):
        note(at, chord[i % 3], 1.6, "mallet", .33, -.36)
    for at, pitch in phrase:
        note(at, pitch, 1.65, "flute", .22, .23)
        if bar >= 8:
            note(at+.5, pitch+12, .9, "mallet", .15, .55)

def candy(bar, chord, phrase, note, hits):
    hits("kick", (0, 4, 5.33), .37)
    hits("snare", (2, 6), .21)
    hits("hat", (0, 1.33, 2, 3.33, 4, 5.33, 6, 7.33), .15, -.35)
    for at, pitch in [(0, chord[0]), (4, chord[2])]:
        note(at, pitch-24, 2.6, "bass", .43)
    for at in (2, 6):
        for pitch in chord:
            note(at, pitch, 1, "keys", .18, .4)
    for at, pitch in phrase:
        swung = at + (1/3 if at % 2 else 0)
        note(swung, pitch, .85, "pixel", .23, -.18)
        if bar >= 8 or at % 2 == 0:
            note(swung, pitch+12, 1.7, "bell", .12, .24)

def andes(bar, chord, phrase, note, hits):
    # Two groups of three with a longer, answering flute line.
    hits("kick", (0, 3), .48)
    hits("low", (2, 5) if bar % 2 else (5,), .28, -.15)
    hits("wood", (3,), .19, .36)
    hits("open", (1, 2, 4, 5), .10, -.45)
    note(0, chord[0]-24, 3, "bass", .45)
    note(3, chord[2]-24, 2.8, "bass", .33)
    for at, i in enumerate((0, 2, 1, 0, 1, 2)):
        note(at, chord[i], 1.75, "pluck", .19, -.45)
        if bar >= 8:
            note(at+.08, chord[i]+12, 1.3, "pluck", .09, .48)
    for at, pitch in phrase:
        note(at, pitch, 2.75 if at in (0, 3) else 1, "flute", .27, .18)

def course_scores():
    alpine_score()
    score("jungle", 116, 8,
          [(62,65,69), (65,69,72), (67,71,74), (62,65,69)],
          [[(1,74),(3,77),(6,81)], [(0,79),(2,77),(5,72),(7,69)],
           [(1,71),(3,74),(4.5,79)], [(0,77),(3,74),(6.5,72)],
           [(0,69),(2,74),(4,77),(6,81)], [(1,84),(4,81),(6,77)],
           [(0,79),(2,76),(5,74),(7,71)], [(1,72),(3,74)]], jungle)
    score("candy", 144, 8,
          [(65,69,72), (62,65,69), (67,70,74), (60,64,67)],
          [[(0,77),(1,81),(2,84),(4,81),(7,77)], [(0,74),(2,77),(3,76),(4,74)],
           [(0,70),(1,74),(2,79),(5,77),(6,74)], [(0,76),(3,72),(4,79),(6,76)],
           [(0,81),(2,84),(3,81),(4,77),(6,72)], [(1,74),(2,77),(4,81),(6,84)],
           [(0,82),(2,79),(4,74),(5,77),(6,79)], [(0,76),(2,72),(4,76),(7,79)]], candy)
    score("city", 128, 8,
          [(57,60,64), (64,67,71), (65,69,72), (62,65,69)],
          [[(.5,76),(2,72),(3.5,76),(5.5,81)], [(1,79),(2.5,76),(5,71),(7,74)],
           [(.5,72),(2,77),(3.5,76),(6,72)], [(1,69),(4,74),(5.5,77)],
           [(.5,81),(2,76),(3.5,81),(5,84),(7,81)], [(1,83),(3,79),(5.5,76)],
           [(.5,77),(2,81),(4.5,79),(6,77)], [(1,74),(2.5,69),(5,72),(7,74)]], city)
    score("andes", 156, 6,
          [(64,67,71), (60,64,67), (67,71,74), (62,66,69)],
          [[(0,76),(3,79)], [(0,84),(3,83),(5,79)], [(0,74),(3,71),(5,74)], [(0,78),(3,76)],
           [(0,83),(3,79),(5,76)], [(0,72),(3,76),(5,79)], [(0,83),(3,86)], [(0,81),(3,78),(5,74)]], andes)

def jingle(name, notes, spacing, shift=0):
    mix = np.zeros((round(JINGLE_SECONDS[name]*RATE), 2))
    for i, note in enumerate(notes):
        when = i*spacing
        place(mix, voice(note+shift, .5, "bell"), when, .6, (i%2-.5)*.5)
        if name == "finish":
            place(mix, voice(note+shift-12, .6, "keys"), when, .4)
    return mix

JINGLE_SECONDS = {"pickup": 1., "go": .9, "lap": 1.1, "finish": 2.2, "countdown": .5, "warning": .6,
                  "final_lap": 1.5, "overtake": .7}

def finish_effect(mix):
    mix[:120] *= np.linspace(0,1,120)[:,None]
    mix[-120:] *= np.linspace(1,0,120)[:,None]
    return mix

def whoosh(duration, rise_rate):
    mix = np.zeros((round(duration*RATE), 2))
    t = np.arange(len(mix))/RATE
    smooth = np.convolve(RNG.normal(0,.3,len(t)), np.ones(6)/6, mode="same")
    rise = np.sin(2*np.pi*(170*t + rise_rate*t**2))*.22
    place(mix, (smooth*1.8+rise)*np.sin(np.pi*t/duration)**1.5, 0, 1)
    return mix

def impact_variant(kind, variant):
    mix = np.zeros((round(.75*RATE), 2))
    t = np.arange(len(mix))/RATE
    if kind == "crash":
        noise = RNG.normal(0, .5, len(t))
        thump = np.sin(2*np.pi*((58 + 4*variant)*t + 2*(1-np.exp(-t*25))))*np.exp(-t*12)
        place(mix, thump*.5 + noise*np.exp(-t*37)*.25, 0, 1)
        place(mix, sample(f"kenney_impact/impactWood_heavy_00{variant}.ogg", .6), 0, .9)
        place(mix, sample(f"kenney_impact/impactSoft_heavy_00{variant % 3}.ogg", .5), 0, .75)
        place(mix, drum("wood"), .07 + .012*variant, .12, .5)
    else:
        bonk = np.sin(2*np.pi*(520*t - 180*(1-np.exp(-t*14))*1.0))*np.exp(-t*16)
        place(mix, bonk*.45, 0, 1)
        place(mix, sample(f"kenney_impact/impactPlank_medium_00{variant}.ogg", .5), 0, .85)
        place(mix, sample(f"kenney_impact/impactWood_light_00{variant}.ogg", .35), .015, .6)
        place(mix, drum("wood"), .11, .1, -.4)
    return finish_effect(mix)

def turbo_barks():
    # Two dogs answering each other when the musher lifts the salmon.
    barks = [sample("oga/barking_01.ogg"), sample("oga/barking_02.ogg")]
    for variant, first in enumerate(barks):
        reply = barks[1 - variant]
        delay = len(first) / RATE + .045
        mix = np.zeros((round(delay * RATE) + len(reply), 2))
        place(mix, first, 0, 1.0)
        place(mix, reply, delay, .82)
        save(f"boost_{variant}", mix)

def effects():
    jingles = {"pickup": ([76,80,83,88], .12), "go": ([62,69,74], .12), "lap": ([74,78,81,86], .12),
               "finish": ([62,66,69,74,73,74,78,81], .18), "countdown": ([81], .12), "warning": ([78,74], .12),
               "final_lap": ([69,74,78,81,86], .13), "overtake": ([81,88], .1)}
    for name, (notes, spacing) in jingles.items():
        if name == "pickup":
            for variant, shift in enumerate((0, 2, -3)):
                save(f"pickup_{variant}", finish_effect(jingle(name, notes, spacing, shift)))
        else:
            save(name, finish_effect(jingle(name, notes, spacing)))
    for variant in range(3):
        save(f"throw_{variant}", finish_effect(whoosh(.3, 650 + 120*variant)))
    save("speed", finish_effect(whoosh(.45, 650)))
    turbo_barks()
    for variant in range(4):
        save(f"crash_{variant}", impact_variant("crash", variant))
    for variant in range(3):
        save(f"coconut_{variant}", impact_variant("coconut", variant))

def dogs():
    """Six bark variants, plus a howl, from CC0 recordings. Pitch is shifted per breed at runtime."""
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(SRC / "oga/dog_barking_mono.wav"),
                                   "-f", "f32le", "-ac", "1", "-ar", str(RATE), "pipe:1"])
    mono = np.frombuffer(raw, dtype="<f4").astype(float)
    hop = round(RATE*.01)
    frames = len(mono) // hop
    level = np.sqrt(np.mean(mono[:frames*hop].reshape(frames, hop)**2, axis=1) + 1e-12)
    active = 20*np.log10(level / level.max()) > -34
    spans, start, last = [], None, 0
    for i, on in enumerate(active):
        if on:
            start = i if start is None else start
            last = i
        elif start is not None and (i - last)*.01 > .12:
            spans.append((start, last + 1))
            start = None
    if start is not None:
        spans.append((start, last + 1))
    assert len(spans) == 4, spans
    barks = []
    for a, b in spans:
        chunk = mono[max(0, a*hop - round(RATE*.015)):(b*hop + round(RATE*.05))]
        barks.append(_trim(np.stack([chunk, chunk], axis=1), release=.05))
    barks.append(sample("oga/barking_01.ogg"))
    barks.append(sample("oga/barking_02.ogg"))
    for i, bark in enumerate(barks):
        save(f"dog_bark_{i}", bark, peak=.8)
    save("dog_howl", sample("oga/howl.ogg", release=.08), peak=.7)

def ui_sounds():
    ui = {"ui_hover": ("tick_001", .35), "ui_select": ("select_001", .6), "ui_confirm": ("confirmation_001", .7),
          "ui_back": ("back_001", .6), "ui_toggle": ("toggle_001", .55), "ui_open": ("open_001", .6),
          "ui_close": ("close_001", .6)}
    for name, (source, peak) in ui.items():
        save(name, sample(f"kenney_interface/{source}.ogg", 1.0), peak=peak)

def spectral(seconds, low, high, slope=0.0):
    """Band-limited stereo noise that loops without a seam, because it is built in the frequency domain."""
    n = round(seconds*RATE)
    freqs = np.maximum(np.fft.rfftfreq(n, 1/RATE), 1)
    response = 1/(1 + (low/freqs)**4) / (1 + (freqs/high)**4) * (freqs/1000)**slope
    out = np.stack([np.fft.irfft(np.fft.rfft(RNG.normal(size=n))*response, n) for _ in range(2)], axis=1)
    return out / out.std()

def cycles(seconds, count, phase=0.0):
    t = np.arange(round(seconds*RATE))/RATE
    return np.sin(2*np.pi*count*t/seconds + phase)[:, None]

def foley():
    length = 4.0
    glide = spectral(length, 450, 6500, -.4) * (1 + .16*cycles(length, 3) + .08*cycles(length, 7, 1.3))
    save("runner_glide", glide, peak=.5, quality=5)
    scrape = spectral(length, 1800, 10000) * (.78 + .22*cycles(length, 36)) * (1 + .15*cycles(length, 2))
    save("runner_scrape", scrape, peak=.5, quality=5)
    n = round(length*RATE)
    crunch = np.zeros((n, 2))
    t = np.arange(round(.04*RATE))/RATE
    for _ in range(int(length*48)):
        burst = RNG.normal(0, 1, len(t))*np.exp(-t*170)
        place(crunch, burst, RNG.uniform(0, length), RNG.uniform(.3, 1), RNG.uniform(-.5, .5), True)
    spec = np.fft.rfft(crunch, axis=0)
    freqs = np.maximum(np.fft.rfftfreq(n, 1/RATE), 1)[:, None]
    crunch = np.fft.irfft(spec/(1 + (100/freqs)**4)/(1 + (freqs/3200)**4), n, axis=0)
    save("runner_rough", crunch, peak=.55, quality=5)
    pant_length, pant_cycles = 3.0, 10
    envelope = np.zeros((round(pant_length*RATE), 2))
    burst = np.sin(np.pi*np.arange(round(.2*RATE))/round(.2*RATE))**2
    for i in range(pant_cycles):
        place(envelope, burst, i*pant_length/pant_cycles + .02, RNG.uniform(.7, 1), 0, True)
    breath = spectral(pant_length, 800, 4800)*.75 + spectral(pant_length, 220, 700)*.35
    save("dog_pant", breath*envelope[:, :1], peak=.5, quality=5)

def chirp(start, end, duration):
    t = np.arange(round(duration*RATE))/RATE
    return np.sin(2*np.pi*(start*t + (end-start)*t**2/(2*duration)))*np.sin(np.pi*t/duration)**2*(1 + .25*np.sin(2*np.pi*28*t))

def ambience():
    length = 16.0
    t = np.arange(round(length*RATE))/RATE
    gust = np.clip(.6 + .25*cycles(length, 1, .4) + .15*cycles(length, 3, 2.1), 0, 1)
    wind = spectral(length, 80, 900, -.3)*gust + spectral(length, 1400, 2600)*.08*gust**3
    save("ambience_alpine", wind, peak=.5, quality=4)
    water = spectral(length, 300, 6000, -.2)*(.55 + .12*cycles(length, 5))
    insects = spectral(length, 3800, 9000)*.09*(1 + .5*cycles(length, 64))
    jungle = water*.8 + insects
    for _ in range(9):
        start = RNG.uniform(1800, 3200)
        notes = [chirp(start, start*RNG.uniform(.7, 1.5), .09 + .05*RNG.random()) for _ in range(RNG.integers(2, 4))]
        when = RNG.uniform(0, length)
        for i, note in enumerate(notes):
            place(jungle, note, when + i*.13, .12 + .06*RNG.random(), RNG.uniform(-.8, .8), True)
    save("ambience_jungle", jungle, peak=.5, quality=4)
    candy = spectral(length, 5500, 12000)*.05*(1 + .4*cycles(length, 6))
    candy += spectral(length, 120, 600)*.05
    for note in RNG.choice([74, 76, 79, 81, 83, 86], 13):
        place(candy, voice(int(note), 1.6, "bell"), RNG.uniform(0, length), .11, RNG.uniform(-.7, .7), True)
    save("ambience_candy", candy, peak=.5, quality=4)
    city = spectral(length, 30, 380, -.5)*.7 + .05*np.sin(2*np.pi*60*t)[:, None]
    city += spectral(length, 200, 1600)*.18*np.clip(.5 + .5*cycles(length, 2, .7), 0, 1)
    city += spectral(length, 500, 2400)*.07*(1 + .3*cycles(length, 9))
    save("ambience_city", city, peak=.5, quality=4)

def andes_ambience():
    # High wind in the pass and distant whistles with a valley echo.
    length = 16.0
    gusts = .6 + .28*cycles(length, 2) + .12*cycles(length, 5)
    air = spectral(length, 170, 1500, -.45)*gusts + spectral(length, 2400, 4800)*.09*gusts**2
    for when, pan in [(2.4, -.7), (10.5, .65), (11.1, .58)]:
        call = chirp(1650, 930, .47)
        place(air, call, when, .45, pan, True)
        place(air, call, when+.35, .19, -pan, True)
    save("ambience_andes", air, peak=.5)

def write_readme():
    (OUT/"README.md").write_text("# Audio\n\nProcedural scores and effects are generated by `tools/build_audio.py`; impacts, dog voices and menu clicks are processed CC0 recordings (see `CREDITS.md`). 44.1 kHz Ogg Vorbis. Each course has a melodic stem and a synchronised drums stem for dynamic intensity, plus an ambience bed. Speed-reactive sled Foley and dog panting are seamless loops. Regenerate with Python, numpy and ffmpeg; sources are in `tools/audio_sources`. Runtime builds use the checked-in Ogg files.\n", encoding="utf-8")

if __name__ == "__main__":
    course_scores()
    andes_ambience()
    effects()
    dogs()
    ui_sounds()
    foley()
    ambience()
    music = [v["lufs"] for k, v in REPORT.items() if k.startswith("music_") and not k.endswith("_drive")]
    assert all(-30 < value < -12 for value in music), music
    write_readme()
    print(json.dumps(REPORT, indent=2))
