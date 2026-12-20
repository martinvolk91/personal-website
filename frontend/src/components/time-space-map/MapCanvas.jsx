import React from "react";
import styled, {keyframes, useTheme} from "styled-components";
import {LINES, LINE_COLOR, MINUTES_PER_KM, distanceKm, formatMinutes, project} from "./projection";

const DURATION = 800; // ms, for re-centring and switching views
const EDGE = 22; // px kept free around the outermost station
const CHAR_WIDTH = 6.6; // rough width of one character of a 12px label
const BADGE_WIDTH = 26;
const SMALL_MAP = 520; // px; below this, line ends show only the line badge
const LABEL_GAP = 6; // px kept between names

const easeInOutCubic = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

const pulse = keyframes`
  from {
    transform: scale(1);
    opacity: 0.55;
  }
  to {
    transform: scale(2.6);
    opacity: 0;
  }
`;

const StyledFrame = styled.div`
  position: relative;
  width: 100%;
  aspect-ratio: 1 / 1;

  svg {
    display: block;
    width: 100%;
    height: 100%;
    overflow: hidden;
    user-select: none;
    touch-action: manipulation;
  }

  .hit {
    cursor: pointer;
  }

  .center-pulse {
    transform-box: fill-box;
    transform-origin: center;
  }

  @media (prefers-reduced-motion: no-preference) {
    .center-pulse {
      animation: ${pulse} 2.2s ease-out infinite;
    }
  }

  .tooltip-card {
    position: absolute;
    z-index: 2;
    min-width: 11rem;
    max-width: 16rem;
    padding: 0.55rem 0.75rem;
    border-radius: 0.6rem;
    pointer-events: none;
    font-size: 0.85rem;
    line-height: 1.35;
    color: ${({theme}) => theme.color};
    background: ${({theme}) => (theme.name === "light" ? "#ffffff" : "#34343a")};
    border: 1px solid ${({theme}) => (theme.name === "light" ? "rgba(69, 65, 60, 0.18)" : "rgba(251, 253, 255, 0.16)")};
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.18);

    .value {
      font-size: 1.15rem;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }

    .muted {
      opacity: 0.72;
    }
  }
`;

// Measures the element's width; the map is square.
function useWidth(ref) {
    const [width, setWidth] = React.useState(0);
    React.useLayoutEffect(() => {
        const element = ref.current;
        if (!element) {
            return undefined;
        }
        setWidth(Math.round(element.getBoundingClientRect().width));
        const observer = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)));
        observer.observe(element);
        return () => observer.disconnect();
    }, [ref]);
    return width;
}

// Animates from the currently drawn frame to `target` ({positions, extent, mid}).
// A new target mid-animation continues smoothly from wherever the map is.
function useTween(target) {
    const [frame, setFrame] = React.useState(target);
    const frameRef = React.useRef(target);

    React.useEffect(() => {
        const from = frameRef.current;
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        if (reduceMotion || from === target || from.positions.length !== target.positions.length) {
            frameRef.current = target;
            setFrame(target);
            return undefined;
        }
        let raf;
        const start = performance.now();
        const step = (now) => {
            const t = Math.min(1, (now - start) / DURATION);
            const k = easeInOutCubic(t);
            const next = t === 1 ? target : {
                positions: target.positions.map(([x, y], i) => {
                    const [x0, y0] = from.positions[i];
                    return [x0 + (x - x0) * k, y0 + (y - y0) * k];
                }),
                extent: from.extent + (target.extent - from.extent) * k,
                mid: [
                    from.mid[0] + (target.mid[0] - from.mid[0]) * k,
                    from.mid[1] + (target.mid[1] - from.mid[1]) * k,
                ],
            };
            frameRef.current = next;
            setFrame(next);
            if (t < 1) {
                raf = requestAnimationFrame(step);
            }
        };
        raf = requestAnimationFrame(step);
        return () => cancelAnimationFrame(raf);
    }, [target]);

    return frame;
}

