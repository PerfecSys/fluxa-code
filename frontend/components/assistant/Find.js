// Find in the conversation (Ctrl+F in the panel). The matches are lit with the CSS Custom
// Highlight API — the messages stay as they were rendered — and walked from the newest:
// Enter goes up to an older one, Shift+Enter down. "My prompts" looks only in what the
// user wrote; with nothing typed, it walks the prompts themselves. Case and accents
// don't matter (revisao finds revisão).

import { h, useState, useEffect, useRef, useI18n } from "/dist/fluxaway.js";
import { IconButton } from "/dist/fluxaway-components.js";

const HIGHLIGHTS = globalThis.CSS?.highlights ?? null;
const fold = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

// A message's text, folded, with the text node and offset each folded character came from
function indexed(block) {
  const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
  let text = "";
  const at = [];
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const value = node.nodeValue;
    for (let i = 0; i < value.length; i++) {
      for (const c of fold(value[i])) {
        text += c;
        at.push([node, i]);
      }
    }
  }
  return { text, at };
}

function search(list, needle, mine) {
  const blocks = list.querySelectorAll(mine ? ".ce-agent-user-text" : ".ce-agent-user-text, .ce-agent-text");
  const found = [];
  for (const block of blocks) {
    if (!needle) { // my prompts, nothing typed: each one whole
      const range = document.createRange();
      range.selectNodeContents(block);
      found.push({ range, block });
      continue;
    }
    const { text, at } = indexed(block);
    for (let i = text.indexOf(needle); i >= 0; i = text.indexOf(needle, i + needle.length)) {
      const range = document.createRange();
      range.setStart(...at[i]);
      const [node, offset] = at[i + needle.length - 1];
      range.setEnd(node, offset + 1);
      found.push({ range, block });
    }
  }
  return found;
}

// target: a prompt to start at (one picked in the earlier conversations' search)
export function FindBar({ list, items, query, mine, onQuery, onMine, onClose, target, onTarget, focusTick }) {
  const { t } = useI18n();
  const input = useRef(null);
  const [matches, setMatches] = useState([]);
  const [current, setCurrent] = useState(-1);
  const jump = useRef(true); // scroll to the match on screen (not when the conversation only grew)

  useEffect(() => { input.current?.focus(); input.current?.select(); }, [focusTick]);
  useEffect(() => { jump.current = true; }, [query, mine, target]);

  useEffect(() => {
    const timer = setTimeout(() => { // a streaming answer changes items often
      if (!list.current) return;
      const needle = fold(query.trim());
      const found = needle || mine ? search(list.current, needle, mine) : [];
      let at = jump.current || current < 0 || current >= found.length ? found.length - 1 : current;
      if (target && found.length) {
        const head = target.trim().slice(0, 200);
        const k = found.findIndex((m) => m.block.textContent.trim().startsWith(head));
        if (k >= 0) at = k;
        onTarget();
      }
      setMatches(found);
      setCurrent(at);
    }, 120);
    return () => clearTimeout(timer);
  }, [query, mine, items, target]);

  useEffect(() => {
    const on = matches[current];
    if (HIGHLIGHTS) {
      if (query.trim()) HIGHLIGHTS.set("ce-find", new Highlight(...matches.map((m) => m.range)));
      else HIGHLIGHTS.delete("ce-find");
      if (on) HIGHLIGHTS.set("ce-find-current", new Highlight(on.range));
      else HIGHLIGHTS.delete("ce-find-current");
    }
    if (on && jump.current) {
      jump.current = false;
      (on.range.startContainer.parentElement ?? on.block).scrollIntoView({ block: "center" });
    }
  }, [matches, current]);
  useEffect(() => () => { HIGHLIGHTS?.delete("ce-find"); HIGHLIGHTS?.delete("ce-find-current"); }, []);

  const go = (step) => {
    if (!matches.length) return;
    jump.current = true;
    setCurrent((c) => (c + step + matches.length) % matches.length);
  };
  const onEnter = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      go(e.shiftKey ? 1 : -1);
    }
  };

  const status = matches.length ? t("assistant.findCount", { current: current + 1, total: matches.length })
    : query.trim() || mine ? t("assistant.findNone") : "";
  return h("div", {
    className: "ce-agent-find",
    onKeyDown: (e) => { if (e.key === "Escape") { e.preventDefault(); onClose(); } }, // from any of its controls
  },
    h("input", {
      ref: input, className: "ce-search-input", type: "text", spellcheck: "false", value: query,
      placeholder: t(mine ? "assistant.findMinePlaceholder" : "assistant.findPlaceholder"),
      onInput: (e) => onQuery(e.target.value), onKeyDown: onEnter,
    }),
    h("span", { className: "ce-agent-find-count" }, status),
    h("button", {
      type: "button", className: `ce-search-toggle${mine ? " ce-search-toggle-on" : ""}`,
      title: t("assistant.findMine"), ariaPressed: mine ? "true" : "false", onClick: () => onMine(!mine),
    }, h("i", { className: "bi bi-person" })),
    h(IconButton, { label: t("assistant.findOlder"), variant: "text", disabled: !matches.length, onClick: () => go(-1) },
      h("i", { className: "bi bi-chevron-up" })),
    h(IconButton, { label: t("assistant.findNewer"), variant: "text", disabled: !matches.length, onClick: () => go(1) },
      h("i", { className: "bi bi-chevron-down" })),
    h(IconButton, { label: t("assistant.findClose"), variant: "text", onClick: onClose },
      h("i", { className: "bi bi-x-lg" })));
}
