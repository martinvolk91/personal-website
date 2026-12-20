import React from "react";
import styled from "styled-components";
import {Icon} from "@iconify/react";
import {LINE_COLOR, formatMinutes, reachSummary} from "./projection";

const light = ({theme}) => theme.name === "light";
const subtleBorder = (p) => (light(p) ? "rgba(69, 65, 60, 0.16)" : "rgba(251, 253, 255, 0.14)");
const card = (p) => (light(p) ? "rgba(255, 255, 255, 0.65)" : "rgba(255, 255, 255, 0.045)");

export const LineBadge = styled.span`
  display: inline-block;
  min-width: 1.9rem;
  padding: 0.05rem 0.35rem;
  border-radius: 999px;
  font-size: 0.72rem;
  font-weight: 700;
  line-height: 1.35;
  text-align: center;
  color: #fff;
  background: ${({$line}) => LINE_COLOR[$line]};
`;

const StyledPanel = styled.div`
  display: flex;
  flex-direction: column;
  gap: 1rem;
  height: 100%;
  min-height: 0;

  .panel-card {
    padding: 1rem 1.1rem;
    border-radius: 0.85rem;
    border: 1px solid ${subtleBorder};
    background: ${card};
  }

  .eyebrow {
    margin: 0 0 0.2rem;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    opacity: 0.65;
  }

  .center-name {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
    margin: 0 0 0.85rem;
    font-size: 1.45rem;
    font-weight: 700;
    line-height: 1.2;
  }

  .reach {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 0.4rem;
    margin: 0 0 0.85rem;
    padding: 0;
    list-style: none;

    li {
      padding: 0.45rem 0.25rem;
      border-radius: 0.5rem;
      text-align: center;
      background: ${(p) => (light(p) ? "rgba(69, 65, 60, 0.05)" : "rgba(251, 253, 255, 0.06)")};
    }

    .count {
      display: block;
      font-size: 1.2rem;
      font-weight: 700;
      font-variant-numeric: tabular-nums;
    }

    .limit {
      display: block;
      font-size: 0.72rem;
      opacity: 0.72;
    }
  }

  .facts {
    display: grid;
    grid-template-columns: max-content 1fr;
    gap: 0.2rem 0.75rem;
    margin: 0;
    font-size: 0.9rem;

    dt {
      font-weight: 400;
      opacity: 0.72;
    }

    dd {
      margin: 0;
      font-variant-numeric: tabular-nums;
    }
  }

  .list-card {
    display: flex;
    flex-direction: column;
    flex: 1;
    min-height: 0;
    padding: 0.75rem 0.5rem 0.5rem;
  }

  .list-controls {
    display: flex;
    gap: 0.5rem;
    padding: 0 0.35rem 0.6rem;
  }

  .search {
    position: relative;
    flex: 1;

    svg {
      position: absolute;
      left: 0.6rem;
      top: 50%;
      transform: translateY(-50%);
      opacity: 0.6;
    }

    input {
      width: 100%;
      padding: 0.4rem 0.6rem 0.4rem 2rem;
      border-radius: 0.5rem;
      border: 1px solid ${subtleBorder};
      color: inherit;
      background: ${(p) => (light(p) ? "#fff" : "rgba(0, 0, 0, 0.2)")};
      font-size: 0.92rem;

      &:focus {
        outline: 2px solid var(--primary);
        outline-offset: 0;
      }
    }
  }

  .sort {
    display: inline-flex;
    border: 1px solid ${subtleBorder};
    border-radius: 0.5rem;
    overflow: hidden;

    button {
      padding: 0 0.6rem;
      border: 0;
      font-size: 0.8rem;
      color: inherit;
      background: transparent;

      &[aria-pressed="true"] {
        font-weight: 700;
        background: ${(p) => (light(p) ? "rgba(49, 110, 126, 0.14)" : "rgba(97, 219, 251, 0.16)")};
      }
    }
  }

  .stations {
    flex: 1;
    min-height: 0;
    max-height: 26rem;
    overflow-y: auto;
    margin: 0;
    padding: 0 0.1rem;
    list-style: none;
    scrollbar-width: thin;
  }

  .group {
    position: sticky;
    top: 0;
    z-index: 1;
    padding: 0.4rem 0.6rem 0.25rem;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    opacity: 0.85;
    background: ${({theme}) => theme.background};
  }

  .station {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    width: 100%;
    padding: 0.32rem 0.6rem;
    border: 0;
    border-radius: 0.45rem;
    color: inherit;
    text-align: left;
    background: transparent;
    font-size: 0.92rem;

    &:hover,
    &:focus-visible,
    &.active {
      background: ${(p) => (light(p) ? "rgba(49, 110, 126, 0.12)" : "rgba(97, 219, 251, 0.12)")};
      outline: none;
    }

    .badges {
      display: inline-flex;
      gap: 0.2rem;
      flex-shrink: 0;
    }

    .name {
      flex: 1;
      min-width: 0;
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }

    .minutes {
      font-variant-numeric: tabular-nums;
      opacity: 0.85;
    }
  }

  .empty {
    padding: 0.75rem;
    opacity: 0.7;
  }

  @media screen and (min-width: 992px) {
    .stations {
      max-height: none;
    }
  }
`;

