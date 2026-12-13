// Write-up for the Laser Plank Scanner project page (/projects/laser-plank-scanner).
// Source: the computer-vision-learning repository (plank_scanner package, git
// history Dec 2025 – Aug 2026) and the recordings in ~/Videos/robilnik.
// The GIF, detection figure and point cloud come from the seg4 recording of
// 26 July 2026 (version5-2026_07_26/…-seg4.mp4, production_prototype_v2 setup);
// the results table and cross-sections from the August "black box" recordings
// (2026-08-09/closed_door/90fps) and the hand measurements in measures.txt.
import Seg4Gif from "../images/laser-scanner/seg4.gif";
import DetectionImage from "../images/laser-scanner/detection.jpg";
import {CrossSectionsChart, PointCloudFigure, ProfileChart} from "./laserScannerCharts";

const LASER = "#22c55e";
const WOOD = "#d9b47e";

// Side view of the rig: camera above and to the side, a vertical laser sheet,
// the plank (seen end-on) travelling towards the camera.
function SetupDiagram() {
    const hitX = 455;
    const plankTop = 186;
    return (
        <svg
            viewBox="0 0 640 300"
            role="img"
            aria-labelledby="setup-title setup-desc"
            style={{width: "100%", maxWidth: "640px", height: "auto"}}
        >
            <title id="setup-title">The scanner setup, seen from the side</title>
            <desc id="setup-desc">
                A camera hangs about 1.45 metres above the conveyor and 1.6 to 1.8 metres to the side of a
                line laser. The laser shines a vertical sheet of green light down onto the conveyor. A plank,
                seen end-on, travels through the light sheet towards the camera, which watches the green line
                on the plank from an angle.
            </desc>
            <defs>
                <marker id="setup-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7"
                        markerHeight="7" orient="auto-start-reverse">
                    <path d="M0,0 L10,5 L0,10 z" fill="currentColor"/>
                </marker>
            </defs>
            <g fontFamily="inherit" fontSize="13" fill="currentColor">
                {/* Floor and conveyor */}
                <line x1="20" y1="285" x2="620" y2="285" stroke="currentColor" strokeOpacity="0.35"/>
                <rect x="250" y="208" width="350" height="9" rx="2" fill="currentColor" fillOpacity="0.55"/>
                {[270, 420, 580].map((x) => (
                    <rect key={x} x={x} y="217" width="7" height="68" fill="currentColor" fillOpacity="0.35"/>
                ))}
                <text x="520" y="240" fillOpacity="0.8">conveyor</text>

                {/* Plank, seen end-on: narrower top, sloped sides */}
                <path d={`M397,206 L505,206 L492,${plankTop} L410,${plankTop} Z`}
                      fill={WOOD} stroke="currentColor" strokeOpacity="0.6"/>
                <text x="512" y="200" fillOpacity="0.85">plank (end-on)</text>

                {/* Direction of travel (towards the camera) */}
                <line x1="592" y1="176" x2="516" y2="176" stroke="currentColor" strokeWidth="1.5"
                      markerEnd="url(#setup-arrow)"/>
                <text x="554" y="167" textAnchor="middle" fontSize="12" fillOpacity="0.8">travel</text>

                {/* Line laser and its light sheet (edge-on) */}
                <rect x={hitX - 11} y="28" width="22" height="16" rx="3" fill={LASER}/>
                <line x1={hitX} y1="44" x2={hitX} y2={plankTop} stroke={LASER} strokeWidth="3"/>
                <line x1={hitX} y1={plankTop} x2={hitX} y2="208" stroke={LASER} strokeWidth="3"
                      strokeOpacity="0.35"/>
                <text x={hitX + 18} y="40">line laser</text>
                <text x={hitX + 10} y="110" fontSize="12" fillOpacity="0.8">laser sheet</text>

                {/* Camera and its line of sight to the laser on the plank */}
                <g transform="translate(78, 44)">
                    <rect x="0" y="0" width="40" height="24" rx="4" fill="var(--primary)"/>
                    <rect x="38" y="6" width="10" height="12" rx="2" fill="var(--primary)"/>
                </g>
                <line x1="126" y1="62" x2={hitX} y2={plankTop} stroke="var(--primary)" strokeWidth="1.5"
                      strokeDasharray="6 5"/>
                <text x="98" y="90" textAnchor="middle">camera</text>
                <text x="285" y="112" fontSize="12" fillOpacity="0.8"
                      transform="rotate(20, 285, 112)">line of sight</text>

                {/* Dimensions */}
                <line x1="48" y1="56" x2="48" y2="208" stroke="currentColor" strokeOpacity="0.6"
                      markerStart="url(#setup-arrow)" markerEnd="url(#setup-arrow)"/>
                <text x="38" y="132" textAnchor="middle" fontSize="12" fillOpacity="0.85"
                      transform="rotate(-90, 38, 132)">≈1.45 m</text>
                <line x1="98" y1="16" x2={hitX} y2="16" stroke="currentColor" strokeOpacity="0.6"
                      markerStart="url(#setup-arrow)" markerEnd="url(#setup-arrow)"/>
                <text x="276" y="11" textAnchor="middle" fontSize="12" fillOpacity="0.85">1.6–1.8 m</text>
            </g>
        </svg>
    );
}

