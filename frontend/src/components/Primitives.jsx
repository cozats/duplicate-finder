import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Keyboard, Monitor, Moon, Plus, Sun, X } from "lucide-react";
import { native } from "../api";

export function IconButton({ label, children, className = "", ...props }) {
  return (
    <button type="button" className={"icon-btn " + className}
      title={label} aria-label={label} {...props}>
      {children}
    </button>
  );
}

export function Dialog({ title, children, className = "", onClose, ...props }) {
  const ref = useRef(null);
  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog.querySelector("[data-initial]")?.setAttribute("autofocus", "");
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog ref={ref} aria-labelledby="modal-heading" closedby="any"
      className={className} onClose={event => {
        // React StrictMode performs a setup/cleanup cycle before the real mount.
        if (!event.currentTarget.open) onClose();
      }} {...props}>
      <div className="dialog-heading">
        <h1 id="modal-heading">{title}</h1>
        <form method="dialog">
          <IconButton label="Close" type="submit"><X /></IconButton>
        </form>
      </div>
      {children}
    </dialog>
  );
}

export function Confirmation({ title, children, action, onConfirm, onClose }) {
  return (
    <Dialog title={title} onClose={onClose}>
      {children}
      <div className="dialog-actions">
        <form method="dialog"><button className="btn" data-initial>Cancel</button></form>
        <button className="btn primary" onClick={onConfirm}>{action}</button>
      </div>
    </Dialog>
  );
}

function Appearance() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme || "system");
  const [system, setSystem] = useState(() => matchMedia("(prefers-color-scheme: dark)").matches);
  useEffect(() => {
    const query = matchMedia("(prefers-color-scheme: dark)");
    const change = () => setSystem(query.matches);
    const sync = event => {
      if (event.key === "finder-theme") setTheme(event.newValue === "light" || event.newValue === "dark" ? event.newValue : "system");
    };
    query.addEventListener("change", change);
    window.addEventListener("storage", sync);
    return () => {
      query.removeEventListener("change", change);
      window.removeEventListener("storage", sync);
    };
  }, []);
  useLayoutEffect(() => {
    const root = document.documentElement;
    root.dataset.system = system ? "dark" : "light";
    if (theme === "system") delete root.dataset.theme;
    else root.dataset.theme = theme;
    document.querySelector('meta[name="color-scheme"]').content = theme === "system" ? "light dark" : theme;
  }, [theme, system]);

  function choose(next) {
    setTheme(next);
    if (native) {
      native.postMessage(next).catch(() => {});
      return;
    }
    try {
      if (next === "system") localStorage.removeItem("finder-theme");
      else localStorage.setItem("finder-theme", next);
    } catch { /* Per-session switching still works without storage. */ }
  }

  return (
    <fieldset className="appearance">
      <legend className="sr">Appearance</legend>
      {[["light", Sun, "Light"], ["dark", Moon, "Dark"], ["system", Monitor, "System (" + (system ? "dark" : "light") + ")"]]
        .map(([value, Icon, label]) => (
          <label key={value} title={label} className={theme === value ? "current" : ""} htmlFor={"theme-" + value}>
            <input id={"theme-" + value} className="sr" type="radio" name="theme" value={value}
              checked={theme === value} onChange={() => choose(value)} />
            <Icon aria-hidden="true" />
            <span className="sr">{label}</span>
          </label>
        ))}
    </fieldset>
  );
}

export function Header({ onNew, onHelp }) {
  return (
    <header className="site-header">
      <a className="skip-link" href="#content">Skip to content</a>
      <div className="brand"><img alt="" width="34" height="34" src="./mark.svg" />Duplicate Finder</div>
      <div className="header-controls">
        {onNew && <button className="btn small new-scan" aria-label="New scan" title="New scan" onClick={onNew}><Plus />New scan</button>}
        <IconButton label="Keyboard shortcuts" onClick={onHelp}><Keyboard /></IconButton>
        <span className="divider" />
        <Appearance />
      </div>
    </header>
  );
}

export function Shortcuts({ onClose }) {
  const mod = navigator.platform.startsWith("Mac") ? "⌘" : "Ctrl";
  const items = [
    ["Start a scan", mod, "Enter"],
    ["Previous or next group", "←", "→"],
    ["Navigate the group list", "↑", "↓"],
    ["Change the keeper with a copy selected", "↑", "↓"],
    ["Open a focused preview", "Space"],
    ["Compare copies in full preview", "←", "→"],
    ["Close a dialog or preview", "Esc"],
    ["Keyboard shortcuts", mod, "/"],
  ];
  return (
    <Dialog title="Keyboard shortcuts" onClose={onClose}>
      <dl className="shortcuts">
        {items.map(([action, ...keys]) => (
          <div key={action}><dt>{action}</dt><dd>{keys.map(key => <kbd key={key}>{key}</kbd>)}</dd></div>
        ))}
      </dl>
    </Dialog>
  );
}
