"""The assistants' messages (components/assistant/markdown.js), rendered the way the panels
show them: a text that grows while the model writes, drawn again at every piece."""

# Renders `text` as a message that arrives `step` characters at a time and answers what the
# page shows at the end: the cells of every table row, and the text of every `code`.
STREAM = """async ([text, step]) => {
  const fw = await import('/dist/fluxaway.js');
  const { renderMarkdown } = await import('/components/assistant/markdown.js');
  const box = document.createElement('div');
  document.body.append(box);
  let grow;
  fw.render(() => {
    const [shown, set] = fw.useState('');
    grow = set;
    return fw.h('div', null, renderMarkdown(shown));
  }, box);
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  await wait(50);
  for (let n = step; n < text.length + step; n += step) { grow(text.slice(0, n)); await wait(5); }
  await wait(100);
  const shown = {
    rows: [...box.querySelectorAll('tr')].map((row) => [...row.cells].map((cell) => cell.textContent)),
    aligned: [...box.querySelectorAll('td')].map((cell) => cell.style.textAlign),
    code: [...box.querySelectorAll('code')].map((code) => code.textContent),
    blocks: [...box.querySelectorAll('.ce-md-code-body')].map((code) => code.textContent),
    text: box.innerText,
  };
  fw.unmount(box);
  box.remove();
  return shown;
}"""


def test_a_table_arrives_as_rows_and_cells(page):
    text = ("Os clientes:\n"
            "| Nome | CPF | Limite |\n"
            "|---|:---:|---:|\n"
            "| Marina A. | `***.***.***-12` | 18.500,00 |\n"
            "| Otávio N. | `***.***.***-45` | 15.200,00 |\n"
            "| a \\| b | `x | y` |\n"
            "\n"
            "Fim.")
    shown = page.evaluate(STREAM, [text, 7])
    assert shown["rows"] == [
        ["Nome", "CPF", "Limite"],
        ["Marina A.", "***.***.***-12", "18.500,00"],  # what a masked view answers stays as it came
        ["Otávio N.", "***.***.***-45", "15.200,00"],
        ["a | b", "x | y", ""],  # a pipe of the cell's own; a short row has its empty cell
    ]
    assert shown["aligned"][:3] == ["", "center", "right"]
    assert shown["text"].startswith("Os clientes:") and shown["text"].rstrip().endswith("Fim.")
    assert "|" not in shown["text"].replace("a | b", "").replace("x | y", "")  # no row left as typed


def test_a_header_with_no_row_of_dashes_is_only_text(page):
    shown = page.evaluate(STREAM, ["a | b\nc | d", 3])
    assert shown["rows"] == [] and "a | b" in shown["text"] and "c | d" in shown["text"]


def test_the_lines_of_a_paragraph_keep_their_code_while_the_message_grows(page):
    # the same column in every line: what a list of values looks like
    text = "- nada\n\numa `a1` vez\numa `b2` vez\numa `c3` vez"
    shown = page.evaluate(STREAM, [text, 4])
    assert shown["code"] == ["a1", "b2", "c3"]


def test_the_code_of_a_list_item_is_a_code_block(page):
    # as the models write it: the fence indented under its item
    text = "- Rode você mesmo:\n\n  ```sql\n  SELECT COUNT(*)\n    FROM funcionarios;\n  ```\n\n- Ou peça ao administrador."
    shown = page.evaluate(STREAM, [text, 5])
    assert shown["blocks"] == ["SELECT COUNT(*)\n  FROM funcionarios;"]  # its own indentation stays, the item's goes
    assert "```" not in shown["text"]
