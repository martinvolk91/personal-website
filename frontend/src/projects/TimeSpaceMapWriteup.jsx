// Write-up for the Time-Space Map project page (/projects/time-space-map).
// Source: github.com/martinvolk91/time-space-maps (README, src/data_retrieval and
// src/data_preparation notebooks; built December 2021 – January 2022).
// The numbers (95 stations, 0.5–56 minutes, median 21, 3.36 minutes per km, the
// same-line and different-line medians, the Stephansplatz, Schwedenplatz and
// Seestadt examples) were computed from the demo's data file,
// public/data/time-space-map/ubahn-2021-12-01.json, after the December 2026
// corrections. The size of the corrections was measured against the original
// 2022 dataset.
import {Link} from "react-router-dom";
import {ProjectionDiagram, StephansplatzMaps} from "./timeSpaceMapFigures";

export default function TimeSpaceMapWriteup() {
    return (
        <>
            <section>
                <h2>What it does</h2>
                <p>
                    An ordinary map shows how far apart places are. This one shows how long it takes to
                    travel between them. It covers the Vienna U-Bahn: pick a station, and every other
                    station moves so that its distance from yours is the travel time by metro, in minutes.
                </p>
                <p>
                    Rings around your station mark 10, 20, 30 and 40 minutes, so you can see at a glance
                    what is close and what is a long trip. Each station stays in the same direction as on a
                    normal map, so the city is still recognisable. Pick another station and the
                    whole map rearranges around it.
                </p>
                <p>
                    You can <Link to="/TimeSpaceMap">try the interactive map</Link>. Its Geography view puts
                    the stations back where they really are, and switching between the two views shows which
                    stations the metro pulls closer and which it pushes away.
                </p>
            </section>

            <section>
                <h2>The idea</h2>
                <p>
                    The project started from one question: how would a map look if the distance between
                    points showed travel time instead of distance in space? Asked about a whole city, that
                    is a big question, so it started small, with the stations of the Vienna U-Bahn: five
                    lines (U1, U2, U3, U4 and U6; there is no U5) and fewer than a hundred stations.
                </p>
                <aside className="callout">
                    Keep every station in the same direction from you, but place it as far away as it takes
                    to get there.
                </aside>
                <p>
                    A map like this can only be drawn from one point of view. The travel times between all
                    the stations can't be laid out on a flat sheet with every distance right at once, but the
                    times from one station can. So the map is user-centric: it is always drawn around one
                    station, and it looks different from every station.
                </p>
            </section>

            <section>
                <h2>The data</h2>
                <p>
                    Wiener Linien, which runs Vienna's public transport, publishes
                    {" "}<a href="https://www.data.gv.at/katalog/dataset/wiener-linien-echtzeitdaten-via-datendrehscheibe-wien">open
                    data</a> about its network. It includes CSV files listing the lines, stops and
                    stations, with their coordinates. Stations are identified by DIVA numbers. One DIVA
                    number groups all the platforms of a station, so Karlsplatz, where three lines meet,
                    counts as a single place.
                </p>
                <p>
                    The coordinates give the real map. The travel times took more work. The first attempt
                    used the real-time departure data, but it was too volatile to give stable travel times.
                    So the times come from the Wiener Linien journey planner instead, through
                    its <a href="https://data.wien.gv.at/pdf/wiener-linien-routing.pdf">routing API</a>:
                    given a start, a destination and a departure time, it returns a journey with the
                    departure and arrival time at every stop along the way. Every request was limited to the
                    metro, with all other means of transport excluded, allowed at most four changes, and
                    asked for a departure on Wednesday 1 December 2021 at 12:00.
                </p>

                <h3>Many pairs from one journey</h3>
                <p>
                    A map centred on any station needs the travel time from every station to every other:
                    about 4,500 pairs of stations, or twice that counting both directions. Asking the
                    journey planner about each pair separately would mean thousands of requests to a free
                    public service.
                </p>
                <p>
                    Instead, the data notebook asked for a few dozen long journeys between the ends of the
                    lines: each line from one end to the other, then every pair of line ends. That is about
                    40 pairs, each asked in both directions, with a short pause between requests. A
                    trip along the whole U3, from Ottakring to Simmering, stops at 21 stations, and the
                    planner lists the times at each of them. That one answer gives the travel time between
                    any two stations along the way: 210 pairs from a single request. Journeys between the
                    ends of different lines include changes, so they cover pairs on different lines too.
                </p>
                <p>
                    Where several journeys covered the same pair, the first one was kept. Because the times
                    are read from each journey's stop-by-stop times, they include the waits at changes as
                    they were timetabled at that moment, but not the wait for the first train.
                </p>
                <p>
                    Of the 99 station ids in the data, four had gaps in the routing data and were left out:
                    the two ids of Neue Donau, Museumsquartier and Rathaus. That leaves 95 stations and a
                    95 × 95 table of travel times, to the half minute. They range from half a minute to
                    56 minutes, from Siebenhirten to Seestadt at the far ends of the U6 and U2. The median
                    is 21 minutes.
                </p>
            </section>

            <section>
                <h2>Building the map</h2>
                <p>
                    Each station's place on the time map comes from two things: its direction from the
                    centre station on the real map, and the travel time to it. For a centre
                    station <em>s</em> and a destination <em>d</em>, the direction comes from how far
                    {" "}<em>d</em> lies to the east and to the north of <em>s</em>, in kilometres, and the
                    travel time <em>t</em> (in minutes) sets the distance:
                </p>
                <p>
                    <code>east = Δlon · 111.32 km · cos(latitude)</code><br/>
                    <code>north = Δlat · 110.57 km</code><br/>
                    <code>angle = atan2(east, north)</code><br/>
                    <code>x = sin(angle) · t, y = cos(angle) · t</code>
                </p>
                <p>
                    The angle is the bearing, measured clockwise from north, so north stays up and east
                    stays on the right. The station ends up exactly <em>t</em> away from the centre, so one
                    unit on the map is one minute. The cosine matters: a degree of longitude gets shorter
                    away from the equator, and in Vienna it is only about two thirds as long as a degree of
                    latitude.
                </p>
                <aside className="callout">
                    <p>
                        <strong>Corrected in December 2026.</strong> The first version of the map, from
                        2022, worked out the angle straight from the differences in degrees, without the
                        cosine. That turned stations towards the east–west axis, by 7° on average and up to
                        11°. It also read the table of travel times the wrong way round, so it showed the
                        time it takes to get <em>to</em> the chosen station rather than <em>from</em> it.
                        Most trips take about as long in both directions, but 79% of the station pairs
                        differed, by 1.8 minutes on average and up to 12. Both are fixed here and in the
                        original project.
                    </p>
                </aside>
                <p>
                    In other words, every station slides along the line from the centre through its real
                    position until its distance equals its travel time. A station that is quick to reach
                    slides inwards; one that is slow to reach slides outwards.
                </p>
                <figure>
                    <ProjectionDiagram/>
                    <figcaption>
                        A made-up example. Suppose A and D are on your line, and B and C need a change. On
                        the time map each station keeps its direction but moves along its ray to a distance
                        equal to its travel time: A and D move inwards, B and C move outwards, even though B
                        is the closest of the four on the real map. The dashed outlines show where they
                        started.
                    </figcaption>
                </figure>
                <p>
                    Picking another station repeats this from the new centre, which is why every station
                    has its own map.
                </p>
                <p>
                    To compare the time map with the real one, the demo's Geography view places the
                    stations at their real positions, scaled at 10/3 minutes per kilometre, so the same
                    rings read 3, 6, 9 and 12 km. That scale is close to the network's typical pace: across
                    all pairs of stations, the median is 3.36 minutes per kilometre, about 18 km/h from
                    station to station, changes included. With both views on the same scale, a station that
                    is better connected than average moves inwards when you switch from geography to travel
                    time, and one that is worse connected moves outwards. Both views use the same directions,
                    so every station moves straight in or out.
                </p>
            </section>

            <section>
                <h2>Reading the map</h2>
                <figure>
                    <StephansplatzMaps/>
                    <figcaption>
                        The network seen from Stephansplatz, in the middle of the city. Left: the stations
                        at their real positions, on the Geography scale. Right: each station at the distance
                        of its travel time. On a computer, hover over a station to see its distance and time.
                    </figcaption>
                </figure>
                <p>
                    <strong>Your own line pulls in, other lines push out.</strong> From Stephansplatz,
                    Leopoldau and Siebenhirten are both about 9.7 km away. Leopoldau is on the U1, 18 minutes
                    away without a change. Siebenhirten is on the U6, which you have to change to, and takes
                    29 minutes. On the time map the U1 towards Leopoldau is pulled in and the U6 is pushed
                    out: the stretch from Burggasse-Stadthalle to Nußdorfer Straße is less than 3 km from
                    Stephansplatz, but 12 to 21 minutes away. Across the whole network, pairs of stations on the same line
                    take a median of 2.2 minutes per kilometre, and pairs on different lines 3.8.
                </p>
                <p>
                    <strong>Short distances can be slow.</strong> Schottentor is only about a kilometre from
                    Stephansplatz, but there is no direct line between them, so the trip includes a change
                    and takes 15 minutes. On the time map it lands farther out than Kagran, which is 6 km
                    away on the U1 and takes 10 minutes.
                </p>
                <p>
                    <strong>The middle is the best place to start.</strong> From Schwedenplatz, where the U1
                    and U4 meet, 84 of the other 94 stations are within 20 minutes. From Seestadt, at the
                    outer end of the U2, only 12 are, and the median trip takes 37 minutes. The maps
                    of the outer stations are lopsided: almost everything is far away, and in roughly the
                    same direction.
                </p>
            </section>

            <section>
                <h2>Limitations</h2>
                <ul>
                    <li>
                        <strong>One moment in time.</strong> All the times are for a Wednesday at noon.
                        Evenings, weekends and disruptions would give different maps, and so could a
                        different departure minute, because the waits at changes depend on when you reach
                        the platform.
                    </li>
                    <li>
                        <strong>The first wait is missing.</strong> The times start when the first train
                        leaves, so the wait for it is not included. Waits at changes are.
                    </li>
                    <li>
                        <strong>Metro only.</strong> Walking, trams, buses and the S-Bahn are not included,
                        so trips that are quicker on foot or by tram look slower here than they are in
                        practice.
                    </li>
                    <li>
                        <strong>Stations only.</strong> Only the stations are moved. The lines are drawn as
                        straight segments between stations, not along the real tracks.
                    </li>
                    <li>
                        <strong>Missing stations.</strong> Neue Donau, Museumsquartier and Rathaus (four
                        station ids) are not on the map.
                    </li>
                    <li>
                        <strong>Directions are as the crow flies.</strong> Each station keeps its
                        straight-line direction from the centre, even when the metro sets off the other way
                        first.
                    </li>
                    <li>
                        <strong>Only distances to the centre are travel times.</strong> Two stations that
                        end up close together on the time map are not necessarily quick to travel between.
                        To see that, centre the map on one of them.
                    </li>
                </ul>
            </section>

            <section>
                <h2>Ideas for later</h2>
                <p>
                    The map only moves the stations. The next question is how the tracks between them would
                    look if the same were applied to them, so that the lines bend with the time map. After
                    that come the roads, and the whole city: a map of Vienna where every place sits as far
                    away as it takes to get there.
                </p>
            </section>

            <section>
                <h2>Further reading</h2>
                <ul>
                    <li>
                        <a href="https://github.com/martinvolk91/time-space-maps">time-space-maps</a> on
                        GitHub: the notebooks and the data (MIT licence).
                    </li>
                    <li>
                        <a href="https://www.data.gv.at/katalog/dataset/wiener-linien-echtzeitdaten-via-datendrehscheibe-wien">Wiener
                        Linien open data</a> on data.gv.at, the Austrian open data portal.
                    </li>
                    <li>
                        <a href="https://data.wien.gv.at/pdf/wiener-linien-routing.pdf">Wiener Linien routing
                        API documentation</a> (PDF).
                    </li>
                    <li>
                        The <a href="https://martinvolk91.github.io/time-space-maps/">original demo</a>, a
                        Plotly page on GitHub Pages. The <Link to="/TimeSpaceMap">version on this
                        site</Link> is a rebuild in React and SVG with the same data.
                    </li>
                </ul>
            </section>
        </>
    );
}
