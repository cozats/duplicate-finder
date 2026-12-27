import React, { useLayoutEffect, useRef, useState } from "react";
import { ArrowRight, Check, Folder, FolderPlus, LoaderCircle, LockKeyhole, Plus, X } from "lucide-react";
import { native, startScan } from "../api";
import { baseName, count } from "../model";
import { Dialog, IconButton } from "./Primitives";

export default function FolderInput({ paths, setPaths, onStart, stopped }) {
  const [dialog, setDialog] = useState(false);
  const [editing, setEditing] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const form = useRef(null);
  const desktop = Boolean(native) || import.meta.env.MODE === "desktop";

  function add(next) {
    setPaths(previous => [...new Set([...previous, ...next])]);
    setError(next.length ? "" : "Drop folders here. Individual files can’t be scanned.");
  }

  // Register before the parent tells the Mac window it can accept drops.
  useLayoutEffect(() => {
    function drop(event) {
      if (!pending && !dialog) add(event.detail);
    }
    function shortcut(event) {
      if ((event.metaKey || event.ctrlKey) && event.key === "Enter"
          && !document.querySelector("dialog[open]") && !pending && paths.length) {
        event.preventDefault();
        form.current.requestSubmit();
      }
    }
    window.addEventListener("finder-folders", drop);
    window.addEventListener("keydown", shortcut);
    return () => {
      window.removeEventListener("finder-folders", drop);
      window.removeEventListener("keydown", shortcut);
    };
  }, [pending, dialog, paths]);

  async function pick() {
    if (!native) return setDialog(true);
    try {
      const chosen = await native.postMessage("choose");
      if (chosen.length) add(chosen);
    } catch {
      setError("The folder picker is unavailable. Enter the full paths instead.");
    }
  }

  function submitPaths(event) {
    event.preventDefault();
    const lines = editing.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    if (!lines.length) return;
    add(lines);
    setEditing("");
    setDialog(false);
  }

  async function scan(event) {
    event.preventDefault();
    if (pending || !paths.length) return;
    setError("");
    setPending(true);
    try {
      const { scan_id } = await startScan(paths);
      onStart(scan_id);
    } catch (reason) {
      setError(reason.message);
      setPending(false);
    }
  }

  return (
    <main className="center-area setup-wrap">
      <div className="setup">
        <div className="introduction">
          <h1 id="content" tabIndex="-1">Find duplicates</h1>
          <p>Compare photos and videos across folders. Exact copies match even when their names differ.</p>
          <div className="principle"><LockKeyhole />{desktop ? "Everything stays on this Mac." : "Everything stays on this device."}</div>
        </div>

        <form ref={form} onSubmit={scan} className="sources">
          {paths.length === 0 ? (
            <div className="empty-folders">
              <img src="./folder.svg" alt="" width="210" height="154" />
              <h2>{desktop ? "Drop folders here" : "Choose folders to scan"}</h2>
              <p>Subfolders are included.</p>
              <div className="actions">
                <button className="btn primary" type="button" onClick={pick}>
                  <FolderPlus />{desktop ? "Choose folders" : "Add folder paths"}
                </button>
                {desktop && <button className="btn" type="button" onClick={() => setDialog(true)}>Enter paths</button>}
              </div>
            </div>
          ) : (
            <>
              <div className="source-heading">
                <h2>{count(paths.length, "folder")}</h2>
                <div className="actions">
                  {desktop && <button type="button" className="btn text small" disabled={pending}
                    onClick={() => setDialog(true)}>Enter paths</button>}
                  <button type="button" className="btn small" disabled={pending} onClick={pick}><Plus />Add folders</button>
                </div>
              </div>
              <ul className="source-list" role="list">
                {paths.map(path => (
                  <li key={path}>
                    <Folder />
                    <div><strong>{baseName(path)}</strong><span>{path}</span></div>
                    <IconButton label={"Remove " + path} disabled={pending}
                      onClick={() => { setPaths(paths.filter(p => p !== path)); setError(""); }}>
                      <X />
                    </IconButton>
                  </li>
                ))}
              </ul>
              <p className="hint"><Check />Includes subfolders. Nothing moves during a scan.</p>
              <button type="submit" className="btn primary scan-start" disabled={pending}>
                {pending ? <><LoaderCircle className="spin" />Checking folders…</> : <>Scan for duplicates<ArrowRight /></>}
              </button>
            </>
          )}
          {error && <p className="error" role="alert">{error}</p>}
          {stopped && !error && <p role="status" className="notice">Scan stopped. No files moved.</p>}
        </form>
        <div className="setup-notes">
          <p><strong>Photos</strong> JPG, PNG, GIF, HEIC, WebP</p>
          <p><strong>Videos</strong> MP4, MOV, AVI, MKV, M4V</p>
        </div>
      </div>
      {dialog && (
        <Dialog title="Add folders" onClose={() => setDialog(false)}>
          <form onSubmit={submitPaths}>
            <label htmlFor="folder-paths">Full folder paths</label>
            <p className="hint" id="path-hint">Enter one folder per line, including the drive or volume.</p>
            <textarea name="paths" id="folder-paths" aria-describedby="path-hint"
              value={editing} onChange={event => setEditing(event.target.value)} autoComplete="off"
              rows="5" spellCheck="false" autoCapitalize="none" data-initial required
              placeholder={navigator.platform.startsWith("Win") ? "D:\\Photos\nD:\\Backup" : "/Users/name/Pictures\n/Volumes/Archive/Photos"}
              onKeyDown={event => {
                if ((event.metaKey || event.ctrlKey) && event.key === "Enter") {
                  event.preventDefault();
                  event.currentTarget.form.requestSubmit();
                }
              }} />
            <div className="dialog-actions">
              <button type="button" className="btn" onClick={() => setDialog(false)}>Cancel</button>
              <button type="submit" className="btn primary" disabled={!editing.trim()}>Add folders</button>
            </div>
          </form>
        </Dialog>
      )}
    </main>
  );
}
