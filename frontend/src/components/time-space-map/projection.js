// Data loading and map projections for the time-space map (/TimeSpaceMap).
//
// The data file is written by tools/time-space-map/export_data.py from the
// time-space-maps project's demo dataset. Positions are in "map minutes":
// x points east, y points north, and the centre station sits at (0, 0).

export const DATA_URL = "/data/time-space-map/ubahn-2021-12-01.json";

// Wiener Linien line colours, in line order. Identity is never colour alone:
// line names are drawn at the ends of every line and listed next to stations.
export const LINES = [
    {id: "U1", color: "#E3000F"},
    {id: "U2", color: "#A862A4"},
    {id: "U3", color: "#EF7C00"},
    {id: "U4", color: "#00963F"},
    {id: "U6", color: "#9D6930"},
];
export const LINE_COLOR = Object.fromEntries(LINES.map(({id, color}) => [id, color]));

// Geography view: kilometres drawn at 10/3 map minutes per km, close to the
// network's median of 3.36 minutes per km between stations. The same rings
// then read 3, 6, 9 ... km instead of 10, 20, 30 ... minutes.
export const MINUTES_PER_KM = 10 / 3;
const KM_PER_DEG_LAT = 110.574;
const KM_PER_DEG_LON_AT_EQUATOR = 111.32;

/**
 * Offset of `station` from `center` in kilometres, [east, north]. A degree of
 * longitude is cos(latitude) times shorter than at the equator, about two
 * thirds of a degree of latitude in Vienna.
 */
export function offsetKm(center, station) {
    const meanLat = (((center.lat + station.lat) / 2) * Math.PI) / 180;
    return [
        (station.lon - center.lon) * KM_PER_DEG_LON_AT_EQUATOR * Math.cos(meanLat),
        (station.lat - center.lat) * KM_PER_DEG_LAT,
    ];
}

/** Straight-line distance between two stations in kilometres. */
export function distanceKm(a, b) {
    return Math.hypot(...offsetKm(a, b));
}

/**
 * Travel-time view: each station keeps its real direction from the centre,
 * and its distance from the centre is the travel time in minutes. Matches the
 * destination_*_center columns of the time-space-maps dataset.
 */
export function timePosition(center, station, minutes) {
    const [east, north] = offsetKm(center, station);
    const km = Math.hypot(east, north);
    if (km === 0) {
        return [0, 0];
    }
    return [(east / km) * minutes, (north / km) * minutes];
}

/** Geography view: the station's real position relative to the centre. */
export function geoPosition(center, station) {
    const [east, north] = offsetKm(center, station);
    return [east * MINUTES_PER_KM, north * MINUTES_PER_KM];
}

/** Positions of all stations (array of [x, y]) for a centre station index and view. */
export function project(data, centerIndex, view) {
    const center = data.stations[centerIndex];
    const row = data.minutes[centerIndex];
    return data.stations.map((station, i) =>
        view === "geo" ? geoPosition(center, station) : timePosition(center, station, row[i])
    );
}

/** Checks the shape of the loaded JSON and returns it, or throws. */
export function validateData(data) {
    const n = data && Array.isArray(data.stations) ? data.stations.length : 0;
    const ok =
        n > 0 &&
        Array.isArray(data.minutes) &&
        data.minutes.length === n &&
        data.minutes.every((row) => Array.isArray(row) && row.length === n) &&
        data.lines &&
        LINES.every(({id}) => Array.isArray(data.lines[id]));
    if (!ok) {
        throw new Error("Unexpected data format");
    }
    return data;
}

/** Summary of how far everything is from the centre station. */
export function reachSummary(data, centerIndex) {
    const row = data.minutes[centerIndex];
    const others = row
        .map((minutes, i) => ({i, minutes}))
        .filter(({i}) => i !== centerIndex);
    const within = [10, 20, 30, 40].map((limit) => ({
        limit,
        count: others.filter(({minutes}) => minutes <= limit).length,
    }));
    const sorted = [...others].sort((a, b) => a.minutes - b.minutes);
    const average = others.reduce((sum, {minutes}) => sum + minutes, 0) / others.length;
    return {
        within,
        total: others.length,
        nearest: sorted[0],
        farthest: sorted[sorted.length - 1],
        average,
    };
}

/** "21 min", "4.5 min" */
export function formatMinutes(minutes) {
    const rounded = Math.round(minutes * 10) / 10;
    return `${Number.isInteger(rounded) ? rounded : rounded.toFixed(1)} min`;
}
