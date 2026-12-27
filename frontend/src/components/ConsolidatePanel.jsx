import React from "react";
import { CircleAlert, CircleCheck, Folder, LoaderCircle, Plus } from "lucide-react";
import { bytes, count } from "../model";
import { Confirmation } from "./Primitives";

export default function ConsolidatePanel({ summary, filtered, onClose, onConfirm }) {
  const { files, folders, total, skipped, keepers } = summary;
  return (
    <Confirmation title={"Move " + count(files, "file") + "?"}
      action={"Move " + count(files, "file")} onClose={onClose} onConfirm={onConfirm}>
      {filtered && <p><strong>This includes groups hidden by the current filter.</strong></p>}
      <p>Duplicate Finder will recheck each match, then move {bytes(total)} into
        {folders.size > 1 ? " these folders" : " this folder"}.</p>
      <ul className="destinations" role="list">
        {Array.from(folders, ([folder, amount]) => (
          <li key={folder}><Folder /><span>{folder.replace(/[/\\]$/, "")}{folder.includes("\\") ? "\\" : "/"}<strong>_duplicates_trash</strong></span>
            <span>{count(amount, "file")}</span></li>
        ))}
      </ul>
      <p>{count(keepers.length, "keeper")} will stay in place.
        {skipped > 0 && " " + count(skipped, "skipped group") + " will be left alone."}</p>
      <p><strong>Nothing is deleted.</strong> Moving files within a drive doesn’t free space. You can restore them manually.</p>
    </Confirmation>
  );
}

export function Moving() {
  return (
    <main className="center-area">
      <section className="state-view">
        <LoaderCircle className="state-icon spin" />
        <h1 id="content" tabIndex="-1">Verifying and moving files</h1>
        <p role="status">Each group is checked again before it moves. Keep the app open and your drives connected.</p>
        <progress aria-label="Consolidating files" />
      </section>
    </main>
  );
}

export function Report({ report, onNew }) {
  const { moved, errors, moves } = report;
  const uncertain = report.uncertain;
  return (
    <main className="center-area">
      <section className="state-view report">
        {errors.length ? <CircleAlert className="state-icon warning" /> : <CircleCheck className="state-icon" />}
        <h1 id="content" tabIndex="-1">
          {uncertain ? "Move status unknown" : moved ? count(moved, "file") + " moved" : "No files moved"}
        </h1>
        {uncertain ? (
          <p>Check the _duplicates_trash folders and scan again before making any more changes.</p>
        ) : moved > 0 && (
          <p>{bytes(report.bytes)} moved into _duplicates_trash. Nothing was deleted.
            To restore a file, move it back to its original location below.</p>
        )}
        {errors.length > 0 && (
          <div className="issues" role="alert">
            <h2>{count(errors.length, "issue")} to review</h2>
            {errors.map(({ path, error }, i) => <p key={i}><strong>{path}</strong>{error}</p>)}
          </div>
        )}
        {moves.length > 0 && (
          <details>
            <summary>View moved files and original locations</summary>
            <dl className="move-list">
              {moves.map(({ source, destination }) => (
                <div key={source}>
                  <dt>From</dt><dd>{source}</dd>
                  <dt>To</dt><dd>{destination}</dd>
                </div>
              ))}
            </dl>
          </details>
        )}
        <button className="btn primary" onClick={onNew}><Plus />New scan</button>
      </section>
    </main>
  );
}
