import React from "react";
import {useSelector} from "react-redux";
import {Link, useSearchParams} from "react-router-dom";
import styled from "styled-components";
import {Alert, Container} from "react-bootstrap";
import {selectData} from "./homeSlice";
import Footer from "../components/Footer";
import {Loading} from "../components/globalStyledComponents";
import MapCanvas from "../components/time-space-map/MapCanvas";
import StationPanel from "../components/time-space-map/StationPanel";
import {DATA_URL, LINES, LINE_COLOR, validateData} from "../components/time-space-map/projection";

const DEFAULT_STATION = "Landstraße";
const LOAD_ERROR_MESSAGE = "Could not load the map data. Please refresh the page to try again.";

const light = ({theme}) => theme.name === "light";
const subtleBorder = (p) => (light(p) ? "rgba(69, 65, 60, 0.18)" : "rgba(251, 253, 255, 0.16)");
const accent = (p) => (light(p) ? "var(--primary-dark)" : "var(--primary)");

const StyledPage = styled.main`
  min-height: calc(100vh - var(--min-footer-height) - var(--nav-height));
  padding: 1.5rem 0 3rem;

  .page-header {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 0.5rem 2rem;
    margin-bottom: 1.25rem;

    h1 {
      margin: 0 0 0.35rem;
      font-size: clamp(1.6rem, 4vw, 2.2rem);
      font-weight: 700;
      line-height: 1.15;
    }

    p {
      max-width: 44rem;
      margin: 0;
      font-size: 1.02rem;
      line-height: 1.55;
      opacity: 0.85;
    }

    .how {
      font-weight: 600;
      white-space: nowrap;
      color: ${accent};
      text-underline-offset: 0.2em;
    }
  }

  .toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.75rem 1.5rem;
    margin-bottom: 1rem;
  }

  .control-label {
    margin-right: 0.5rem;
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    opacity: 0.65;
  }

  .segmented {
    display: inline-flex;
    padding: 0.2rem;
    border-radius: 0.6rem;
    border: 1px solid ${subtleBorder};
    background: ${(p) => (light(p) ? "rgba(255, 255, 255, 0.6)" : "rgba(255, 255, 255, 0.04)")};

    button {
      padding: 0.3rem 0.85rem;
      border: 0;
      border-radius: 0.45rem;
      font-size: 0.9rem;
      font-weight: 600;
      color: inherit;
      background: transparent;
      transition: background 0.2s ease;

      &[aria-pressed="true"] {
        color: #27272a;
        background: var(--primary);
      }

      &:focus-visible {
        outline: 2px solid ${accent};
        outline-offset: 1px;
      }
    }
  }

  .chips {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 0.35rem;

    button {
      display: inline-flex;
      align-items: center;
      gap: 0.35rem;
      padding: 0.2rem 0.65rem 0.2rem 0.45rem;
      border-radius: 999px;
      border: 1px solid ${subtleBorder};
      font-size: 0.85rem;
      font-weight: 700;
      color: inherit;
      background: transparent;

      .swatch {
        width: 1.1rem;
        height: 0.3rem;
        border-radius: 999px;
      }

      &[aria-pressed="false"] {
        opacity: 0.45;
        text-decoration: line-through;
      }

      &:focus-visible {
        outline: 2px solid ${accent};
        outline-offset: 1px;
      }
    }
  }

  .switch {
    display: inline-flex;
    align-items: center;
    gap: 0.45rem;
    margin: 0;
    font-size: 0.9rem;
    cursor: pointer;

    input {
      width: 1rem;
      height: 1rem;
      accent-color: var(--primary-dark);
    }
  }

  .layout {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 1.5rem;
  }

  .map-card {
    padding: 0.5rem;
    border-radius: 1rem;
    border: 1px solid ${subtleBorder};
    background: ${(p) => (light(p) ? "rgba(255, 255, 255, 0.45)" : "rgba(255, 255, 255, 0.025)")};
  }

  .map-size {
    width: 100%;
    margin: 0 auto;
  }

  .status {
    display: grid;
    place-items: center;
    min-height: 50vh;
    text-align: center;
  }

  .source {
    margin: 1.25rem 0 0;
    font-size: 0.85rem;
    opacity: 0.7;

    a {
      color: inherit;
    }
  }

  @media screen and (min-width: 992px) {
    /* The map is as large as fits both the width and the screen height; the
       panel takes the rest of the row */
    .layout {
      grid-template-columns:
        min(calc(100% - 21rem - 1.5rem), max(28rem, calc(100vh - var(--nav-height) - 16rem)))
        minmax(21rem, 1fr);
    }

    /* The map decides the row's height; the panel fills it and scrolls inside */
    .panel-slot {
      position: relative;
    }

    .panel-slot > div {
      position: absolute;
      inset: 0;
    }

  }
`;

