// Run before styles, even when the OS and the saved preference differ.
document.documentElement.dataset.system = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
try {
  const scheme = window.finderTheme || localStorage.getItem("finder-theme");
  if (scheme === "light" || scheme === "dark") {
    document.documentElement.dataset.theme = scheme;
    document.querySelector('meta[name="color-scheme"]').content = scheme;
  }
} catch {
  // A browser that blocks local storage can still follow the OS.
}
