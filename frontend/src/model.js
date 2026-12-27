const videos = new Set([".mp4", ".mov", ".avi", ".mkv", ".m4v"]);
export const isVideo = file => videos.has(file.extension);
export const baseName = path => path.split(/[/\\]/).filter(Boolean).pop() || path;
export const count = (n, term, plural = term + "s") =>
  n.toLocaleString() + " " + (n === 1 ? term : plural);

export function folderName(file) {
  const root = baseName(file.root);
  return file.folder === "." ? root : [root, ...file.folder.split(/[/\\]/)].join(" / ");
}

export function bytes(size) {
  // Decimal units match Finder's storage reporting.
  const unit = Math.min(4, Math.floor(Math.log10(Math.max(size, 1)) / 3));
  return (size / (1000 ** unit)).toLocaleString(undefined, {
    maximumFractionDigits: unit === 0 ? 0 : 1,
  }) + " " + ["B", "KB", "MB", "GB", "TB"][unit];
}

const formatter = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });
export const date = timestamp => formatter.format(timestamp * 1000);

export function summarize(groups, choices) {
  const keepers = [], folders = new Map();
  let total = 0, files = 0;
  groups.forEach((group, i) => {
    const { keeper, skipped } = choices[i];
    if (skipped) return;
    keepers.push(keeper);
    for (const file of group) {
      if (file.id === keeper) continue;
      folders.set(file.root, (folders.get(file.root) || 0) + 1);
      total += file.size;
      files += 1;
    }
  });
  return { keepers, files, total, folders, skipped: groups.length - keepers.length };
}