// Why a higher surface moves the laser line up in the image.
function TriangulationDiagram() {
    const planeX = 250;
    const baseY = 186;
    const topY = 140;
    const cam = [52, 46];
    return (
        <svg
            viewBox="0 0 640 230"
            role="img"
            aria-labelledby="tri-title tri-desc"
            style={{width: "100%", maxWidth: "640px", height: "auto"}}
        >
            <title id="tri-title">How height becomes a shift in the image</title>
            <desc id="tri-desc">
                Left: the camera looks down at the vertical laser sheet. Where the sheet meets the empty
                conveyor and where it meets the top of a plank are at different heights, so the camera sees
                them along different lines of sight. Right: in the camera image, the laser line on the plank
                appears higher than the reference line on the empty conveyor. The size of that shift gives
                the height.
            </desc>
            <defs>
                <marker id="tri-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7"
                        orient="auto-start-reverse">
                    <path d="M0,0 L10,5 L0,10 z" fill="currentColor"/>
                </marker>
            </defs>
            <g fontFamily="inherit" fontSize="13" fill="currentColor">
                {/* Left: side view */}
                <line x1="120" y1={baseY} x2="330" y2={baseY} stroke="currentColor" strokeOpacity="0.55"
                      strokeWidth="2"/>
                <text x="330" y={baseY + 20} textAnchor="end" fontSize="12" fillOpacity="0.8">empty conveyor</text>
                <rect x={planeX - 34} y={topY} width="68" height={baseY - topY - 4} fill={WOOD}
                      fillOpacity="0.4" stroke={WOOD} strokeDasharray="4 3"/>
                <text x={planeX + 40} y={topY + 4} fontSize="12" fillOpacity="0.8">with a plank</text>
                <line x1={planeX} y1="18" x2={planeX} y2={baseY} stroke={LASER} strokeWidth="2.5"
                      strokeOpacity="0.45"/>
                <g transform={`translate(${cam[0] - 22}, ${cam[1] - 12})`}>
                    <rect x="0" y="0" width="36" height="22" rx="4" fill="var(--primary)"/>
                    <rect x="34" y="6" width="9" height="10" rx="2" fill="var(--primary)"/>
                </g>
                <text x={cam[0] - 4} y={cam[1] + 30} textAnchor="middle">camera</text>
                <line x1={cam[0] + 22} y1={cam[1] + 4} x2={planeX} y2={baseY} stroke="currentColor"
                      strokeOpacity="0.55" strokeDasharray="5 4"/>
                <line x1={cam[0] + 22} y1={cam[1] + 4} x2={planeX} y2={topY} stroke="var(--primary)"
                      strokeWidth="1.5" strokeDasharray="5 4"/>
                <circle cx={planeX} cy={baseY} r="4.5" fill={LASER}/>
                <circle cx={planeX} cy={topY} r="4.5" fill={LASER}/>

                {/* Arrow between the panels */}
                <line x1="352" y1="112" x2="392" y2="112" stroke="currentColor" strokeWidth="1.5"
                      markerEnd="url(#tri-arrow)"/>

                {/* Right: the camera image */}
                <rect x="406" y="28" width="214" height="168" rx="6" fill="currentColor" fillOpacity="0.06"
                      stroke="currentColor" strokeOpacity="0.35"/>
                <text x="513" y="18" textAnchor="middle" fontSize="12" fillOpacity="0.8">camera image</text>
                <line x1="420" y1="146" x2="606" y2="146" stroke="currentColor" strokeOpacity="0.6"
                      strokeDasharray="6 5"/>
                <text x="513" y="164" textAnchor="middle" fontSize="12" fillOpacity="0.85">
                    reference: line on empty conveyor
                </text>
                <line x1="420" y1="88" x2="606" y2="88" stroke={LASER} strokeWidth="3.5"/>
                <text x="513" y="76" textAnchor="middle" fontSize="12" fillOpacity="0.85">line on the plank</text>
                <line x1="436" y1="92" x2="436" y2="142" stroke="currentColor" strokeWidth="1.5"
                      markerStart="url(#tri-arrow)" markerEnd="url(#tri-arrow)"/>
                <text x="446" y="121" fontSize="12">shift → height</text>
            </g>
        </svg>
    );
}

