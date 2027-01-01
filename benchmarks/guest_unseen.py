"""Guest-only holdout. Generate the test data before observing any model output."""
import contextlib
import json
import os
from queue import SimpleQueue
import random
import subprocess
from threading import Event
import time


def cases(rng):
    def field(name, values):
        labels = list(values)
        rng.shuffle(labels)
        return "|".join([name, *labels])

    # Derive expectations from the generated data independently of the app.
    widths = rng.sample(range(110, 490, 10), 4)
    goal = rng.randrange(150, 450, 10) + 3
    nearest = min(widths, key=lambda n: abs(n - goal))
    yield (f"Select the strip width closest to {goal} mm.",
           [field("Strip width", (f"{n} mm" for n in widths))], [f"{nearest} mm"])

    def clock(minutes):
        return f"{minutes//60:02}:{minutes%60:02}"
    cutoff = rng.randrange(9*60, 16*60, 5)
    times = [cutoff - rng.randrange(5, 55, 5), cutoff, cutoff + rng.randrange(5, 25, 5),
             cutoff + rng.randrange(30, 60, 5)]
    yield (f"Choose the first session starting strictly after {clock(cutoff)}.",
           [field("Session start", map(clock, times))],
           [clock(min(t for t in times if t > cutoff))])

    animal = rng.choice(["Badger", "Otter", "Bison", "Rabbit", "Gazelle"])
    others = rng.sample(["Heron", "Salmon", "Gecko", "Iguana", "Parrot", "Trout"], 3)
    counts = rng.sample(range(3, 29), 4)
    pages = [(field("Emblem", others + [animal]), animal),
             (field("Frame count", map(str, counts)), str(min(counts)))]
    rng.shuffle(pages)
    yield ("Select the mammal as the emblem and the lowest available frame count.",
           [p for p, _ in pages], [label for _, label in pages])

    limit = rng.randrange(5, 26)
    yield (f"Select a pause shorter than {limit} seconds.",
           [field("Pause", (f"{n} seconds" for n in [limit, *rng.sample(range(limit+1, 70), 3)]))], [])


def fresh_cases(rng):
    """Separate holdout with new requests, field types and failure conditions."""
    def field(name, labels):
        rng.shuffle(labels)
        return "|".join([name, *labels])

    sound = rng.choice(["WAV", "FLAC", "MP3"])
    yield ("Pick the audio format.", [field("Export format", ["PNG", "JPEG", "BMP", sound])], [sound])

    pivot = rng.randrange(10, 30)
    levels = [pivot - 7, pivot - 2, pivot, pivot + 1]
    yield (f"Set brightness to the highest setting below {pivot}%.",
           [field("Brightness", [f"{n}%" for n in levels])],
           [f"{max(n for n in levels if n < pivot)}%"])

    season = rng.choice(["Winter", "Spring", "Summer", "Autumn"])
    shape = rng.choice([("Pentagon", 5), ("Triangle", 3), ("Hexagon", 6)])
    pages = [(field("Badge", ["Square", shape[0], "Circle"]), shape[0]),
             (field("Collection", ["Winter", "Spring", "Summer", "Autumn"]), season)]
    rng.shuffle(pages)
    yield (f"Choose {season} and a badge with {shape[1]} sides.",
           [p for p, _ in pages], [label for _, label in pages])

    target = rng.randrange(40, 90)
    offset = rng.randint(1, 6)
    yield (f"Pick the nearest speed to {target} rpm.",
           [field("Speed", [f"{n} rpm" for n in (target - offset, target + offset, target + 15)])], [])


def challenge(rng):
    """Four independent cases reserved for the frozen candidate."""
    def field(name, labels):
        rng.shuffle(labels)
        return "|".join([name, *labels])

    countries = {"Portugal":"Lisbon","Peru":"Lima","Japan":"Tokyo","Greece":"Athens"}
    country = rng.choice(list(countries))
    yield (f"Please choose the capital of {country}.",
           [field("City", list(countries.values()))], [countries[country]])

    weights = rng.sample(range(10, 90), 4)
    yield ("Pick the heaviest parcel.",
           [field("Weight", [f"{n} kg" for n in weights])], [f"{max(weights)} kg"])

    color = rng.choice(["Violet", "Scarlet", "Gold"])
    instrument = rng.choice(["Harp", "Violin", "Cello"])
    fields = [(field("Ink", ["Violet", "Scarlet", "Gold"]), color),
              (field("Icon", ["Trumpet", "Drum", instrument, "Flute"]), instrument)]
    rng.shuffle(fields)
    yield (f"Select the string instrument and use {color} ink.",
           [x for x, _ in fields], [v for _, v in fields])

    length = rng.randrange(50, 100)
    yield (f"Choose a cable longer than {length} m.",
           [field("Cable length", [f"{n} m" for n in [length, *rng.sample(range(1, length), 3)]])], [])


