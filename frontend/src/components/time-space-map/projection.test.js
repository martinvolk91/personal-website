import fs from "fs";
import path from "path";
import {project, reachSummary, validateData, formatMinutes} from "./projection";

const data = validateData(
    JSON.parse(
        fs.readFileSync(
            path.join(__dirname, "../../../public/data/time-space-map/ubahn-2021-12-01.json"),
            "utf8"
        )
    )
);
const indexOf = (name) => data.stations.findIndex((s) => s.name === name);

// Rows of the original demo dataset (datasets/time_space_ubahn_stations.csv):
// source, destination, minutes, destination_longitude_center, destination_latitude_center
const DATASET_ROWS = [
    ["Alaudagasse", "Alser Straße", 36.0, -19.442743560412605, 30.298180190302425],
    ["Seestadt", "Hütteldorf", 54.0, -53.63093615013652, -6.302593724807229],
    ["Stephansplatz", "Schwedenplatz", 1.0, 0.8632637416192811, 0.5047531202533363],
    ["Floridsdorf", "Siebenhirten", 36.0, -21.04511886152182, -29.207926528674],
    ["Ottakring", "Simmering", 26.0, 24.303121387594043, -9.238955071861156],
];

test("the data covers every station pair", () => {
    expect(data.stations).toHaveLength(95);
    expect(data.minutes.flat().every((m) => typeof m === "number" && m >= 0)).toBe(true);
});

test.each(DATASET_ROWS)("travel-time view matches the original dataset: %s -> %s", (from, to, minutes, x, y) => {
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
