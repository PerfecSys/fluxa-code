// Word counts: the status bar's for Markdown files, and the plugins' editors.

const WORD = /[0-9A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’-][0-9A-Za-zÀ-ÖØ-öø-ÿ]+)*/g;

export function countWords(text) {
  return (text.match(WORD) ?? []).length;
}

// Words of a Markdown file, without its markup (footnotes, images, links, ::: blocks,
// the ends of spans: ]{.amarelo}, ]{.amarelo nota="…"} and ]{fonte="Caveat"} — the color,
// the comment and the font aren't words of the text).
const MARKUP = /^\[\^[^\]]+\]:|\[\^[^\]]+\]|!\[[^\]]*\]\([^)]*\)|\]\([^)]*\)|\]\{(?:\.[a-z]+(?:[ \t]+nota="(?:[^"\\\n]|\\.)*")?|fonte="[^"{}\n]+")\}|^:::.*$|\\newpage/gm;

export function markdownWords(text) {
  return countWords((text ?? "").replace(MARKUP, " "));
}
