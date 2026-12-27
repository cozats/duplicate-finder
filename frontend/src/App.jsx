import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { CircleCheck, FolderOpen } from "lucide-react";
import { consolidateFiles, native } from "./api";
import { count } from "./model";
import { Header, Shortcuts } from "./components/Primitives";
import FolderInput from "./components/FolderInput";
import ScanProgress from "./components/ScanProgress";
import Review from "./components/Review";
import { Moving, Report } from "./components/ConsolidatePanel";

const titles = {
  setup: "New scan", scanning: "Scanning", review: "Review duplicates",
  empty: "Scan results", moving: "Moving files", report: "Move report",
};

function Empty({ result, onNew }) {
  const { scanned, unreadable } = result;
  return (
    <main className="center-area">
      <section className="state-view">
        {scanned ? <CircleCheck className="state-icon" /> : <FolderOpen className="state-icon" />}
        <h1 id="content" tabIndex="-1">{scanned ? "No duplicates found" : "No media found"}</h1>
        <p>{scanned ? count(scanned, "file") + " checked. No exact matches among the readable files."
          : "These folders contain no supported photos or videos. Try another location."}</p>
        {unreadable > 0 && <p className="warning">{count(unreadable, "item")} couldn’t be read or changed during scanning.</p>}
        <button className="btn primary" onClick={onNew}>Choose folders</button>
      </section>
    </main>
  );
}

export default function App() {
  const [view, setView] = useState("setup");
  const [paths, setPaths] = useState([]);
  const [id, setId] = useState(null);
  const [result, setResult] = useState(null);
  const [report, setReport] = useState(null);
  const [help, setHelp] = useState(false);
  const [stopped, setStopped] = useState(false);
  const previous = useRef("setup");
  const moving = useRef(false);

  useLayoutEffect(() => {
    document.title = titles[view] + " · Duplicate Finder";
    if (view !== previous.current) {
      setHelp(false);
      document.getElementById("content")?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
      previous.current = view;
    }
    native?.postMessage(view === "setup" || view === "moving" ? view : "review").catch(() => {});
  }, [view]);

  useEffect(() => {
    function shortcuts(event) {
      if (event.key === "/" && (event.metaKey || event.ctrlKey) && !document.querySelector("dialog[open]")) {
        event.preventDefault();
        setHelp(true);
      }
    }
    window.addEventListener("keydown", shortcuts);
    return () => window.removeEventListener("keydown", shortcuts);
  }, []);

  function newScan() {
    setView("setup");
    setPaths([]);
    setResult(null);
    setReport(null);
    setId(null);
    setStopped(false);
  }

  const complete = useCallback(data => {
    setResult(data);
    setView(data.groups.length ? "review" : "empty");
  }, []);

  const stop = useCallback(() => {
    setStopped(true);
    setView("setup");
    setId(null);
  }, []);

  async function move(keepers) {
    if (moving.current) return;
    moving.current = true;
    setView("moving");
    try {
      setReport(await consolidateFiles(id, keepers));
    } catch (reason) {
      setReport({ uncertain: true, moves: [], errors: [{ error: reason.message }] });
    } finally {
      moving.current = false;
      setView("report");
    }
  }

  const openHelp = () => setHelp(true);

  return (
    <>
      {view !== "review" && <Header onHelp={openHelp} />}
      {view === "setup" && <FolderInput paths={paths} setPaths={setPaths} stopped={stopped}
        onStart={scanId => { setId(scanId); setStopped(false); setView("scanning"); }} />}
      {view === "scanning" && <ScanProgress id={id} onComplete={complete} onStop={stop} />}
      {view === "empty" && <Empty result={result} onNew={() => setView("setup")} />}
      {view === "review" && <Review id={id} result={result} onNew={newScan} onMove={move} onHelp={openHelp} />}
      {view === "moving" && <Moving />}
      {view === "report" && <Report report={report} onNew={newScan} />}
      {help && <Shortcuts onClose={() => setHelp(false)} />}
    </>
  );
}