export default function LaserScannerWriteup() {
    return (
        <>
            <section>
                <h2>What it was for</h2>
                <p>
                    Planks fresh from the saw don't have clean, square sides. The top is narrower than the
                    bottom, the sides slope, and pieces of the edge can be missing altogether. Before such a
                    plank becomes a usable board, someone has to decide where to cut it so that only good,
                    flat wood is left.
                </p>
                <p>
                    The goal of this project was to make that decision automatically. Every plank already
                    passes along a conveyor, so the idea was to measure it in 3D on the way, with nothing
                    more than one camera and a line laser, and work out where its flat top ends on both
                    sides: the best place for the cutting line.
                </p>
                <p>
                    It started in December 2025 as a bench prototype, scanning a small box with a green
                    laser to learn how laser triangulation works. In July 2026 it moved to a real
                    conveyor, and in August an enclosure, the "black box", was built around it to control
                    the lighting.
                </p>
            </section>

            <section>
                <h2>The setup</h2>
                <p>
                    A line laser above the conveyor shines a thin, vertical sheet of green light straight
                    down, which draws a line across the full length of each plank. A camera hangs above and
                    off to the side and films that line from an angle as the plank travels through it.
                </p>
                <figure>
                    <SetupDiagram/>
                    <figcaption>
                        The rig seen from the side. The plank's length runs into the page, so the laser draws
                        its line along the whole plank. The camera distances changed slightly between
                        versions of the rig.
                    </figcaption>
                </figure>
                <p>
                    Each video frame shows the laser line at one position on the plank. Because the plank
                    keeps moving, the next frame shows the line a few millimetres further along. Put all the
                    frames together and you have scanned the whole plank, one thin slice at a time.
                </p>
            </section>

            <section>
                <h2>What the camera sees</h2>
                <p>
                    Here is one of the test planks passing under the laser, recorded at 1920×1080 and 60
                    frames per second. Watch the green line: on the bare metal of the conveyor it sits low in
                    the picture, and as soon as the plank arrives it jumps up, because the top of the plank
                    is higher. The shape of that line in every frame is all the scanner works with.
                </p>
                <figure>
                    <img src={Seg4Gif} alt="A wooden plank moves down the frame towards the camera,
                        through a thin green laser line that runs along its length." loading="lazy"/>
                    <figcaption>
                        A test plank from 26 July 2026 crossing the laser (about four seconds). The point
                        cloud further down was built from this video.
                    </figcaption>
                </figure>
            </section>

            <section>
                <h2>From video to a point cloud</h2>
                <h3>1. Find the laser line in every frame</h3>
                <p>
                    The laser is the brightest green thing in the picture, but not the only green thing: the
                    machine has green paint, and the metal reflects. Each frame goes through a few steps:
                </p>
                <ol>
                    <li>
                        Keep pixels that are both the right shade of green (a colour range in HSV, which
                        separates colour from brightness) and bright enough.
                    </li>
                    <li>Ignore everything outside a band of rows where the line can actually appear.</li>
                    <li>Clean the result up: remove specks, close small gaps.</li>
                    <li>
                        In every pixel column, find the centre of the stripe to a fraction of a pixel, by
                        taking the brightest pixel and the brightness-weighted average of the rows around it.
                    </li>
                </ol>
                <p>
                    That last step matters more than it sounds. The stripe is several pixels thick, and
                    taking its outline instead of its centre turns one surface into two parallel ones a few
                    millimetres apart. A light median filter along the line removes the remaining jitter.
                </p>
                <figure>
                    <img src={DetectionImage} alt="Three strips of the same video frame: the original camera
                        view with the green laser line, a black-and-white mask of the detected laser pixels, and the
                        darkened view with the detected centre line drawn in magenta." loading="lazy"/>
                    <figcaption>
                        One frame, three stages. Top: the camera image around the laser. Middle: the pixels
                        kept as "laser". Bottom: the detected centre line, one point per pixel column.
                    </figcaption>
                </figure>

                <h3>2. Turn pixels into millimetres</h3>
                <p>
                    Because the camera looks at the laser from an angle, a higher surface pushes the line up
                    in the image. That is the whole idea behind <strong>laser triangulation</strong>: measure
                    how far the line has moved from where it falls on the empty conveyor, and the geometry
                    of the camera and laser turns that shift into a height.
                </p>
                <figure>
                    <TriangulationDiagram/>
                    <figcaption>
                        The same laser sheet hits the conveyor and the plank at different heights. The camera
                        sees the higher point higher up in its image; the shift is proportional to the
                        height.
                    </figcaption>
                </figure>
                <p>
                    Every detected point then gets three coordinates: its <strong>height</strong> from the
                    shift, its <strong>position along the plank</strong> from the pixel column, and
                    its <strong>position across the plank</strong> from the frame number multiplied by how
                    far the conveyor moves per frame. That last number depends on the conveyor speed and the
                    frame rate, so it was calibrated with a plank of known width.
                </p>

                <h3>3. Stack the frames</h3>
                <p>
                    Doing this for every frame gives a <strong>point cloud</strong>: tens of thousands of
                    3D points on the surface of the plank. A final clean-up step drops stray points, keeping
                    only those with at least 50 neighbours within 10 mm.
                </p>
                <figure>
                    <PointCloudFigure/>
                    <figcaption>
                        The point cloud of the plank in the video above: 76,467 points, coloured by height.
                        The solid band is the flat top; the thin lines along its front edge are the sloped
                        side, one line per video frame.
                    </figcaption>
                </figure>
            </section>

            <section>
                <h2>Finding the cutting line</h2>
                <p>
                    Seen from the end, a plank looks like a flat top with a slope on each side. The cut
                    should go where the slope ends and the flat top begins, on both sides.
                </p>
                <p>The main method looks at the plank's height profile across its width:</p>
                <ol>
                    <li>
                        For each slice across the plank, take the height of the top surface (the 90th
                        percentile of the points, so a few low points don't matter).
                    </li>
                    <li>Smooth the profile and compute how steep it is at every point.</li>
                    <li>
                        Near each side, find the spot where it changes from steep (over 15°) to flat (under
                        10°). That is the edge of the flat top.
                    </li>
                    <li>Move each cut 1 mm inwards as a safety margin.</li>
                </ol>
                <figure>
                    <ProfileChart/>
                    <figcaption>
                        The plank from the video, seen end-on with all its slices on top of each other. The
                        line is the height profile; the shaded band between the two cuts is the flat top the
                        method found. Many points sit below the line because the plank is bent along its
                        length. This early recording wasn't fully calibrated yet, so the axes are relative.
                    </figcaption>
                </figure>
                <p>Three other approaches were tried on the same point clouds:</p>
                <ul>
                    <li>
                        <strong>Two planes.</strong> Fit one plane to the flat top and one to the slope with
                        RANSAC, a method that ignores outliers, and take the line where they meet as the edge.
                    </li>
                    <li>
                        <strong>Height drop.</strong> Walk inwards from one side and mark the edge where the
                        height falls a few millimetres below the level of the top.
                    </li>
                    <li>
                        <strong>Convex hull.</strong> Wrap the cloud in the tightest convex shape and keep its
                        upward-facing faces, as an outline of the top surface.
                    </li>
                </ul>
            </section>

            <section>
                <h2>Results</h2>
                <p>
                    The scanning part worked. The camera and laser reliably produced clean, dense point
                    clouds of every plank, between about 60,000 and 180,000 points each, and the same video
                    always gives the same cloud.
                </p>
                <p>
                    The cutting line did not. For five planks recorded in the black box, here is the width
                    of the flat top the method found, next to the width measured by hand:
                </p>
                <table>
                    <thead>
                    <tr>
                        <th scope="col">Plank</th>
                        <th scope="col">Measured by hand</th>
                        <th scope="col">Found by the scanner</th>
                    </tr>
                    </thead>
                    <tbody>
                    <tr><td>1</td><td>272 mm, 265 mm further along</td><td>267 mm</td></tr>
                    <tr><td>2</td><td>130 mm, 111 mm further along</td><td>114 mm</td></tr>
                    <tr><td>3</td><td>182 mm, 165 mm further along</td><td>172 mm</td></tr>
                    <tr><td>4</td><td>224 mm</td><td>240 mm</td></tr>
                    <tr><td>5</td><td>228 mm, 223 mm further along</td><td>218 mm</td></tr>
                    </tbody>
                </table>
                <p>
                    Plank 1 was used to calibrate the scale, so its close match is no surprise. For the
                    others the scanner was 16 mm too wide (plank 4), 5 mm narrower than anything measured
                    (plank 5), or somewhere between the widths measured at different points (planks 2 and
                    3). The hand measurements show the deeper problem: a single plank can be almost 20 mm
                    narrower at one end than at the other, so "the width" of a plank isn't even one number,
                    and one straight cutting line has to settle on something.
                </p>
                <p>
                    Splitting a plank into eight sections along its length and running the detector on each
                    section separately shows why:
                </p>
                <figure>
                    <CrossSectionsChart/>
                    <figcaption>
                        Plank 3 cut into eight sections along its length, each drawn as its own cross-section,
                        with the edge found in each section marked. The left edge stays within about 9 mm,
                        but the right edge lands anywhere in a 77 mm range, and the height of the top
                        differs by about 10 mm between sections.
                    </figcaption>
                </figure>
            </section>

            <section>
                <h2>Why the project stopped</h2>
                <p>
                    The project was stopped in August 2026 and not taken further.
                </p>
                <p>
                    The planks were simply too curved. Real planks bow along their length, cup across their
                    width, and often don't lie flat on the conveyor, so one end sits higher than the other.
                    In a scan, those bends look a lot like the slope that the cut is supposed to remove. The
                    "flat top" is never actually flat, so the point where the slope ends and the top begins
                    becomes a matter of interpretation.
                </p>
                <aside className="callout">
                    With a single camera and a single laser line, it turned out to be very hard, and for
                    strongly curved planks impossible, to tell the bend of the plank apart from the shape of
                    its edge, and so to find the optimal cutting line reliably.
                </aside>
                <p>
                    Every method above runs into the same wall: on these planks, the answer depends as much
                    on how the plank is bent as on where it should be cut. More tuning wasn't going to fix
                    that, so the project was not considered for further evaluation.
                </p>
                <p>
                    What remains is a working laser-triangulation scanner, from raw video to calibrated point
                    clouds, and a good lesson in testing an idea on real material early: real planks are far
                    less tidy than the idealised shape the method assumed.
                </p>
            </section>
        </>
    );
}
