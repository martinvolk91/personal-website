"""Export the Vienna U-Bahn time-space map data for the website.

Reads the demo dataset of the time-space-maps project
(https://github.com/martinvolk91/time-space-maps, datasets/time_space_ubahn_stations.csv:
tab-separated, one row per (source, destination) station pair) and writes the
compact JSON the /TimeSpaceMap page loads:

    {
      "snapshot": "...",                       # when the travel times were retrieved
      "stations": [{"id", "name", "lon", "lat", "lines": ["U1", ...]}, ...],
      "lines": {"U1": [station index, ... in line order], ...},
      "minutes": [[...], ...]                  # minutes[s][d]: travel time from s to d,
    }                                          # as labelled in the dataset

The map positions are not stored: the page recomputes them from the station
coordinates and travel times with the same formula as the original notebook,
which reproduces the dataset's destination_*_center columns exactly (checked
below).

Usage: python3 export_data.py <time_space_ubahn_stations.csv> <output.json>
Standard library only.
"""
import csv
import json
import math
import sys

LINES = ["U1", "U2", "U3", "U4", "U6"]


def as_is_position(src, dst, minutes):
    """The original notebook's projection: bearing from raw degree differences."""
    dlat = dst["lat"] - src["lat"]
    dlon = dst["lon"] - src["lon"]
    if dlat == 0 and dlon == 0:
        return 0.0, 0.0
    angle = math.atan(abs(dlon) / abs(dlat)) if dlat != 0 else math.pi / 2
    x = math.sin(angle) * minutes * math.copysign(1, dlon)
    y = math.cos(angle) * minutes * math.copysign(1, dlat)
    return x, y


def main(csv_path, out_path):
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))

    names = sorted({r["destination_name"] for r in rows})
    index = {name: i for i, name in enumerate(names)}
    stations = [None] * len(names)
    seq = {line: {} for line in LINES}

    for r in rows:
        i = index[r["destination_name"]]
        if stations[i] is None:
            stations[i] = {
                "id": int(r["destination"]),
                "name": r["destination_name"],
                "lon": round(float(r["destination_longitude"]), 7),
                "lat": round(float(r["destination_latitude"]), 7),
                "lines": [line for line in LINES if r[f"stop_seq_count_{line}"]],
            }
        for line in LINES:
            value = r[f"stop_seq_count_{line}"]
            if value:
                seq[line][i] = float(value)

    lines = {line: sorted(seq[line], key=seq[line].get) for line in LINES}

    n = len(names)
    minutes = [[None] * n for _ in range(n)]
    for r in rows:
        s, d = index[r["source_name"]], index[r["destination_name"]]
        t = float(r["time"])
        minutes[s][d] = int(t) if t == int(t) else t

    assert all(v is not None for row in minutes for v in row), "missing station pairs"

    # The positions recomputed from the exported (rounded) coordinates must match
    # the dataset's own columns.
    worst = 0.0
    for r in rows:
        s, d = index[r["source_name"]], index[r["destination_name"]]
        x, y = as_is_position(stations[s], stations[d], minutes[s][d])
        worst = max(worst,
                    abs(x - float(r["destination_longitude_center"])),
                    abs(y - float(r["destination_latitude_center"])))
    assert worst < 0.01, f"positions differ from the dataset by up to {worst} min"

    data = {
        "snapshot": "Wednesday 1 December 2021, 12:00",
        "source": "Wiener Linien open data and journey planner, via github.com/martinvolk91/time-space-maps",
        "stations": stations,
        "lines": lines,
        "minutes": minutes,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{n} stations, {n * n} pairs, positions match the dataset to {worst:.1e} min -> {out_path}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
