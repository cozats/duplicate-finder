import React, { useState } from "react";
import { Check, ChevronLeft, ChevronRight, ImageOff, ZoomIn, ZoomOut } from "lucide-react";
import { mediaUrl } from "../api";
import { bytes, date, isVideo } from "../model";
import { Dialog, IconButton } from "./Primitives";

export default function Lightbox({ id, group, initial, choice, onChoose, onClose }) {
  const [index, setIndex] = useState(initial);
  const [zoom, setZoom] = useState(false);
  const [failed, setFailed] = useState(false);
  const file = group[index];
  const video = isVideo(file);
  const keep = choice.keeper === file.id && !choice.skipped;
  const src = mediaUrl(id, file, "full");

  function navigate(delta) {
    const next = index + delta;
    if (next < 0 || next >= group.length) return;
    setZoom(false);
    setFailed(false);
    setIndex(next);
  }

  return (
    <Dialog title={file.name} className="lightbox" onClose={onClose}
      onKeyDown={event => {
        if (event.target.tagName === "VIDEO" || event.altKey || event.metaKey || event.ctrlKey) return;
        if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          event.preventDefault();
          navigate(event.key === "ArrowLeft" ? -1 : 1);
        }
      }}>
      <div className="full-stage">
        <IconButton label="Previous copy" aria-disabled={index === 0} onClick={() => navigate(-1)}>
          <ChevronLeft />
        </IconButton>
        <div className={"viewport" + (zoom ? " zoom" : "")} key={file.id}>
          {failed ? (
            <p className="media-fallback" role="status"><ImageOff />Preview unavailable. Check the original file in its folder.</p>
          ) : video ? (
            <video src={src} controls playsInline preload="metadata" aria-label={file.name}
              onError={() => setFailed(true)} />
          ) : (
            <img src={src} alt={file.name} onError={() => setFailed(true)} />
          )}
        </div>
        <IconButton label="Next copy" aria-disabled={index === group.length - 1} onClick={() => navigate(1)}>
          <ChevronRight />
        </IconButton>
      </div>
      <div className="full-info">
        <div className="file-details" aria-live="polite" aria-atomic="true">
          <strong>Copy {index + 1} of {group.length} · {date(file.modified)} · {bytes(file.size)}</strong>
          <span>{file.path}</span>
        </div>
        {!failed && !video && (
          <IconButton label={zoom ? "Fit to window" : "Actual size"} onClick={() => setZoom(!zoom)}>
            {zoom ? <ZoomOut /> : <ZoomIn />}
          </IconButton>
        )}
        <button className="btn" aria-pressed={keep} onClick={() => onChoose(file.id)}>
          {keep && <Check />}{keep ? "Keeper" : "Keep this copy"}
        </button>
      </div>
    </Dialog>
  );
}
