"""Independent reference decoding of the SpeechBridge command index."""


def expand(header):
    assert len(header)-4 == int.from_bytes(header[:4], "little")
    prefixes = {"~": ("where is the ",), "^": ("where are the ",), "?": ("where is ",),
                "[": ("open chrome ",), "]": ("open edge ",),
                "=": ("if free ram exceeds eight gigabytes run ",),
                ">": ("now open ",), "<": ("now show ",),
                "!": ("open ",), "@": ("where are ",), "+": ("switch to ",), "#": ("if free ram exceeds ",),
                "$": ("where is the ", "where is "), "%": ("where are the ", "where are ")}
    return [prefix+item[1:] for item in header[4:].decode("ascii").split("|")
            for prefix in prefixes.get(item[0], (item[0],))]
