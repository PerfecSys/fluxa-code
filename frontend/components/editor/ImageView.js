// An image of the project, where a text file would be: fit to the pane or at a chosen zoom
// (the buttons, Ctrl + wheel, a click toggles fit / 100%), on a checkerboard so a transparent
// PNG shows its edges — with its pixels and weight in the bar at the bottom.

import { h, useState, useEffect, useRef, useI18n } from "/dist/fluxaway.js";

const ZOOMS = [0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8];

const formatBytes = (n) => (n < 1024 ? `${n} B` : n < 1024 * 1024 ? `${(n / 1024).toFixed(n < 10240 ? 1 : 0)} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);

// path: the file in the project; version: changes when the file changed on disk (reloads it)
export function ImageView({ path, version = 0 }) {
  const { t } = useI18n();
  const [zoom, setZoom] = useState("fit"); // "fit" | a factor
  const [info, setInfo] = useState(null); // { width, height, bytes } | null (loading) | false (failed)
  const [fitScale, setFitScale] = useState(1);
  const boxRef = useRef(null);
  const url = `/api/fs/raw?path=${encodeURIComponent(path)}&v=${version}`;

  // the weight comes from the response's headers; the pixels from the image once it loads
  useEffect(() => {
    setInfo(null);
    let cancelled = false;
    fetch(url, { method: "HEAD" }).then((res) => {
      if (cancelled) return;
      const bytes = Number(res.headers.get("content-length")) || 0;
      setInfo((cur) => (cur === false ? false : { ...(cur ?? {}), bytes }));
    }).catch(() => {});
    return () => { cancelled = true; };
  }, [url]);

  // the scale that fits the pane, kept up to date with the pane's size
  useEffect(() => {
    const box = boxRef.current;
    if (!box || !info?.width) return;
    const measure = () => {
      const w = box.clientWidth - 32;
      const hgt = box.clientHeight - 32;
      setFitScale(Math.min(1, w / info.width, hgt / info.height) || 1);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(box);
    return () => observer.disconnect();
  }, [info?.width, info?.height]);

  const scale = zoom === "fit" ? fitScale : zoom;
  const step = (dir) => {
    const current = scale;
    const next = dir > 0 ? ZOOMS.find((z) => z > current + 0.001) : [...ZOOMS].reverse().find((z) => z < current - 0.001);
    if (next) setZoom(next);
  };
  const onWheel = (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    step(e.deltaY < 0 ? 1 : -1);
  };

  return h("div", { className: "ce-image" },
    h("div", { ref: boxRef, className: "ce-image-box", onWheel, onClick: () => setZoom((z) => (z === "fit" ? 1 : "fit")) },
      info === false
        ? h("p", { className: "ce-image-failed" }, t("editor.image.failed"))
        : h("img", {
          src: url, alt: path, draggable: false,
          className: `ce-image-img${zoom === "fit" ? " is-fit" : ""}`,
          style: info?.width ? { width: `${Math.round(info.width * scale)}px`, height: `${Math.round(info.height * scale)}px` } : undefined,
          onLoad: (e) => setInfo((cur) => ({ ...(cur || {}), width: e.target.naturalWidth, height: e.target.naturalHeight })),
          onError: () => setInfo(false),
        }),
    ),
    h("div", { className: "ce-image-bar" },
      h("span", null, info?.width ? `${info.width} × ${info.height} px` : "…"),
      h("span", null, info?.bytes ? formatBytes(info.bytes) : ""),
      h("span", { className: "ce-image-zoom" },
        h("button", { type: "button", title: t("editor.image.zoomOut"), onClick: () => step(-1) }, h("i", { className: "bi bi-zoom-out" })),
        h("button", { type: "button", className: "ce-image-pct", title: t("editor.image.fit"), onClick: () => setZoom((z) => (z === "fit" ? 1 : "fit")) },
          `${Math.round(scale * 100)}%`, zoom === "fit" ? ` · ${t("editor.image.fitShort")}` : ""),
        h("button", { type: "button", title: t("editor.image.zoomIn"), onClick: () => step(1) }, h("i", { className: "bi bi-zoom-in" })),
      ),
    ),
  );
}