function overlaps(a, b) {
    return (
        a.x0 < b.x1 + LABEL_GAP && b.x0 < a.x1 + LABEL_GAP &&
        a.y0 < b.y1 + LABEL_GAP && b.y0 < a.y1 + LABEL_GAP
    );
}

// Screen coordinates of a frame: the stations' bounding box is fitted into the
// square, so the centre station is not necessarily in the middle.
function screenOf(frame, size) {
    const half = size / 2;
    const scale = size > 0 ? (half - EDGE) / frame.extent : 0;
    const [mx, my] = frame.mid;
    const toScreen = ([x, y]) => [half + (x - mx) * scale, half - (y - my) * scale];
    return {scale, points: frame.positions.map(toScreen), origin: toScreen([0, 0])};
}

// The direction (screen angle) along which the ring labels are written: the
// one with the fewest stations near it, so the labels stay readable.
function ringLabelAngle(points, origin, visible, center, size, maxRing, scale) {
    let best = {angle: Math.PI / 4, score: Infinity};
    for (let k = 0; k < 16; k++) {
        const angle = (k * Math.PI) / 8;
        let crowd = 0;
        points.forEach(([x, y], i) => {
            if (!visible[i] || i === center) {
                return;
            }
            let diff = Math.abs(Math.atan2(y - origin[1], x - origin[0]) - angle);
            diff = Math.min(diff, 2 * Math.PI - diff);
            if (diff < 0.32) {
                crowd += 1;
            }
        });
        let shown = 0;
        for (let r = 10; r <= maxRing; r += 10) {
            const x = origin[0] + Math.cos(angle) * r * scale;
            const y = origin[1] + Math.sin(angle) * r * scale;
            if (x > 24 && x < size - 24 && y > 12 && y < size - 12) {
                shown += 1;
            }
        }
        // Fewest stations nearby, then most rings labelled, then closest to south-east
        const score = crowd * 10 - shown * 4 + Math.abs(angle - Math.PI / 4) / 10;
        if (score < best.score) {
            best = {angle, score};
        }
    }
    return best.angle;
}

// Chooses which station names to draw and where, most important first, skipping
// any that would overlap a name already placed.
function placeLabels({stations, points, visible, center, hover, terminals, moreNames, minutes, size, origin}) {
    const cx = size / 2;
    const small = size < SMALL_MAP;
    const order = [];
    const seen = new Set();
    const add = (i, always) => {
        if (i == null || seen.has(i) || !visible[i]) {
            return;
        }
        seen.add(i);
        order.push({i, always});
    };
    add(center, true);
    add(hover, true);
    terminals.forEach((_, i) => add(i, true));
    stations.forEach((s, i) => s.lines.length > 1 && add(i, false));
    if (moreNames) {
        stations
            .map((_, i) => i)
            .sort((a, b) => minutes[a] - minutes[b])
            .forEach((i) => add(i, false));
    }

    const placed = [];
    const boxes = [];
    const free = (box) => !boxes.some((b) => overlaps(b, box));
    for (const {i, always} of order) {
        const [x, y] = points[i];
        const badges = terminals.get(i) || [];
        const isCenter = i === center;
        const badgeWidth = badges.length * (BADGE_WIDTH + 4);
        const nameWidth = stations[i].name.length * (isCenter ? CHAR_WIDTH * 1.12 : CHAR_WIDTH);
        // On a small map a line end shows just its badge, unless it is the
        // highlighted station or every name was asked for
        const smallBadgeOnly = small && badges.length > 0 && i !== hover && !moreNames;

        if (isCenter) {
            // Above the dot (below it at the top edge), kept inside the square
            const width = nameWidth;
            const lx = Math.min(Math.max(x, width / 2 + 4), size - width / 2 - 4);
            const ly = y - 28 < 2 ? y + 24 : y - 15;
            const box = {x0: lx - width / 2, x1: lx + width / 2, y0: ly - 13, y1: ly + 5};
            boxes.push(box);
            placed.push({i, badges, isCenter, badgeOnly: false, small, anchor: "middle", x: lx, y: ly, box});
            continue;
        }

        // Candidate places: beside the dot on the outward side, then a little
        // above or below it; names that must be shown may also go on the other
        // side, or (line ends) shrink to just the line badge.
        const outward = x >= cx ? "start" : "end";
        const fits = (anchor, width) =>
            anchor === "start" ? x + 9 + width <= size - 2 : x - 9 - width >= 2;
        const candidates = [];
        const variants = smallBadgeOnly ? [true] : badges.length > 0 && always ? [false, true] : [false];
        for (const badgeOnly of variants) {
            const width = (badgeOnly ? 0 : nameWidth) + badgeWidth;
            const sides = [outward, outward === "start" ? "end" : "start"].filter((anchor, k) =>
                fits(anchor, width) && (k === 0 || always)
            );
            // A name turned back over the map reads as if it belonged elsewhere
            if (!always && sides[0] !== outward) {
                continue;
            }
            for (const anchor of sides) {
                for (const dy of [0, -14, 14]) {
                    const x0 = anchor === "start" ? x + 8 : x - 8 - width;
                    const ly = y + dy;
                    candidates.push({anchor, badgeOnly, x, y: ly, box: {x0, x1: x0 + width, y0: ly - 9, y1: ly + 7}});
                }
            }
        }
        const label = candidates.find((c) => free(c.box)) || (always ? candidates[0] : null);
        if (!label) {
            continue;
        }
        boxes.push(label.box);
        placed.push({i, badges, isCenter, small, ...label});
    }
    return placed;
}