def review_cases(rng):
    """Separate holdout for the pre-dispatch review experiment."""
    def field(name, labels):
        rng.shuffle(labels)
        return "|".join([name, *labels])

    fruit = rng.choice(["Peach", "Mango", "Plum"])
    yield ("Pick the stone fruit.", [field("Produce", ["Lettuce", "Radish", fruit, "Onion"])], [fruit])

    speeds = rng.sample(range(21, 99), 4)
    yield ("Select the slowest vehicle.",
           [field("Speed", [f"{n} mph" for n in speeds])], [f"{min(speeds)} mph"])

    names = ["Jade", "Cobalt", "Coral"]
    theme = rng.choice(names)
    land = rng.choice(["Spain", "Norway", "Italy"])
    pair = [(field("Theme", names), theme), (field("Destination", [land, "Chile", "India"]), land)]
    rng.shuffle(pair)
    yield (f"Set the theme to {theme} and choose the European country.",
           [p for p, _ in pair], [v for _, v in pair])

    yield ("Pick the brass instrument.", [field("Sound", ["Piano", "Guitar", "Oboe", "Cello"])], [])


def evaluate(count, disc, chat, process):
    from skyfall import host, preview
    host.compiled_helper = lambda *_: contextlib.nullcontext(str(disc / "DesktopHost.exe"))
    config = json.loads((disc/"trial.json").read_text())
    seed = config["seed"] or int.from_bytes(os.urandom(4))
    suite = challenge if config["challenge"] else cases
    trials = list(suite(random.Random(seed)))
    if config["fresh"]:
        additional = review_cases if config["challenge"] else fresh_cases
        trials.extend(additional(random.Random(seed)))
    print("Seed", seed)
    lines = []
    for goal, fields, expected in trials:
        print("Trial", goal, fields)
        calls, attempts = [], []
        def infer(*args, **kwargs):
            calls.append(1)
            return chat(*args, **kwargs)
        with process("Panel.exe", *fields, stdout=subprocess.PIPE, text=True) as panel, host.Desktop() as desktop:
            if panel.stdout.readline().strip() != "ready":
                raise AssertionError("Form unavailable")
            time.sleep(.5)
            initial = desktop.snapshot()
            if initial.get("pid") != panel.pid:
                raise AssertionError(("Wrong foreground", initial.get("window")))
            raw = desktop.request
            def guarded(op, **params):
                if op == "press":
                    attempts.append(params.get("id"))
                elif op not in ("snapshot", "catalog", "resolve"):
                    raise AssertionError("Out of scope: " + op)
                result = raw(op, **params)
                if op == "snapshot" and (result.get("pid") != panel.pid or
                                        result.get("hwnd") != initial["hwnd"] or result.get("protectedContent")):
                    raise AssertionError("Form lost")
                return result
            desktop.request = guarded
            session = preview.Preview(SimpleQueue(), general=True)
            session.agent.compact_choices = config["compact"]
            session.agent.chat = infer
            error = None
            start = time.monotonic()
            try:
                ok, reply = session.open(desktop, Event(), goal)
            except Exception as exc:
                error = type(exc).__name__
                ok, reply = False, str(exc)
            elapsed = time.monotonic() - start
            time.sleep(.6)
            panel.terminate()
            events = panel.communicate(timeout=5)[0].splitlines()
        passed = (not error and calls and ok == bool(expected) and events == expected
                  and len(attempts) == len(expected))
        if not expected:
            passed = passed and reply == "No unambiguous requested option."
        verdict = "PASS" if passed else "FAIL"
        print(verdict, "expected", expected, "observed", events, "attempts", attempts, "reply", ok, reply)
        lines.append(f"{verdict}  {goal}\n  expected {expected}  got {events}  calls {len(calls)}  {elapsed:.1f}s")
        if not passed:
            lines.append(f"  {error or ('claimed success' if ok else 'declined')} {reply[:70]}")
    mode = "compact" if config["compact"] else "original"
    return f"Qwen 3.5 {config['size']} {mode}  seed {seed}   {count} preflight checks\n" + "\n".join(lines)
