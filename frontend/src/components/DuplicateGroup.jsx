import React, { useEffect, useMemo, useState } from "react";
import { ArrowRight, Check, ChevronLeft, ChevronRight, Eye, FolderSearch, SkipForward, Undo2 } from "lucide-react";
import { revealFile } from "../api";
import { bytes, count, date, folderName } from "../model";
import { IconButton } from "./Primitives";
import { Media } from "./Media";
import Lightbox from "./Lightbox";

const manager = navigator.platform.startsWith("Mac") ? "Finder" :
  navigator.platform.startsWith("Win") ? "Explorer" : "file manager";

export default function DuplicateGroup({ id, group, number, length, choice, onChange, onStep }) {
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState("");
  const [revealed, setRevealed] = useState(null);
  const { keeper, skipped } = choice;
  const active = group.findIndex(file => file.id === keeper);
  const selected = group[active];
  // Restoring a skipped copy can remove its entire group from the filter.
  const previewIndex = group.indexOf(preview);

  useEffect(() => {
    setPreview(null);
    setError("");
    setRevealed(null);
  }, [group]);

  // Show full paths when roots with the same name would look identical.
  const locations = useMemo(() => {
    const labels = group.map(file => file.name + "\0" + folderName(file));
    const seen = new Set(), ambiguous = new Set();
    for (const label of labels) {
      if (seen.has(label)) ambiguous.add(label);
      seen.add(label);
    }
    return group.map((file, i) => ambiguous.has(labels[i]) ? file.path : folderName(file));
  }, [group]);

  async function reveal(file) {
    setError("");
    try {
      await revealFile(id, file.id);
      setRevealed(file.id);
    } catch (reason) {
      setError(reason.message);
    }
  }

  const choose = next => onChange({ keeper: next, skipped: false });

  return (
    <section className="comparison">
      <div className="group-heading">
        <div className="group-title" aria-live="polite" aria-atomic="true">
          <h2>Group {number} <span>of {length}</span></h2>
          <p>{count(group.length, "copy", "copies")} <span>·</span> {bytes(group[0].size)} each</p>
        </div>
        <div className="actions">
          <button type="button" className="btn small" onClick={() => onChange({ keeper, skipped: !skipped })}>
            {skipped ? <><Undo2 />Undo skip</> : <><SkipForward />Skip group</>}
          </button>
          <span className="divider" />
          <div className="steppers">
            <IconButton label="Previous group" aria-disabled={number === 1} onClick={() => onStep(-1)}>
              <ChevronLeft />
            </IconButton>
            <IconButton label="Next group" aria-disabled={number === length} onClick={() => onStep(1)}>
              <ChevronRight />
            </IconButton>
          </div>
        </div>
      </div>
      <Media id={id} file={selected} onPreview={() => setPreview(selected)} />
      <fieldset className={"copies" + (skipped ? " skipped" : "")}>
        <legend className="sr">Select the copy to keep in group {number}</legend>
        <div className="copy-grid copy-heading" aria-hidden="true">
          <strong>{skipped ? "Skipped · All copies stay in place" : "Choose one to keep"}</strong>
          <span>Modified</span>
          <span>Action</span>
        </div>
        {group.map((file, index) => {
          const isKeeper = !skipped && keeper === file.id;
          const control = "keep-" + file.id;
          const action = skipped ? "Skipped" : isKeeper ? "Keep" : "Move";
          return (
            <div className={"copy-row" + (isKeeper ? " keeper" : "")} key={file.id}>
              <label className="copy-grid" htmlFor={control} title={file.path}>
                <span className="file-cell">
                  <input type="radio" name="keeper" id={control} checked={isKeeper}
                    aria-label={"Keep copy " + (index + 1) + ", " + file.path}
                    aria-describedby={control + "-status"}
                    onChange={() => choose(file.id)} />
                  <span className="file-details">
                    <strong dir="auto">{file.name}</strong>
                    <span dir="ltr">{locations[index]}</span>
                  </span>
                </span>
                <time dateTime={new Date(file.modified * 1000).toISOString()}
                  title={new Date(file.modified * 1000).toLocaleString()}>{date(file.modified)}</time>
                <span className="action-label" id={control + "-status"}>
                  {skipped ? <SkipForward /> : isKeeper ? <Check /> : <ArrowRight />}{action}
                  <span className="sr">, modified {date(file.modified)}</span>
                </span>
              </label>
              <div className="file-actions">
                <IconButton label={"Preview copy " + (index + 1) + " of " + group.length + ", " + file.name}
                  onClick={() => setPreview(file)}><Eye /></IconButton>
                <IconButton label={"Show copy " + (index + 1) + " in " + manager + ", " + file.name}
                  onClick={() => reveal(file)}>
                  {revealed === file.id ? <Check /> : <FolderSearch />}
                </IconButton>
              </div>
            </div>
          );
        })}
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      {previewIndex >= 0 && <Lightbox id={id} group={group} initial={previewIndex} choice={choice}
        onChoose={choose} onClose={() => setPreview(null)} />}
    </section>
  );
}