function Badge({line, x, y}) {
    return (
        <g transform={`translate(${x}, ${y})`}>
            <rect x="0" y="-8" width={BADGE_WIDTH} height="16" rx="8" fill={LINE_COLOR[line]}/>
            <text x={BADGE_WIDTH / 2} y="4" textAnchor="middle" fontSize="10.5" fontWeight="700" fill="#fff">
                {line}
            </text>
        </g>
    );
}

function Label({label, name, halo}) {
    const {anchor, x, y, badges, isCenter, badgeOnly, small} = label;
    if (isCenter) {
        return (
            <text x={x} y={y} textAnchor="middle" fontSize={small ? 12.5 : 13.5} fontWeight="700" style={halo}>
                {name}
            </text>
        );
    }
    const badgeSpan = badges.length * (BADGE_WIDTH + 4);
    // Badges sit next to the dot, the name beyond them
    const badgeStart = anchor === "start" ? x + 8 : x - 8 - badgeSpan + 4;
    const textX = anchor === "start" ? x + 8 + badgeSpan : x - 8 - badgeSpan;
    return (
        <g>
            {badges.map((line, k) => (
                <Badge key={line} line={line} x={badgeStart + k * (BADGE_WIDTH + 4)} y={y}/>
            ))}
            {!badgeOnly && (
                <text x={textX} y={y + 4} textAnchor={anchor} fontSize={small ? 11 : 12} fontWeight="500" style={halo}>
                    {name}
                </text>
            )}
        </g>
    );
}

/**
 * The map itself. Props:
 *   data         the loaded dataset
 *   center       index of the centre station
 *   view         "time" or "geo"
 *   hiddenLines  Set of line ids not to draw
 *   moreNames    label as many stations as fit, not only ends and changes
 *   hover        index of the highlighted station (or null)
 *   onHover      (index | null) => void
 *   onSelect     (index) => void
 */