function useMapData() {
    const [state, setState] = React.useState({status: "loading", data: null});
    React.useEffect(() => {
        let cancelled = false;
        fetch(DATA_URL)
            .then((response) => {
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }
                return response.json();
            })
            .then((json) => {
                if (!cancelled) {
                    setState({status: "loaded", data: validateData(json)});
                }
            })
            .catch((error) => {
                console.error("Error loading the time-space map data:", error);
                if (!cancelled) {
                    setState({status: "error", data: null});
                }
            });
        return () => {
            cancelled = true;
        };
    }, []);
    return state;
}

function Explorer({data}) {
    const [searchParams, setSearchParams] = useSearchParams();
    const [hiddenLines, setHiddenLines] = React.useState(() => new Set());
    const [moreNames, setMoreNames] = React.useState(false);
    const [hover, setHover] = React.useState(null);

    // The centre station and the view live in the URL (?from=…&view=geo), so a
    // view can be shared.
    const view = searchParams.get("view") === "geo" ? "geo" : "time";
    const center = React.useMemo(() => {
        const byName = (name) => data.stations.findIndex((s) => s.name === name);
        const requested = byName(searchParams.get("from"));
        return requested >= 0 ? requested : Math.max(byName(DEFAULT_STATION), 0);
    }, [data, searchParams]);

    const update = (changes) => {
        const next = {from: data.stations[center].name, view, ...changes};
        const params = {from: next.from};
        if (next.view === "geo") {
            params.view = "geo";
        }
        setSearchParams(params, {replace: true});
    };

    const select = (i) => {
        setHover(null);
        // Picking a station on hidden lines shows its lines again
        const {lines} = data.stations[i];
        if (lines.every((line) => hiddenLines.has(line))) {
            setHiddenLines((prev) => new Set([...prev].filter((line) => !lines.includes(line))));
        }
        update({from: data.stations[i].name});
    };

    const toggleLine = (id) => {
        setHiddenLines((prev) => {
            const next = new Set(prev);
            if (next.has(id)) {
                next.delete(id);
            } else if (next.size < LINES.length - 1) {
                next.add(id); // always keep at least one line
            }
            return next;
        });
    };

    return (
        <>
            <div className="toolbar">
                <div>
                    <span className="control-label" id="view-label">View</span>
                    <span className="segmented" role="group" aria-labelledby="view-label">
                        <button type="button" aria-pressed={view === "time"} onClick={() => update({view: "time"})}>
                            Travel time
                        </button>
                        <button type="button" aria-pressed={view === "geo"} onClick={() => update({view: "geo"})}>
                            Geography
                        </button>
                    </span>
                </div>
                <div>
                    <span className="control-label" id="lines-label">Lines</span>
                    <span className="chips" role="group" aria-labelledby="lines-label">
                        {LINES.map(({id}) => (
                            <button key={id} type="button" aria-pressed={!hiddenLines.has(id)}
                                    onClick={() => toggleLine(id)}>
                                <span className="swatch" style={{background: LINE_COLOR[id]}}/>
                                {id}
                            </button>
                        ))}
                    </span>
                </div>
                <label className="switch">
                    <input type="checkbox" checked={moreNames} onChange={(e) => setMoreNames(e.target.checked)}/>
                    More station names
                </label>
            </div>

            <div className="layout">
                <div className="map-card">
                    <div className="map-size">
                        <MapCanvas
                            data={data}
                            center={center}
                            view={view}
                            hiddenLines={hiddenLines}
                            moreNames={moreNames}
                            hover={hover}
                            onHover={setHover}
                            onSelect={select}
                        />
                    </div>
                </div>
                <div className="panel-slot">
                    <StationPanel data={data} center={center} hover={hover} onHover={setHover} onSelect={select}/>
                </div>
            </div>
        </>
    );
}

export default function TimeSpaceMap() {
    const {name} = useSelector(selectData);
    const {status, data} = useMapData();

    React.useEffect(() => {
        document.title = `${name} | Time-Space Map`;
    }, [name]);

    return (
        <>
            <StyledPage>
                <Container>
                    <header className="page-header">
                        <div>
                            <h1>Vienna's U-Bahn, drawn by travel time</h1>
                            <p>
                                Each station keeps its direction from the centre station, but its distance is the
                                time it takes to get there. Click any station, or pick one from the list, to see the
                                city from there.
                            </p>
                        </div>
                        <Link to="/projects/time-space-map" className="how">How does it work?</Link>
                    </header>

                    {status === "loading" && (
                        <div className="status" role="status">
                            <Loading aria-label="Loading the map"/>
                        </div>
                    )}
                    {status === "error" && <Alert variant="danger">{LOAD_ERROR_MESSAGE}</Alert>}
                    {status === "loaded" && <Explorer data={data}/>}

                    <p className="source">
                        Travel times from the Wiener Linien journey planner for Wednesday 1 December 2021 at 12:00,
                        U-Bahn only; station data from{" "}
                        <a href="https://www.data.gv.at/katalog/dataset/wiener-linien-echtzeitdaten-via-datendrehscheibe-wien">
                            Wiener Linien open data
                        </a>.
                    </p>
                </Container>
            </StyledPage>
            <Footer/>
        </>
    );
}
