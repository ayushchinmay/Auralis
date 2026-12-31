"""Read aggregate lab telemetry. No guest commands, shared folders or stored images."""
import argparse
import json
import struct

from benchmarks.guest_practice import guest_frame

FIELDS = ("halted episodes completed clean holdouts passed revisions saved batches "
          "repositioned pairs baseline_keys learned_keys").split()


def decode(image):
    # Locate the version prefix. Only accept complete frames at native resolution.
    colors = {(0, 0, 128): 0, (255, 215, 0): 1}
    if image.width < 864:
        raise ValueError("Dashboard too narrow")
    pixels = image.load()
    for y in range(min(image.height - 6, 200)):
        if pixels[1, y] != (255, 215, 0):
            continue
        try:
            bits = [colors[pixels[1 + i % 288 * 3, y + i // 288 * 3]] for i in range(864)]
        except KeyError:
            continue
        data = sum(b << i for i, b in enumerate(bits)).to_bytes(108, "little")
        if data[:4] != b"ARL1":
            continue
        checksum = 2166136261
        for byte in data[:-4]:
            checksum = (checksum ^ byte) * 16777619 & 0xffffffff
        if checksum != int.from_bytes(data[-4:], "little"):
            continue
        counters = struct.unpack("<25I", data[4:-4])
        report = dict(zip(FIELDS, counters[:13], strict=True))
        if (max(counters) > 100000000 or report["halted"] > 1
                or not report["clean"] <= report["completed"] <= report["episodes"]
                or not report["passed"] <= report["holdouts"] <= report["episodes"]
                or not 2 * report["completed"] <= report["saved"] <= report["revisions"]):
            raise ValueError("Inconsistent guest counters")
        # Cumulative totals include restored training sessions. Never sum snapshots.
        costs = list(zip(counters[13::2], counters[14::2], strict=True))
        if any(not n <= keys <= 80 * n for n, keys in costs):
            raise ValueError("Unexpected training cost")
        report["training"] = costs
        return report
    raise ValueError("No intact ARL1 practice dashboard")


def policy(training):
    """Order is forward/reverse within each third of the estimated list."""
    result = []
    for i in range(0, 6, 2):
        (n, a), (m, b) = training[i:i+2]
        if not n or not m:
            result.append("unknown")
            continue
        # Shrink sparse means toward the pooled cost of this rank bucket.
        prior = (a + b) / (n + m)
        result.append("reverse" if (b + prior) / (m + 1) < (a + prior) / (n + 1)
                      else "forward")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("machine")
    args = parser.parse_args()
    with guest_frame(args.machine) as image:
        report = decode(image)
    print(json.dumps(report))
    print("Estimated lowest cost directions:", policy(report["training"]))


if __name__ == "__main__":
    main()
