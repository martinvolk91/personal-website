// Figures for the Time-Space Map write-up.
// ProjectionDiagram is a made-up example; StephansplatzMaps draws the real network
// from timeSpaceMapData.js, which is derived from the demo's data file.
import {useTheme} from "styled-components";
import {fromStephansplatz} from "./timeSpaceMapData";

// Official Wiener Linien line colours. They mark lines only; text stays in currentColor.
export const LINE_COLOURS = {U1: "#E3000F", U2: "#A862A4", U3: "#EF7C00", U4: "#00963F", U6: "#9D6930"};

// Theme-dependent colours. Text always uses currentColor (the theme's ink).
const PALETTE = {
    light: {surface: "#F5F2E8", accent: "#316e7e"}, // accent: --primary-dark
    dark: {surface: "#27272A", accent: "#61DBFB"}, // accent: --primary
};

function usePalette() {
    const theme = useTheme();
    return PALETTE[theme && theme.name === "dark" ? "dark" : "light"];
}

// Halo so labels stay legible where they cross lines
const halo = (surface) => ({paintOrder: "stroke", stroke: surface, strokeWidth: 4, strokeLinejoin: "round"});

// Polar to screen: bearing in degrees clockwise from north, radius in map units
const polar = (cx, cy, scale) => (r, bearing) => {
    const a = (bearing * Math.PI) / 180;
    return [cx + r * scale * Math.sin(a), cy - r * scale * Math.cos(a)];
};

// Two panels side by side on wide screens, stacked on narrow ones
const panelsStyle = {display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "1rem 1.5rem"};
const panelStyle = (w) => ({flex: `1 1 ${w - 40}px`, width: "100%", maxWidth: `${w}px`, height: "auto"});

const MIN_PER_KM = 10 / 3; // the Geography scale: 3 km of real distance = 10 minutes on the map

/* Rings, labelled along one bearing (from the ring labelFrom outwards) */
function Rings({cx, cy, scale, rings, label, surface, labelBearing = 148, labelFrom = 0}) {
    const at = polar(cx, cy, scale);
    return (
        <g>
            {rings.map((r) => (
                <circle key={r} cx={cx} cy={cy} r={r * scale} fill="none" stroke="currentColor"
                        strokeOpacity="0.22" strokeWidth="1" strokeDasharray="3 4"/>
            ))}
            {rings.filter((r) => r >= labelFrom).map((r) => {
                const [x, y] = at(r, labelBearing);
                return (
                    <text key={r} x={x} y={y + 4} textAnchor="middle" fontSize="11" fillOpacity="0.7"
                          style={halo(surface)}>{label(r)}</text>
                );
            })}
        </g>
    );
}

function PanelHeading({x, title, subtitle}) {
    return (
        <>
            <text x={x} y="17" textAnchor="middle" fontSize="14" fontWeight="600">{title}</text>
            <text x={x} y="35" textAnchor="middle" fontSize="12" fillOpacity="0.75">{subtitle}</text>
        </>
    );
}

/* 1. The projection on a made-up example: same direction, distance = travel time */
const TOY = [
    // name, km, minutes, bearing, label offset (dx, dy) and anchor on each panel
    {name: "A", km: 4.5, min: 7, bearing: 20, geoLabel: [10, -6, "start"], timeLabel: [10, -4, "start"]},
    {name: "B", km: 1.5, min: 15, bearing: 284, geoLabel: [0, -12, "middle"], timeLabel: [0, -12, "middle"]},
    {name: "C", km: 3.3, min: 25, bearing: 200, geoLabel: [-10, 4, "end"], timeLabel: [10, 6, "start"]},
    {name: "D", km: 8.4, min: 17, bearing: 88, geoLabel: [0, -12, "middle"], timeLabel: [2, 22, "middle"]},
];