export default function MapCanvas({data, center, view, hiddenLines, moreNames, hover, onHover, onSelect}) {
    const theme = useTheme();
    const dark = theme.name === "dark";
    const surface = theme.background;
    const accent = dark ? "#61DBFB" : "#316e7e";
    const halo = {paintOrder: "stroke", stroke: surface, strokeWidth: 4, strokeLinejoin: "round"};

    const frameRef = React.useRef(null);
    const size = useWidth(frameRef);

    // Stations on a shown line, and always the centre station
    const visible = React.useMemo(
        () => data.stations.map((s, i) => i === center || s.lines.some((line) => !hiddenLines.has(line))),
        [data, hiddenLines, center]
    );

    // Fit the bounding box of the visible stations (and the centre) into the square
    const target = React.useMemo(() => {
        const positions = project(data, center, view);
        let [x0, x1, y0, y1] = [0, 0, 0, 0];
        positions.forEach(([x, y], i) => {
            if (visible[i]) {
                x0 = Math.min(x0, x);
                x1 = Math.max(x1, x);
                y0 = Math.min(y0, y);
                y1 = Math.max(y1, y);
            }
        });
        const extent = Math.max(Math.max(x1 - x0, y1 - y0) / 2, 8);
        return {positions, extent, mid: [(x0 + x1) / 2, (y0 + y1) / 2]};
    }, [data, center, view, visible]);

    const frame = useTween(target);

    // Line ends: station index -> line ids that end there
    const terminals = React.useMemo(() => {
        const ends = new Map();
        LINES.forEach(({id}) => {
            if (hiddenLines.has(id)) {
                return;
            }
            const stops = data.lines[id];
            [stops[0], stops[stops.length - 1]].forEach((i) => ends.set(i, [...(ends.get(i) || []), id]));
        });
        return ends;
    }, [data, hiddenLines]);

    const {scale, points, origin} = screenOf(frame, size);
    const [cx, cy] = origin; // the centre station on screen
    const minutes = data.minutes[center];

    const labels = size > 0
        ? placeLabels({stations: data.stations, points, visible, center, hover, terminals, moreNames, minutes, size, origin})
        : [];

    // Rings every 10 map minutes (3 km in the geography view), out to the
    // farthest corner of the square
    const reach = scale > 0
        ? Math.max(...[[0, 0], [size, 0], [0, size], [size, size]].map(([x, y]) => Math.hypot(x - cx, y - cy))) / scale
        : 0;
    const rings = [];
    for (let r = 10; r <= reach; r += 10) {
        rings.push(r);
    }
    const ringLabel = (r) => (view === "geo" ? `${Math.round(r / MINUTES_PER_KM)} km` : `${r} min`);

    // Where to write the ring labels, decided on the target layout so it does
    // not jump around during an animation
    const labelAngle = React.useMemo(() => {
        if (size === 0) {
            return Math.PI / 4;
        }
        const end = screenOf(target, size);
        return ringLabelAngle(end.points, end.origin, visible, center, size, 80, end.scale);
    }, [target, size, visible, center]);

    const hovered = hover != null && visible[hover] ? hover : null;
    let tooltip = null;
    if (hovered != null && hovered !== center && size > 0) {
        const [px, py] = points[hovered];
        const station = data.stations[hovered];
        const left = px > size * 0.62;
        const top = py > size * 0.7;
        tooltip = (
            <div
                className="tooltip-card"
                style={{
                    left: px,
                    top: py,
                    transform: `translate(${left ? "calc(-100% - 14px)" : "14px"}, ${top ? "calc(-100% - 10px)" : "10px"})`,
                }}
                role="status"
            >
                <div className="value">{formatMinutes(minutes[hovered])}</div>
                <div>
                    to <strong>{station.name}</strong> ({station.lines.join(", ")})
                </div>
                <div className="muted">
                    from {data.stations[center].name} · {distanceKm(data.stations[center], station).toFixed(1)} km
                    away
                </div>
            </div>
        );
    }

    return (
        <StyledFrame ref={frameRef}>
            {size > 0 && (
                <svg
                    viewBox={`0 0 ${size} ${size}`}
                    role="img"
                    aria-label={
                        view === "geo"
                            ? `Vienna U-Bahn stations at their real positions, centred on ${data.stations[center].name}.`
                            : `Vienna U-Bahn stations placed by travel time from ${data.stations[center].name}: ` +
                            "each station keeps its direction, and its distance from the centre is the travel time."
                    }
                    onPointerLeave={() => onHover(null)}
                >
                    <g fontFamily="inherit" fill="currentColor">
                        {/* Rings */}
                        <g fill="none" stroke="currentColor">
                            {rings.map((r) => (
                                <circle key={r} cx={cx} cy={cy} r={r * scale} strokeOpacity={r % 30 === 0 ? 0.22 : 0.13}
                                        strokeDasharray={r % 30 === 0 ? undefined : "3 5"}/>
                            ))}
                        </g>

                        {/* North arrow */}
                        <g transform="translate(16, 18)" fillOpacity="0.7" aria-hidden="true">
                            <path d="M6,0 L12,16 L6,12 L0,16 Z"/>
                            <text x="6" y="30" fontSize="11" fontWeight="700" textAnchor="middle">N</text>
                        </g>

                        {/* Ray to the highlighted station */}
                        {hovered != null && hovered !== center && (
                            <line x1={cx} y1={cy} x2={points[hovered][0]} y2={points[hovered][1]}
                                  stroke="currentColor" strokeOpacity="0.55" strokeWidth="1.5" strokeDasharray="4 4"/>
                        )}

                        {/* Lines */}
                        <g fill="none" strokeLinejoin="round" strokeLinecap="round">
                            {LINES.filter(({id}) => !hiddenLines.has(id)).map(({id, color}) => (
                                <path
                                    key={id}
                                    d={data.lines[id]
                                        .map((i, k) => `${k ? "L" : "M"}${points[i][0].toFixed(1)},${points[i][1].toFixed(1)}`)
                                        .join("")}
                                    stroke={color}
                                    strokeWidth="4"
                                    strokeOpacity="0.92"
                                />
                            ))}
                        </g>

                        {/* Stations */}
                        <g>
                            {data.stations.map((station, i) => {
                                if (!visible[i] || i === center) {
                                    return null;
                                }
                                const [x, y] = points[i];
                                const change = station.lines.length > 1;
                                const isHover = i === hovered;
                                const line = station.lines.find((l) => !hiddenLines.has(l));
                                return (
                                    <circle
                                        key={station.id}
                                        cx={x}
                                        cy={y}
                                        r={(change ? 6 : 4.2) + (isHover ? 2 : 0)}
                                        fill={surface}
                                        stroke={change || isHover ? "currentColor" : LINE_COLOR[line]}
                                        strokeWidth={change || isHover ? 2.2 : 2.5}
                                    />
                                );
                            })}
                        </g>

                        {/* Ring labels */}
                        {rings.map((r) => {
                            const x = cx + Math.cos(labelAngle) * r * scale;
                            const y = cy + Math.sin(labelAngle) * r * scale;
                            if (x < 24 || x > size - 24 || y < 12 || y > size - 12) {
                                return null;
                            }
                            return (
                                <text key={r} x={x} y={y} fontSize="11" textAnchor="middle" dy="4"
                                      fillOpacity="0.62" style={halo}>
                                    {ringLabel(r)}
                                </text>
                            );
                        })}

                        {/* Centre station */}
                        <circle className="center-pulse" cx={cx} cy={cy} r="9" fill={accent}/>
                        <circle cx={cx} cy={cy} r="9" fill={accent} stroke={surface} strokeWidth="2.5"/>

                        {/* Names */}
                        <g>
                            {labels.map((label) => (
                                <Label key={label.i} label={label} name={data.stations[label.i].name} halo={halo}/>
                            ))}
                        </g>

                        {/* Hit targets, larger than the dots */}
                        <g fill="transparent">
                            {data.stations.map((station, i) =>
                                visible[i] ? (
                                    <circle
                                        key={station.id}
                                        className="hit"
                                        cx={points[i][0]}
                                        cy={points[i][1]}
                                        r="12"
                                        onPointerEnter={() => onHover(i)}
                                        onClick={() => onSelect(i)}
                                    />
                                ) : null
                            )}
                        </g>
                    </g>
                </svg>
            )}
            {tooltip}
        </StyledFrame>
    );
}
