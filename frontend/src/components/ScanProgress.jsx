import React, { useEffect, useRef, useState } from "react";
import { ScanLine, Square, RotateCcw } from "lucide-react";
import { scanStatus, scanResults, stopScan } from "../api";
import { count } from "../model";

export default function ScanProgress({ id, onComplete, onStop }) {
  const [progress, setProgress] = useState({ phase: "collecting", scanned: 0, total: 0 });
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [stopping, setStopping] = useState(false);
  const stoppingRef = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let timer;
    async function poll() {
      try {
        const status = await scanStatus(id, signal);
        if (signal.aborted) return;
        setProgress(status);
        if (status.status === "complete") {
          if (stoppingRef.current) return onStop();
          const result = await scanResults(id, signal);
          if (!signal.aborted) stoppingRef.current ? onStop() : onComplete(result);
        } else if (status.status === "stopped") {
          onStop();
        } else if (status.status === "scanning") {
          timer = setTimeout(poll, 350);
        } else {
          setError(status.error || "Scan unavailable. Start a new scan.");
        }
      } catch (reason) {
        if (!signal.aborted) setError(reason.message);
      }
    }
    poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [id, onComplete, onStop, attempt]);

  async function cancel() {
    stoppingRef.current = true;
    setStopping(true);
    try {
      await stopScan(id);
      if (error) onStop();
    } catch (reason) {
      stoppingRef.current = false;
      setStopping(false);
      setError(reason.message);
    }
  }

  const { phase, total, scanned } = progress;
  const collecting = phase === "collecting";
  const pct = Math.floor(scanned * 100 / Math.max(1, total));
  return (
    <main className="center-area">
      <section className="state-view">
        <ScanLine className="state-icon" />
        <h1 id="content" tabIndex="-1">{error ? "Scan interrupted" : stopping ? "Stopping scan" :
          collecting ? "Finding files" : "Checking for duplicates"}</h1>
        {error ? (
          <>
            <p className="error" role="alert">{error}</p>
            <div className="actions">
              {progress.status !== "error" && (
                <button className="btn" onClick={() => { setError(""); setAttempt(n => n + 1); }}><RotateCcw />Retry</button>
              )}
              <button className="btn primary" onClick={progress.status === "scanning" ? cancel : onStop}>Back to folders</button>
            </div>
          </>
        ) : (
          <>
            <p>{collecting ? "Looking for photos and videos in your folders."
              : "Comparing file contents with SHA-256. Nothing is being moved."}</p>
            <progress aria-label="Files checked" max={Math.max(total, 1)} value={collecting ? undefined : scanned} />
            <div className="scan-counts">
              <span>{collecting ? count(total, "file") + " found" : scanned.toLocaleString() + " of " + count(total, "file")}</span>
              {!collecting && <strong>{pct}%</strong>}
            </div>
            <button className="btn" onClick={cancel} disabled={stopping}><Square />{stopping ? "Stopping…" : "Stop scan"}</button>
          </>
        )}
      </section>
    </main>
  );
}
