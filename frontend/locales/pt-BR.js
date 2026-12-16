// The editor's texts in Brazilian Portuguese — the source language. One file per area
// in pt-BR/; en.js mirrors them key by key.

import app from "./pt-BR/app.js";
import settings from "./pt-BR/settings.js";
import assistant from "./pt-BR/assistant.js";
import terminal from "./pt-BR/terminal.js";
import search from "./pt-BR/search.js";
import git from "./pt-BR/git.js";
import layout from "./pt-BR/layout.js";
import common from "./pt-BR/common.js";
import files from "./pt-BR/files.js";
import editor from "./pt-BR/editor.js";

export default {
  ...app,
  ...settings,
  ...assistant,
  ...terminal,
  ...search,
  ...git,
  ...layout,
  ...common,
  ...files,
  ...editor,
};
