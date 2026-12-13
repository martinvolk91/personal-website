// Figures for the Laser Plank Scanner write-up (/projects/laser-plank-scanner).
// Data comes from laserScannerData.js, generated from the scanner's saved point
// clouds; the point-cloud PNGs are rendered from the same deska_4 cloud.
import {useTheme} from "styled-components";
import {crossSections, profile} from "./laserScannerData";
import PointCloudLight from "../images/laser-scanner/pointcloud-light.png";
import PointCloudDark from "../images/laser-scanner/pointcloud-dark.png";

// Theme-dependent colours. Text always uses currentColor (the theme's ink).
const PALETTE = {
    light: {
        surface: "#F5F2E8",
        accent: "#316e7e", // --primary-dark: readable line on the light page
        // Ordinal teal ramp, start -> end of plank (validated: monotone L, step gap >= 0.06,
        // light end 2.2:1 on #F5F2E8)
        ramp: ["#3bb4ce", "#1ca0ba", "#018ca4", "#06788c", "#016576", "#035260", "#003f4b", "#012e37"],
        heightStops: ["#45bcd6", "#087589", "#02343e"], // point-cloud colours, low -> high
    },
    dark: {
        surface: "#27272A",
        accent: "#61DBFB", // --primary
        // Same hue stepped for the dark page (dark end 2.6:1 on #27272A)
        ramp: ["#057184", "#01859b", "#0999b2", "#31adc7", "#4bc1db", "#62d5f0", "#8ae8fe", "#ccf4ff"],
        heightStops: ["#056374", "#33aec8", "#c0f2ff"],
    },
};

function usePalette() {
    const theme = useTheme();
    return PALETTE[theme && theme.name === "dark" ? "dark" : "light"];
}

const linear = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / (d1 - d0)) * (r1 - r0);
const pathOf = (points, sx, sy) =>
    points.map(([x, y], i) => `${i ? "L" : "M"}${sx(x).toFixed(1)},${sy(y).toFixed(1)}`).join("");
