import React, { useState } from "react";
import { ImageOff, Maximize2, Play, Video } from "lucide-react";
import { mediaUrl } from "../api";
import { isVideo } from "../model";

export function Media({ id, file, small = false, onPreview }) {
  const [failedId, setFailedId] = useState(null);
  const failed = failedId === file.id;
  const video = isVideo(file);
  const content = failed ? (
    <span className="media-fallback">
      {video ? <Video /> : <ImageOff />}
      {!small && (video ? "Open video" : "Thumbnail unavailable. Open full preview.")}
    </span>
  ) : (
    <>
      <img alt="" draggable="false" loading={small ? "lazy" : "eager"}
        decoding="async" src={mediaUrl(id, file, small ? "thumb" : "preview")}
        onError={() => setFailedId(file.id)} />
      {video && <span className="play"><Play fill="currentColor" /></span>}
    </>
  );
  if (small) return <span className="thumb">{content}</span>;
  return (
    <button className="stage" aria-label={"Open full preview of " + file.name}
      onClick={onPreview} title={"Open full preview of " + file.name}>
      {content}
      <span className="expand"><Maximize2 /></span>
      {!failed && <span className="file-format">{file.extension.slice(1).toUpperCase()}</span>}
    </button>
  );
}
