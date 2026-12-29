"""Independent reference decoding of the SpeechBridge command index."""


def expand(header):
    assert len(header)-4 == int.from_bytes(header[:4], "little")
    prefixes = {"~": ("where is the ",), "^": ("where are the ",), "?": ("where is ",),
                "[": ("open chrome ",), "]": ("open edge ",),
                "=": ("if free ram exceeds eight gigabytes run ",),
                ">": ("now open ",), "<": ("now show ",),
                "!": ("open ",), "@": ("where are ",), "+": ("switch to ",), "#": ("if free ram exceeds ",),
                "$": ("where is the ", "where is "), "%": ("where are the ", "where are ")}
    apps = {"0": " in chrome", "1": " in edge", "2": " in key cad", "3": " in key cad schematic"}
    entries = [s[:-1] + apps[s[-1]] if s[-1] in apps else s for s in header[4:].decode("ascii").split("|")]
    return [prefix+item[1:] for item in entries
            for prefix in prefixes.get(item[0], (item[0],))]
