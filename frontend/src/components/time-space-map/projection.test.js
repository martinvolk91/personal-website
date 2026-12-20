import fs from "fs";
import path from "path";
import {distanceKm, project, reachSummary, validateData, formatMinutes} from "./projection";

const data = validateData(
    JSON.parse(
        fs.readFileSync(
            path.join(__dirname, "../../../public/data/time-space-map/ubahn-2021-12-01.json"),
            "utf8"
        )
    )
);
const indexOf = (name) => data.stations.findIndex((s) => s.name === name);

// Rows of the time-space-maps dataset (datasets/time_space_ubahn_stations.csv):
// source, destination, minutes, destination_longitude_center, destination_latitude_center
const DATASET_ROWS = [
    ["Alaudagasse", "Alser Straße", 32.0, -12.659049409152953, 29.389597956702712],
    ["Floridsdorf", "Siebenhirten", 37.0, -16.107317470442027, -33.30997333992318],
    ["Ottakring", "Simmering", 26.0, 22.62291019438701, -12.814208299255176],
    ["Seestadt", "Hütteldorf", 48.0, -47.28009471236996, -8.282067615597317],
    ["Stephansplatz", "Schwedenplatz", 1.0, 0.7538744858498309, 0.6570184621337921],
    ["Zieglergasse", "Unter St. Veit", 28.0, -27.688184708344583, -4.16706462112039],
];

test("the data covers every station pair", () => {
    expect(data.stations).toHaveLength(95);
    expect(data.minutes.flat().every((m) => typeof m === "number" && m >= 0)).toBe(true);
});

test.each(DATASET_ROWS)("travel-time view matches the dataset: %s -> %s", (from, to, minutes, x, y) => {
    const s = indexOf(from);
    const d = indexOf(to);
    expect(data.minutes[s][d]).toBe(minutes);
    const [px, py] = project(data, s, "time")[d];
    expect(px).toBeCloseTo(x, 2);
    expect(py).toBeCloseTo(y, 2);
});

test("every station's distance from the centre is its travel time", () => {
    const s = indexOf("Karlsplatz");
    project(data, s, "time").forEach(([x, y], d) => {
        expect(Math.hypot(x, y)).toBeCloseTo(data.minutes[s][d], 6);
    });
});

test("stations keep their real direction: the two views differ only in distance", () => {
    const s = indexOf("Stephansplatz");
    const time = project(data, s, "time");
    project(data, s, "geo").forEach(([gx, gy], d) => {
        if (d === s) {
            return;
        }
        const [tx, ty] = time[d];
        // Parallel and pointing the same way: cross product 0, dot product positive
        expect((gx * ty - gy * tx) / (Math.hypot(gx, gy) * Math.hypot(tx, ty))).toBeCloseTo(0, 9);
        expect(gx * tx + gy * ty).toBeGreaterThan(0);
    });
});

test("distances are in kilometres", () => {
    // Stephansplatz to Karlsplatz, about 0.8 km
    expect(distanceKm(data.stations[indexOf("Stephansplatz")], data.stations[indexOf("Karlsplatz")])).toBeCloseTo(0.81, 1);
});

test("the centre station sits at the origin in both views", () => {
    const s = indexOf("Landstraße");
    expect(project(data, s, "time")[s]).toEqual([0, 0]);
    expect(project(data, s, "geo")[s]).toEqual([0, 0]);
});

test("reach summary counts the other stations", () => {
    const summary = reachSummary(data, indexOf("Karlsplatz"));
    expect(summary.total).toBe(94);
    expect(summary.within.map((w) => w.count)).toEqual(
        [...summary.within.map((w) => w.count)].sort((a, b) => a - b)
    );
    expect(summary.nearest.minutes).toBeLessThanOrEqual(summary.farthest.minutes);
});

test("formatMinutes", () => {
    expect(formatMinutes(21)).toBe("21 min");
    expect(formatMinutes(4.5)).toBe("4.5 min");
});
