// Relative URLs keep even media requests inside the private desktop session.
const endpoint = (id = "") => "./api/scans" + (id ? "/" + id : "");
export const native = window.webkit?.messageHandlers?.finder;

async function request(url, body, signal) {
  const options = { signal, headers: { "X-Duplicate-Finder": "1" } };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Cannot reach the local app. Reopen Duplicate Finder and try again.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    throw new Error(typeof data?.detail === "string" ? data.detail
      : "The local app couldn’t complete the request. Check your folders and try again.");
  }
  return data;
}

export const startScan = paths => request(endpoint(), { paths });
export const scanStatus = (id, signal) => request(endpoint(id) + "/status", undefined, signal);
export const stopScan = id => request(endpoint(id) + "/stop", {});
export const scanResults = (id, signal) => request(endpoint(id) + "/results", undefined, signal);
export const consolidateFiles = (id, keepers) => request(endpoint(id) + "/consolidate", { keepers });
export const revealFile = (id, fileId) => request(endpoint(id) + "/reveal/" + fileId, {});
export const mediaUrl = (id, file, variant) => endpoint(id) + "/media/" + file.id + "/" + variant;
