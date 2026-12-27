import React, { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDownWideNarrow, ArrowRight, Check, ChevronDown, ChevronRight, RotateCcw, SkipForward } from "lucide-react";
import { bytes, count, isVideo, summarize } from "../model";
import { Confirmation, Header } from "./Primitives";
import { Media } from "./Media";
import DuplicateGroup from "./DuplicateGroup";
import ConsolidatePanel from "./ConsolidatePanel";

function oldest(groups) {
  // The server sorts chronologically at nanosecond precision, then by path.
  return groups.map(group => ({ keeper: group[0].id, skipped: false }));
}

const filters = ["All", "Photos", "Videos", "Skipped"];
const savings = group => (group.length - 1) * group[0].size;

export default function Review({ id, result, onNew, onHelp, onMove }) {
  const { groups, scanned, unreadable } = result;
  const [choices, setChoices] = useState(() => oldest(groups));
  const [current, setCurrent] = useState(0);
  const [filter, setFilter] = useState("All");
  const [sort, setSort] = useState("space");
  const [dialog, setDialog] = useState("");
  const [notice, setNotice] = useState("");
  const rail = useRef(null);
  const detail = useRef(null);
  const focusAfterRestore = useRef(false);
  const summary = useMemo(() => summarize(groups, choices), [groups, choices]);
  const dirty = groups.some((group, i) => choices[i].skipped || choices[i].keeper !== group[0].id);

  const visible = useMemo(() => {
    const indices = groups.map((_, i) => i).filter(i => {
      if (filter === "Skipped") return choices[i].skipped;
      if (filter === "All") return true;
      return filter === (isVideo(groups[i][0]) ? "Videos" : "Photos");
    });
    if (sort === "name") indices.sort((a, b) => groups[a][0].name.localeCompare(groups[b][0].name));
    if (sort === "copies") indices.sort((a, b) => groups[b].length - groups[a].length);
    return indices;
  }, [groups, choices, sort, filter]);

  const selected = visible.includes(current) ? current : visible[0];
  const number = visible.indexOf(selected);
  function step(delta, focus = false) {
    const next = visible[number + delta];
    if (next === undefined) return;
    setCurrent(next);
    if (focus) rail.current.querySelector('[data-index="' + next + '"]')?.focus({ preventScroll: true });
  }

  useEffect(() => {
    const node = rail.current?.querySelector('[aria-current="true"]');
    node?.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (detail.current) detail.current.scrollTop = 0;
    if (focusAfterRestore.current) {
      focusAfterRestore.current = false;
      const target = node ?? detail.current?.querySelector(".filtered-empty button");
      target?.focus({ preventScroll: true });
    }
  }, [selected, filter, sort]);

  useEffect(() => {
    function keydown(event) {
      if (event.defaultPrevented || event.altKey || event.metaKey || event.ctrlKey || event.shiftKey
          || document.querySelector("dialog[open]") || event.target.matches("input,textarea,select,video")) return;
      if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
        event.preventDefault();
        step(event.key === "ArrowRight" ? 1 : -1, rail.current.contains(event.target));
      }
    }
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  });

  function change(choice) {
    const next = [...choices];
    next[selected] = choice;
    setChoices(next);
    setNotice(choice.skipped ? "Group skipped. No copies will move." : "Keeper updated.");
    if (filter === "Skipped" && !choice.skipped) {
      focusAfterRestore.current = true;
      if (visible.length > 1) setCurrent(visible[number + 1] ?? visible[number - 1]);
    }
  }

  function reset() {
    setChoices(oldest(groups));
    setDialog("");
    setFilter("All");
    setNotice("The oldest copy is selected in every group.");
  }

  return (
    <div className="review">
      <Header onNew={() => dirty ? setDialog("new") : onNew()} onHelp={onHelp} />
      <main className="workspace">
        <aside className="rail" aria-label="Duplicate groups">
          <div className="rail-heading">
            <h1 id="content" tabIndex="-1">Groups <span>{visible.length}</span></h1>
            <label className="sort" htmlFor="sort">
              <ArrowDownWideNarrow />
              <select id="sort" name="sort" aria-label="Sort groups" value={sort} onChange={event => setSort(event.target.value)}>
                <option value="space">Largest first</option>
                <option value="name">Filename</option>
                <option value="copies">Most copies</option>
              </select>
              <ChevronDown />
            </label>
          </div>
          <div className="filters" role="group" aria-label="Filter groups">
            {filters.map(name => <button key={name} onClick={() => setFilter(name)}
              aria-pressed={name === filter}>{name}</button>)}
          </div>
          <ul role="list" className="group-list" ref={rail}>
            {visible.map((i, index) => {
              const group = groups[i];
              const first = group[0];
              return (
                <li key={first.id}>
                  <button className="group-item" aria-current={i === selected ? "true" : undefined}
                    data-index={i} tabIndex={i === selected ? 0 : -1} onClick={() => setCurrent(i)}
                    onKeyDown={event => {
                      const directions = { ArrowDown: 1, ArrowUp: -1, Home: -index, End: visible.length - 1 - index };
                      if (Object.hasOwn(directions, event.key)) {
                        event.preventDefault();
                        step(directions[event.key], true);
                      }
                    }}>
                    <Media id={id} file={first} small />
                    <span className="group-description">
                      <strong dir="auto">{first.name}</strong>
                      <span>{count(group.length, "copy", "copies")} <span>·</span> {choices[i].skipped ? "Skipped" : bytes(savings(group))}</span>
                    </span>
                    {choices[i].skipped ? <SkipForward /> : i === selected ? <ChevronRight className="group-point" /> : null}
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="scanned">
            <Check />{count(scanned, "file")} scanned
          </div>
        </aside>

        <div className="detail" ref={detail}>
          {unreadable > 0 && <p className="warning" role="status">{count(unreadable, "item")} couldn’t be read or changed during scanning.</p>}
          {selected === undefined ? (
            <div className="filtered-empty">
              <h2>No {filter === "Skipped" ? "skipped groups" : "matching " + filter.toLowerCase()}</h2>
              <button className="btn" onClick={() => setFilter("All")}>Show all groups</button>
            </div>
          ) : (
            <DuplicateGroup id={id} group={groups[selected]} number={number + 1}
              length={visible.length} choice={choices[selected]} onChange={change} onStep={step} />
          )}
        </div>
      </main>
      <footer className="review-footer">
        <div className="totals" aria-live="polite" aria-atomic="true">
          <div><strong>{bytes(summary.total)}</strong> potential savings</div>
          <div>{count(summary.files, "file")} to move{filter !== "All" && " across all groups"}{summary.skipped > 0 && " · " + summary.skipped + " skipped"}</div>
        </div>
        <div className="actions">
          <button className="btn quiet" onClick={() => setDialog("reset")}>
            <RotateCcw />Keep oldest in all
          </button>
          <button className="btn primary" disabled={!summary.files} onClick={() => setDialog("move")}>
            Consolidate <span className="count-label">{count(summary.files, "file")}</span><ArrowRight />
          </button>
        </div>
      </footer>
      <div role="status" className="sr">{notice}</div>
      {dialog === "move" && <ConsolidatePanel summary={summary} filtered={visible.filter(i => !choices[i].skipped).length < summary.keepers.length} onClose={() => setDialog("")}
        onConfirm={() => onMove(summary.keepers)} />}
      {dialog === "reset" && (
        <Confirmation title="Keep the oldest in every group?" action="Keep oldest in all"
          onClose={() => setDialog("")} onConfirm={reset}>
          <p>Auto-resolve selects the earliest modified copy in every group, including skipped
            and filtered groups. This replaces your choices. Nothing moves yet.</p>
        </Confirmation>
      )}
      {dialog === "new" && (
        <Confirmation title="Start a new scan?" action="New scan" onClose={() => setDialog("")} onConfirm={onNew}>
          <p>This clears your review choices. All files will stay where they are.</p>
        </Confirmation>
      )}
    </div>
  );
}
