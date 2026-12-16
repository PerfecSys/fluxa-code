// FluxaWay's ContextMenu, kept on screen — it opens exactly where it's told; this one goes
// below the click, else above it, else as close to it as the window allows — with each
// item's shortcut on the right (menuLabel). The code editor's menu, the Bancos grid's and
// the spell checker's.

import { h, useState, useEffect, useRef } from "/dist/fluxaway.js";
import { ContextMenu } from "/dist/fluxaway-components.js";

export const menuLabel = (text, hint) => h("span", { className: "ce-menu-label" },
  h("span", null, text),
  hint && h("kbd", { key: "hint", className: "ce-menu-key" }, hint));

export const menuIcon = (name) => name && h("i", { className: `bi bi-${name}` });

// at: { x, y } — where the click was — or null (closed).
export function FitMenu({ at, items, onClose, ariaLabel }) {
  const box = useRef(null);
  const [pos, setPos] = useState(null);

  useEffect(() => { setPos(at ? { x: at.x, y: at.y } : null); }, [at?.x, at?.y]);
  useEffect(() => {
    // offset sizes: the menu opens with a scale animation, which shrinks its client rect
    const el = at && pos && box.current?.firstElementChild;
    if (!el) return;
    const room = window.innerHeight - 8;
    const x = Math.max(8, Math.min(at.x, window.innerWidth - el.offsetWidth - 8));
    const y = at.y + el.offsetHeight <= room ? at.y
      : at.y - el.offsetHeight >= 8 ? at.y - el.offsetHeight
        : Math.max(8, room - el.offsetHeight);
    if (x !== pos.x || y !== pos.y) setPos({ x, y });
  }, [at?.x, at?.y, pos?.x, pos?.y, items.length]); // items that arrive later make it taller

  return h("div", { ref: box, className: "ce-fit-box" },
    at && h(ContextMenu, {
      key: "menu", open: true, x: pos?.x ?? at.x, y: pos?.y ?? at.y, onClose, ariaLabel,
      className: "ce-fit-menu", items,
    }));
}