export function ProjectionDiagram() {
    const {surface, accent} = usePalette();
    const W = 300, H = 304;
    const cx = 150, cy = 172, scale = 4; // 4 px per minute (or per 0.3 km)
    const at = polar(cx, cy, scale);
    const textStyle = halo(surface);
    const rays = TOY.map((s) => {
        const [x, y] = at(33, s.bearing);
        return (
            <line key={s.name} x1={cx} y1={cy} x2={x} y2={y} stroke="currentColor" strokeOpacity="0.3"
                  strokeWidth="1"/>
        );
    });
    const centre = (
        <>
            <circle cx={cx} cy={cy} r="5.5" fill="currentColor" stroke={surface} strokeWidth="2"/>
            <text x={cx - 8} y={cy + 20} textAnchor="end" fontSize="12" style={textStyle}>your station</text>
        </>
    );
    const north = (id) => (
        <g transform="translate(22, 62)" fillOpacity="0.75">
            <line x1="0" y1="14" x2="0" y2="0" stroke="currentColor" strokeOpacity="0.75" strokeWidth="1.5"
                  markerEnd={`url(#${id})`}/>
            <text x="0" y="28" textAnchor="middle" fontSize="11">N</text>
        </g>
    );
    const dot = (x, y, s) => (
        <circle cx={x} cy={y} r="6" fill={accent} stroke={surface} strokeWidth="2">
            <title>{`Station ${s.name}: ${s.km} km away, ${s.min} minutes by metro`}</title>
        </circle>
    );

    return (
        <div style={panelsStyle}>
            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby="tsm-proj-geo-title tsm-proj-geo-desc"
                 style={panelStyle(W)}>
                <title id="tsm-proj-geo-title">A made-up example on the real map</title>
                <desc id="tsm-proj-geo-desc">
                    Your station sits in the middle, with dashed rings at 3, 6 and 9 kilometres. Four
                    stations lie around it: A is 4.5 km to the north-north-east, B is 1.5 km to the west,
                    C is 3.3 km to the south-south-west and D is 8.4 km to the east.
                </desc>
                <defs>
                    <marker id="tsm-proj-north-geo" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6"
                            markerHeight="6" orient="auto">
                        <path d="M0,0 L10,5 L0,10 z" fill="currentColor"/>
                    </marker>
                </defs>
                <g fontFamily="inherit" fontSize="13" fill="currentColor">
                    <PanelHeading x={cx} title="Real map" subtitle="rings every 3 km"/>
                    {north("tsm-proj-north-geo")}
                    <Rings cx={cx} cy={cy} scale={scale} rings={[10, 20, 30]} surface={surface}
                           label={(r) => `${r * 0.3} km`}/>
                    {rays}
                    {centre}
                    {TOY.map((s) => {
                        const [x, y] = at(s.km * MIN_PER_KM, s.bearing);
                        const [dx, dy, anchor] = s.geoLabel;
                        return (
                            <g key={s.name}>
                                {dot(x, y, s)}
                                <text x={x + dx} y={y + dy} textAnchor={anchor} style={textStyle}>
                                    <tspan fontWeight="600">{s.name}</tspan> {s.km} km
                                </text>
                            </g>
                        );
                    })}
                </g>
            </svg>

            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby="tsm-proj-time-title tsm-proj-time-desc"
                 style={panelStyle(W)}>
                <title id="tsm-proj-time-title">The same example on the time map</title>
                <desc id="tsm-proj-time-desc">
                    The same four stations, each on the same ray from your station as before, but now at a
                    distance equal to its travel time, with rings at 10, 20 and 30 minutes. A, 7 minutes
                    away, and D, 17 minutes away, have moved inwards. B, 15 minutes away, and C, 25 minutes
                    away, have moved outwards. Faint outlines show where each station was on the real map.
                </desc>
                <defs>
                    <marker id="tsm-proj-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6"
                            markerHeight="6" orient="auto-start-reverse">
                        <path d="M0,0 L10,5 L0,10 z" fill="currentColor"/>
                    </marker>
                    <marker id="tsm-proj-north-time" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6"
                            markerHeight="6" orient="auto">
                        <path d="M0,0 L10,5 L0,10 z" fill="currentColor"/>
                    </marker>
                </defs>
                <g fontFamily="inherit" fontSize="13" fill="currentColor">
                    <PanelHeading x={cx} title="Time map" subtitle="rings every 10 minutes"/>
                    {north("tsm-proj-north-time")}
                    <Rings cx={cx} cy={cy} scale={scale} rings={[10, 20, 30]} surface={surface}
                           label={(r) => `${r} min`}/>
                    {rays}
                    {centre}
                    {TOY.map((s) => {
                        const from = s.km * MIN_PER_KM;
                        const [gx, gy] = at(from, s.bearing);
                        const [x, y] = at(s.min, s.bearing);
                        // Arrow along the ray, from the old position to the new one, clear of both dots
                        const step = Math.sign(s.min - from) * (9 / scale);
                        const [ax, ay] = at(from + step, s.bearing);
                        const [bx, by] = at(s.min - step, s.bearing);
                        const [dx, dy, anchor] = s.timeLabel;
                        return (
                            <g key={s.name}>
                                <circle cx={gx} cy={gy} r="6" fill="none" stroke="currentColor"
                                        strokeOpacity="0.5" strokeWidth="1.5" strokeDasharray="2 2"/>
                                <line x1={ax} y1={ay} x2={bx} y2={by} stroke="currentColor" strokeOpacity="0.7"
                                      strokeWidth="1.5" markerEnd="url(#tsm-proj-arrow)"/>
                                {dot(x, y, s)}
                                <text x={x + dx} y={y + dy} textAnchor={anchor} style={textStyle}>
                                    <tspan fontWeight="600">{s.name}</tspan> {s.min} min
                                </text>
                            </g>
                        );
                    })}
                </g>
            </svg>
        </div>
    );
}

