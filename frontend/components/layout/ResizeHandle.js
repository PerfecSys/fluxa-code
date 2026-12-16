import { h } from "/dist/fluxaway.js";

// A thin draggable divider. axis "x" → drag horizontally (resize width),
// axis "y" → drag vertically (resize height). Reports the incremental pointer
// delta since the last move, so the parent just adds it to the current size.
export function ResizeHandle({ axis, onDelta, className = "" }) {
  const onMouseDown = (e) => {
    e.preventDefault();
    let last = axis === "x" ? e.clientX : e.clientY;

    const onMove = (ev) => {
      const cur = axis === "x" ? ev.clientX : ev.clientY;
      if (cur !== last) { onDelta(cur - last); last = cur; }
    };
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      // Let CodeMirror / xterm (which listen for window resize) re-measure to
      // the new panel size once the drag settles.
      window.dispatchEvent(new Event("resize"));
    };

    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    document.body.style.cursor = axis === "x" ? "col-resize" : "row-resize";
    document.body.style.userSelect = "none";
  };

  return h("div", {
    className: `ce-resize ce-resize-${axis} ${className}`,
    onMouseDown,
    role: "separator",
    ariaOrientation: axis === "x" ? "vertical" : "horizontal",
  });
}
