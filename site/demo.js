{
  const $ = (id) => document.getElementById(id);
  const el = (tag, props = {}, ...kids) => {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...kids);
    return node;
  };
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const narrow = matchMedia("(max-width: 700px)");
  let run, frame, active;

  // The recorded answers use only paragraphs, lists, bold text and [n] markers.
  function inline(text) {
    return text.split(/(\*\*[^*]+\*\*|\s?\[\d+\])/).filter(Boolean).map((part) => {
      if (part.startsWith("**") && part.endsWith("**")) return el("strong", { textContent: part.slice(2, -2) });
      const source = run.sources.find((s) => part.trim() === `[${s.marker}]`);
      if (!source) return part;
      const button = el("button", { type: "button", className: "cite", textContent: source.marker });
      button.dataset.marker = source.marker;
      button.setAttribute("aria-label", `Source ${source.marker}: ${source.title}`);
      button.setAttribute("aria-pressed", String(active === source));
      button.onclick = () => open(source, true);
      return button;
    });
  }
  function draw(text) {
    const out = [];
    let list = null;
    for (const line of text.split("\n")) {
      const item = line.match(/^(\d+\.|-)\s+(.*)/);
      if (item) {
        if (!list) out.push((list = el(item[1] === "-" ? "ul" : "ol")));
        list.append(el("li", {}, ...inline(item[2])));
      } else if (line.trim()) {
        list = null;
        out.push(el("p", {}, ...inline(line)));
      }
    }
    $("answer").replaceChildren(...out);
  }

  function open(source, chosen) {
    active = source;
    for (const b of document.querySelectorAll(".cite")) b.setAttribute("aria-pressed", String(b.dataset.marker === String(source?.marker)));
    if (!source) {
      $("head").replaceChildren(el("h2", { textContent: "Source" }));
      $("page").replaceChildren(el("p", { textContent: run.found ? "Select a pink number, and its page opens here." : "Nothing in the documents answers this, so there is no source to show." }));
      return;
    }
    const isPdf = Boolean(source.image);
    $("head").replaceChildren(el("span", { textContent: source.marker }), el("h2", { textContent: source.title }), ...(isPdf ? [el("small", { textContent: `Page ${source.page}` })] : []));
    if (isPdf) {
      $("page").replaceChildren(el("img", { src: `pages/${source.image}`, alt: `Page ${source.page} of ${source.title}. Highlighted: ${source.quote}` }));
      $("page").scrollTop = 0;
    } else {
      const text = RECORDING.docs[source.title];
      const at = text.indexOf(source.quote);
      const mark = el("mark", { textContent: source.quote });
      $("page").replaceChildren(el("pre", {}, text.slice(0, at), mark, text.slice(at + source.quote.length)));
      $("page").scrollTop = mark.offsetTop - $("page").offsetTop - 24;
    }
    if (chosen && narrow.matches) $("source").scrollIntoView({ behavior: still.matches ? "auto" : "smooth" });
  }

  function finish() {
    draw(run.answer);
    $("time").textContent = `${run.found ? "Answered" : "Refused"} in ${(run.ms / 1000).toFixed(1)} s`;
  }
  function show(next, play) {
    cancelAnimationFrame(frame);
    run = next;
    $("question").textContent = run.question;
    [...$("questions").children].forEach((b, i) => b.setAttribute("aria-pressed", String(RECORDING.runs[i] === run)));
    open(null);
    if (!play || still.matches) return finish();
    $("answer").replaceChildren();
    $("time").textContent = "Searching the documents…";
    const start = performance.now();
    let shown = 0;
    frame = requestAnimationFrame(function tick(now) {
      const at = now - start;
      if (at >= run.ms) return finish();
      const length = run.steps.findLast(([ms]) => ms <= at)?.[1] ?? 0;
      if (length !== shown) {
        shown = length;
        $("time").textContent = "Writing…";
        draw(run.answer.slice(0, length));
      }
      frame = requestAnimationFrame(tick);
    });
  }

  $("questions").replaceChildren(...RECORDING.runs.map((r) => el("button", { type: "button", textContent: r.question, onclick: () => show(r, true) })));
  $("replay").onclick = () => show(run, true);
  show(RECORDING.runs[0], false);
  open(run.sources[0]);
}