/* 2. The real network around Stephansplatz: geography and travel time */
const LABELLED = {
    // station name -> label offset (dx, dy) and anchor, per panel
    Stephansplatz: {geo: [0, 18, "middle"], time: [0, 18, "middle"]},
    Leopoldau: {geo: [-7, -6, "end"], time: [8, 12, "start"]},
    Siebenhirten: {geo: [8, 12, "start"], time: [8, 12, "start"]},
    Schottentor: {geo: [-7, -6, "end"], time: [-7, -6, "end"]},
};

export function StephansplatzMaps() {
    const {surface} = usePalette();
    const {centre, stations, lines} = fromStephansplatz;
    const W = 320, H = 330;
    const cx = 160, cy = 184, scale = 3.9;
    const at = polar(cx, cy, scale);
    const textStyle = halo(surface);

    // minEnd: only name line ends at least this far out (map units), so labels stay clear of the centre.
    // ringBearing: where the ring labels go, picked to sit clear of the lines in that panel.
    // The innermost ring is left unlabelled: the centre is crowded and the subtitle gives the step.
    const panel = (key, title, subtitle, ringLabel, ringBearing, minEnd, position) => {
        const pts = stations.map(position);
        return (
            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`tsm-${key}-title tsm-${key}-desc`}
                 style={panelStyle(W)}>
                <title id={`tsm-${key}-title`}>{title === "Geography"
                    ? "The U-Bahn around Stephansplatz on the real map"
                    : "The U-Bahn around Stephansplatz by travel time"}</title>
                <desc id={`tsm-${key}-desc`}>
                    {title === "Geography"
                        ? "All 95 stations at their real positions around Stephansplatz, with the five lines " +
                        "drawn between them and rings at 3, 6 and 9 kilometres. The U1 runs from Oberlaa in " +
                        "the south to Leopoldau in the north-east; the U6 runs north to south through the " +
                        "west of the city; the U2 runs east to Seestadt."
                        : "The same stations, each in roughly the same direction from Stephansplatz but at a " +
                        "distance equal to its travel time, with rings at 10, 20 and 30 minutes. The U1 " +
                        "towards Leopoldau is pulled in: Leopoldau is 18 minutes away. The U6, which needs a " +
                        "change, is pushed out: Siebenhirten, at its southern end, is 27 minutes away, " +
                        "although it is about as far from Stephansplatz as Leopoldau, 9.7 km."}
                </desc>
                <g fontFamily="inherit" fontSize="12" fill="currentColor">
                    <PanelHeading x={cx} title={title} subtitle={subtitle}/>
                    <Rings cx={cx} cy={cy} scale={scale} rings={[10, 20, 30]} surface={surface}
                           label={ringLabel} labelBearing={ringBearing} labelFrom={20}/>

                    {/* Lines, as straight segments between stations */}
                    {Object.entries(lines).map(([line, idx]) => (
                        <polyline key={line} points={idx.map((i) => pts[i].map((v) => v.toFixed(1)).join(",")).join(" ")}
                                  fill="none" stroke={LINE_COLOURS[line]} strokeWidth="2.5"
                                  strokeLinejoin="round" strokeLinecap="round"/>
                    ))}

                    {/* Line names at both ends of every line */}
                    {Object.entries(lines).map(([line, idx]) => [idx[0], idx[idx.length - 1]]
                        .map((i) => {
                            const [x, y] = pts[i];
                            const r = Math.hypot(x - cx, y - cy);
                            if (r < minEnd * scale) return null;
                            const [lx, ly] = [x + ((x - cx) / r) * 13, y + ((y - cy) / r) * 13 + 4];
                            return (
                                <text key={`${line}-${i}`} x={lx} y={ly} textAnchor="middle" fontSize="11"
                                      fontWeight="600" style={textStyle}>{line}</text>
                            );
                        }))}

                    {/* Stations */}
                    {stations.map(([name, km, min], i) => {
                        const [x, y] = pts[i];
                        return (
                            <g key={name}>
                                <title>{i === centre
                                    ? `${name}: the centre`
                                    : `${name}: ${km.toFixed(1)} km away, ${min} min by metro`}</title>
                                <circle cx={x} cy={y} r="7" fill="transparent"/>
                                <circle cx={x} cy={y} r={i === centre ? 5 : 2.6}
                                        fill={i === centre ? "currentColor" : surface}
                                        stroke={i === centre ? surface : "currentColor"}
                                        strokeOpacity={i === centre ? 1 : 0.75}
                                        strokeWidth={i === centre ? 2 : 1.2}/>
                            </g>
                        );
                    })}

                    {/* Stations named in the text */}
                    {stations.map(([name], i) => {
                        const spec = LABELLED[name];
                        if (!spec) return null;
                        const [x, y] = pts[i];
                        const [dx, dy, anchor] = spec[key];
                        return (
                            <text key={name} x={x + dx} y={y + dy} textAnchor={anchor}
                                  fontWeight={i === centre ? 600 : 400} style={textStyle}>{name}</text>
                        );
                    })}
                </g>
            </svg>
        );
    };

    return (
        <>
            <div style={panelsStyle}>
                {panel("geo", "Geography", "real positions, rings every 3 km", (r) => `${r * 0.3} km`, 310, 6,
                    ([, km, , geoBearing]) => at(km * MIN_PER_KM, geoBearing))}
                {panel("time", "Travel time", "rings every 10 minutes", (r) => `${r} min`, 195, 17,
                    ([, , min, , timeBearing]) => at(min, timeBearing))}
            </div>
            <LineLegend/>
        </>
    );
}

/* Legend for the line colours */
export function LineLegend() {
    const entries = Object.entries(LINE_COLOURS);
    return (
        <svg viewBox="0 0 300 24" role="img" aria-label="Line colours: U1 red, U2 purple, U3 orange, U4 green, U6 brown"
             style={{width: "300px", maxWidth: "100%", height: "auto", marginTop: "0.75rem"}}>
            <g fontFamily="inherit" fontSize="12" fill="currentColor" fillOpacity="0.85">
                {entries.map(([line, colour], i) => (
                    <g key={line} transform={`translate(${8 + i * 60}, 12)`}>
                        <line x1="0" x2="22" y1="0" y2="0" stroke={colour} strokeWidth="3" strokeLinecap="round"/>
                        <text x="28" y="4">{line}</text>
                    </g>
                ))}
            </g>
        </svg>
    );
}