function groupOf(minutes) {
    if (minutes <= 10) {
        return "Within 10 min";
    }
    const upper = Math.ceil(minutes / 10) * 10;
    return `${upper - 10}–${upper} min`;
}

/**
 * The side panel: the centre station with a summary of what it reaches, and
 * every other station with its travel time (the map's table view).
 */
export default function StationPanel({data, center, hover, onHover, onSelect}) {
    const [query, setQuery] = React.useState("");
    const [sortBy, setSortBy] = React.useState("time"); // "time" | "name"
    const summary = React.useMemo(() => reachSummary(data, center), [data, center]);
    const minutes = data.minutes[center];
    const centerStation = data.stations[center];
    const listRef = React.useRef(null);

    // Back to the top of the list whenever the centre changes
    React.useEffect(() => {
        if (listRef.current) {
            listRef.current.scrollTop = 0;
        }
    }, [center]);

    const rows = React.useMemo(() => {
        const term = query.trim().toLocaleLowerCase("de");
        return data.stations
            .map((station, i) => ({station, i, minutes: minutes[i]}))
            .filter(({i, station}) => i !== center && (!term || station.name.toLocaleLowerCase("de").includes(term)))
            .sort((a, b) =>
                sortBy === "time"
                    ? a.minutes - b.minutes || a.station.name.localeCompare(b.station.name, "de")
                    : a.station.name.localeCompare(b.station.name, "de")
            );
    }, [data, minutes, center, query, sortBy]);

    const items = [];
    let lastGroup = null;
    rows.forEach((row) => {
        if (sortBy === "time") {
            const group = groupOf(row.minutes);
            if (group !== lastGroup) {
                items.push(<li key={group} className="group" aria-hidden="true">{group}</li>);
                lastGroup = group;
            }
        }
        items.push(
            <li key={row.station.id}>
                <button
                    type="button"
                    className={`station${row.i === hover ? " active" : ""}`}
                    onClick={() => onSelect(row.i)}
                    onMouseEnter={() => onHover(row.i)}
                    onMouseLeave={() => onHover(null)}
                    onFocus={() => onHover(row.i)}
                    onBlur={() => onHover(null)}
                    aria-label={`${row.station.name}, ${formatMinutes(row.minutes)} from ${centerStation.name}. Centre the map here.`}
                >
                    <span className="badges">
                        {row.station.lines.map((line) => <LineBadge key={line} $line={line}>{line}</LineBadge>)}
                    </span>
                    <span className="name">{row.station.name}</span>
                    <span className="minutes">{formatMinutes(row.minutes)}</span>
                </button>
            </li>
        );
    });

    return (
        <StyledPanel>
            <section className="panel-card" aria-live="polite">
                <p className="eyebrow">Travel times from</p>
                <h2 className="center-name">
                    {centerStation.name}
                    {centerStation.lines.map((line) => <LineBadge key={line} $line={line}>{line}</LineBadge>)}
                </h2>
                <ul className="reach" aria-label="Number of stations reachable within 10, 20, 30 and 40 minutes">
                    {summary.within.map(({limit, count}) => (
                        <li key={limit}>
                            <span className="count">{count}</span>
                            <span className="limit">≤ {limit} min</span>
                        </li>
                    ))}
                </ul>
                <dl className="facts">
                    <dt>Nearest</dt>
                    <dd>{data.stations[summary.nearest.i].name} · {formatMinutes(summary.nearest.minutes)}</dd>
                    <dt>Farthest</dt>
                    <dd>{data.stations[summary.farthest.i].name} · {formatMinutes(summary.farthest.minutes)}</dd>
                    <dt>Average</dt>
                    <dd>{formatMinutes(summary.average)} to the other {summary.total} stations</dd>
                </dl>
            </section>

            <section className="panel-card list-card" aria-label="All stations">
                <div className="list-controls">
                    <label className="search">
                        <Icon icon="ic:round-search" aria-hidden="true"/>
                        <input
                            type="search"
                            placeholder="Find a station"
                            aria-label="Find a station"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                        />
                    </label>
                    <div className="sort" role="group" aria-label="Sort stations">
                        <button type="button" aria-pressed={sortBy === "time"} onClick={() => setSortBy("time")}>
                            Time
                        </button>
                        <button type="button" aria-pressed={sortBy === "name"} onClick={() => setSortBy("name")}>
                            A–Z
                        </button>
                    </div>
                </div>
                <ul className="stations" ref={listRef}>
                    {items}
                    {rows.length === 0 && <li className="empty">No station matches “{query}”.</li>}
                </ul>
            </section>
        </StyledPanel>
    );
}