const fmt = (v) => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(0)}`;

// Halo so labels stay legible where they cross data
const halo = (surface) => ({paintOrder: "stroke", stroke: surface, strokeWidth: 4, strokeLinejoin: "round"});

/* 1. The point cloud of one plank, rendered as a still image */
export function PointCloudFigure() {
    const theme = useTheme();
    const dark = theme && theme.name === "dark";
    const {heightStops} = usePalette();
    return (
        <>
            <img
                src={dark ? PointCloudDark : PointCloudLight}
                width={1400}
                height={333}
                loading="lazy"
                alt={
                    "3D point cloud of one plank, 76,467 points, seen from above and in front. " +
                    "The plank runs from left to right. Its flat top forms a dense dark band; " +
                    "the sloped front edge appears as separate thin lines, one per video frame, " +
                    "in lighter colours because they are lower."
                }
            />
            <svg viewBox="0 0 320 28" role="img" aria-label="Colour shows height: lighter is lower, darker is higher"
                 style={{width: "320px", maxWidth: "100%", height: "auto", marginTop: "0.5rem"}}>
                <defs>
                    <linearGradient id="pc-height" x1="0" x2="1" y1="0" y2="0">
                        <stop offset="0" stopColor={heightStops[0]}/>
                        <stop offset="0.5" stopColor={heightStops[1]}/>
                        <stop offset="1" stopColor={heightStops[2]}/>
                    </linearGradient>
                </defs>
                <g fontFamily="inherit" fontSize="12" fill="currentColor" fillOpacity="0.75">
                    <text x="96" y="16" textAnchor="end">lower</text>
                    <rect x="104" y="8" width="112" height="10" rx="5" fill="url(#pc-height)" fillOpacity="1"/>
                    <text x="224" y="16">higher</text>
                </g>
            </svg>
        </>
    );
}

/* 2. What the cut detection sees: the plank's cross-section with the two cuts */
export function ProfileChart() {
    const {surface, accent} = usePalette();
    const W = 640, H = 300;
    const m = {left: 40, right: 16, top: 44, bottom: 34};
    const [x0, x1] = [profile.xDomain[0] - 2, profile.xDomain[1] + 2];
    const [z0, z1] = profile.zDomain;
    const sx = linear(x0, x1, m.left, W - m.right);
    const sy = linear(z0, z1, H - m.bottom, m.top);
    const top = m.top, bottom = H - m.bottom;
    const textStyle = halo(surface);

    return (
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby="pc-prof-title pc-prof-desc"
             style={{width: "100%", maxWidth: `${W}px`, height: "auto"}}>
            <title id="pc-prof-title">Cross-section of the plank with the detected cuts</title>
            <desc id="pc-prof-desc">
                Height plotted against position across the plank, with all positions along the plank
                stacked together. The top profile rises steeply on the left, stays nearly flat, then
                drops on the right. The two detected cuts sit where the slopes meet the flat top; the
                flat top between them is shaded.
            </desc>
            <g fontFamily="inherit" fontSize="12" fill="currentColor">
                {/* Legend */}
                <g transform={`translate(${m.left}, 14)`} fillOpacity="0.75">
                    <circle cx="5" cy="0" r="3" fillOpacity="0.45"/>
                    <text x="14" y="4">scan points</text>
                    <line x1="104" x2="124" y1="0" y2="0" stroke={accent} strokeWidth="2" strokeLinecap="round"/>
                    <text x="130" y="4">top profile (90th percentile height at each position)</text>
                </g>

                {/* Flat top between the cuts */}
                <rect x={sx(profile.cut)} y={top} width={sx(profile.cutEnd) - sx(profile.cut)}
                      height={bottom - top} fill={accent} fillOpacity="0.1"/>

                {/* Axes */}
                <g stroke="currentColor" strokeOpacity="0.3" strokeWidth="1">
                    <line x1={m.left} x2={W - m.right} y1={bottom} y2={bottom}/>
                    <line x1={m.left} x2={m.left} y1={top} y2={bottom}/>
                </g>
                <text x={W - m.right} y={H - 10} textAnchor="end" fillOpacity="0.75">across the plank →</text>
                <text x={14} y={bottom} transform={`rotate(-90, 14, ${bottom})`} fillOpacity="0.75">height →</text>

                {/* Raw scan points, all positions along the plank collapsed */}
                <g fillOpacity="0.22">
                    {profile.points.map(([x, z], i) => (
                        <circle key={i} cx={sx(x).toFixed(1)} cy={sy(z).toFixed(1)} r="1.4"/>
                    ))}
                </g>

                {/* Top profile */}
                <path d={pathOf(profile.line, sx, sy)} fill="none" stroke={accent} strokeWidth="2"
                      strokeLinejoin="round" strokeLinecap="round">
                    <title>Top profile: 90th percentile of height at each position</title>
                </path>

                {/* Cuts (reference lines) */}
                {[profile.cut, profile.cutEnd].map((x) => (
                    <g key={x}>
                        <line x1={sx(x)} x2={sx(x)} y1={top - 4} y2={bottom} stroke="currentColor"
                              strokeOpacity="0.6" strokeWidth="1.5" strokeDasharray="6 4">
                            <title>Detected cut</title>
                        </line>
                        <text x={sx(x)} y={top - 9} textAnchor="middle" fillOpacity="0.85">cut</text>
                    </g>
                ))}

                {/* Region labels */}
                <text x={sx((profile.cut + profile.cutEnd) / 2)} y={sy(17.6)} textAnchor="middle"
                      fontWeight="600" style={textStyle}>flat top</text>
                <text x={sx(141.5) + 8} y={sy(2.2)} style={textStyle}>incline</text>
                <text x={sx(247.5)} y={sy(17.2)} textAnchor="middle" style={textStyle}>incline</text>
            </g>
        </svg>
    );
}

/* 3. Why it failed: cross-sections at eight places along one plank */
export function CrossSectionsChart() {
    const {surface, ramp} = usePalette();
    const W = 640, H = 380;
    const m = {left: 44, right: 16, top: 56, bottom: 46};
    const [x0, x1] = [-40, 200];
    const [z0, z1] = [0, 35];
    const sx = linear(x0, x1, m.left, W - m.right);
    const sy = linear(z0, z1, H - m.bottom, m.top);
    const top = m.top, bottom = H - m.bottom;
    const xTicks = [-40, 0, 40, 80, 120, 160, 200];
    const zTicks = [0, 10, 20, 30];
    const bands = crossSections.bands;
    const n = bands.length;
    const highs = bands.filter((b) => b.high).map((b) => b.high[0]);
    const [hMin, hMax] = [Math.min(...highs), Math.max(...highs)];
    const textStyle = halo(surface);
    const sectionName = (i) => `Section ${i + 1} of ${n}`;

    return (
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby="pc-cross-title pc-cross-desc"
             style={{width: "100%", maxWidth: `${W}px`, height: "auto"}}>
            <title id="pc-cross-title">Cross-sections at eight places along one plank</title>
            <desc id="pc-cross-desc">
                Eight cross-section lines of the same plank, coloured from the start of the plank to its
                end. They sit at different heights because the plank is bent. A dot on each line marks
                where the edge was detected using only that section. The left edges all fall within
                about 9 mm of each other, but the right edges are spread from {fmt(hMin)} to {fmt(hMax)} mm.
            </desc>
            <g fontFamily="inherit" fontSize="12" fill="currentColor">
                {/* Legend: stepped ramp + edge dot */}
                <g transform={`translate(${m.left}, 16)`}>
                    <text x="0" y="4" fillOpacity="0.75">start of plank</text>
                    {ramp.map((c, i) => (
                        <rect key={c} x={86 + i * 16} y="-5" width="14" height="10" rx="2" fill={c}/>
                    ))}
                    <text x={86 + n * 16 + 4} y="4" fillOpacity="0.75">end of plank</text>
                    <circle cx="330" cy="0" r="4" fill="currentColor" fillOpacity="0.85"
                            stroke={surface} strokeWidth="2"/>
                    <text x="340" y="4" fillOpacity="0.75">edge detected in that section</text>
                </g>

                {/* Grid + axes */}
                <g stroke="currentColor" strokeWidth="1">
                    {zTicks.map((z) => (
                        <line key={z} x1={m.left} x2={W - m.right} y1={sy(z)} y2={sy(z)}
                              strokeOpacity={z === 0 ? 0.3 : 0.1}/>
                    ))}
                </g>
                <g fillOpacity="0.75" style={{fontVariantNumeric: "tabular-nums"}}>
                    {zTicks.map((z) => (
                        <text key={z} x={m.left - 6} y={sy(z) + 4} textAnchor="end">{z}</text>
                    ))}
                    {xTicks.map((x) => (
                        <text key={x} x={sx(x)} y={bottom + 16} textAnchor="middle">{fmt(x)}</text>
                    ))}
                </g>
                <text x={(m.left + W - m.right) / 2} y={H - 6} textAnchor="middle" fillOpacity="0.75">
                    across the plank (mm from the detected left cut)
                </text>
                <text x={12} y={(top + bottom) / 2} textAnchor="middle" fillOpacity="0.75"
                      transform={`rotate(-90, 12, ${(top + bottom) / 2})`}>relative height (mm)</text>

                {/* Whole-plank cuts */}
                {crossSections.cuts.map((x) => (
                    <g key={x}>
                        <line x1={sx(x)} x2={sx(x)} y1={top - 6} y2={bottom} stroke="currentColor"
                              strokeOpacity="0.6" strokeWidth="1.5" strokeDasharray="6 4">
                            <title>{`Cut detected for the whole plank: ${x.toFixed(1)} mm`}</title>
                        </line>
                        <text x={sx(x)} y={top - 11} textAnchor="middle" fillOpacity="0.85">cut</text>
                    </g>
                ))}

                {/* One line per section, start of plank first */}
                {bands.map((b, i) => b.line && (
                    <path key={i} d={pathOf(b.line, sx, sy)} fill="none" stroke={ramp[i]}
                          strokeWidth="2" strokeLinejoin="round" strokeLinecap="round">
                        <title>{`${sectionName(i)} (along the plank ${fmt(b.y[0])} to ${fmt(b.y[1])} mm)`}</title>
                    </path>
                ))}

                {/* Edges detected per section */}
                {bands.map((b, i) => ["low", "high"].map((side) => b[side] && (
                    <circle key={`${i}-${side}`} cx={sx(b[side][0])} cy={sy(b[side][1])} r="4"
                            fill={ramp[i]} stroke={surface} strokeWidth="2">
                        <title>{`${sectionName(i)}: ${side === "low" ? "left" : "right"} edge at ${b[side][0].toFixed(1)} mm`}</title>
                    </circle>
                )))}

                {/* Spread of the right-hand edges */}
                <g stroke="currentColor" strokeOpacity="0.7" strokeWidth="1.5">
                    <line x1={sx(hMin)} x2={sx(hMax)} y1={sy(6)} y2={sy(6)}/>
                    <line x1={sx(hMin)} x2={sx(hMin)} y1={sy(6) - 5} y2={sy(6) + 5}/>
                    <line x1={sx(hMax)} x2={sx(hMax)} y1={sy(6) - 5} y2={sy(6) + 5}/>
                </g>
                <text x={sx((hMin + hMax) / 2)} y={sy(6) + 18} textAnchor="middle" style={textStyle}>
                    right edge found anywhere from {fmt(hMin)} to {fmt(hMax)} mm
                </text>
            </g>
        </svg>
    );
}
