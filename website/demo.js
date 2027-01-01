// A small copy of ValidFlow's preview: nothing here touches a real file.
const FILES = [
  ["Hotel invoice.pdf", "document"], ["Hosting invoice May.pdf", "document"], ["invoice-scan.jpg", "image"],
  ["Screenshot login page.png", "image"], ["editor-setup-4.1.exe", "installer"], ["Boarding pass.pdf", "document"], ["Recipe.docx", "document"],
];
const $ = (id) => document.getElementById(id);
const year = String(new Date().getFullYear());
let moved = [];
let last = [];

const el = (tag, text, cls) => Object.assign(document.createElement(tag), { textContent: text, className: cls ?? "" });

function draw() {
  const word = $("word").value.trim().toLowerCase();
  const kind = $("kind").value;
  const dest = $("dest").value;
  const place = dest === "bin" ? "Bin" : dest.replace("{year}", year).replaceAll("/", " / ");
  const hits = FILES.filter(([name, type]) => !moved.some((m) => m.name === name) && (word || kind) && name.toLowerCase().includes(word) && (!kind || type === kind));

  $("files").replaceChildren(...FILES.map(([name]) => {
    const row = el("li", "");
    const gone = moved.find((m) => m.name === name);
    const hit = hits.some(([n]) => n === name);
    row.className = gone ? "hit done" : hit ? "hit" : "";
    row.append(el("span", name, "f"));
    const to = el("span", "", "to");
    if (gone) to.append("Now in ", el("span", gone.place, "away"));
    else if (hit) to.append("→ ", el("span", place));
    else to.textContent = "Stays in Downloads";
    row.append(to);
    return row;
  }));
  $("count").textContent = !word && !kind ? "Add a word or a kind of file" : hits.length === 0 ? "No files match" : `${hits.length} ${hits.length === 1 ? "file matches" : "files match"}. Nothing has moved yet.`;
  $("go").disabled = hits.length === 0;
  $("undo").disabled = last.length === 0;
  return { hits, place };
}

$("rule").addEventListener("input", draw);
$("rule").addEventListener("submit", (event) => event.preventDefault());
$("go").addEventListener("click", () => {
  const { hits, place } = draw();
  last = hits.map(([name]) => name);
  moved.push(...last.map((name) => ({ name, place })));
  draw();
  $("count").textContent = `Moved ${last.length} ${last.length === 1 ? "file" : "files"}. Changed your mind? Undo.`;
  $("undo").focus();
});
$("undo").addEventListener("click", () => {
  moved = moved.filter((m) => !last.includes(m.name));
  const n = last.length;
  last = [];
  draw();
  $("count").textContent = `Put ${n} ${n === 1 ? "file" : "files"} back where ${n === 1 ? "it was" : "they were"}.`;
  ($("go").disabled ? $("word") : $("go")).focus();
});
draw();
