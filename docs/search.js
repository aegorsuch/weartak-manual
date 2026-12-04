(() => {
  const input = document.getElementById("search");
  const results = document.getElementById("search-results");
  const pages = window.manualSearchIndex;
  const base = document.body.dataset.base;

  input.addEventListener("input", () => {
    const terms = input.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    results.replaceChildren();
    if (!terms.length) return;
    const matches = pages.filter(page => {
      const content = (page.title + " " + page.text).toLocaleLowerCase();
      return terms.every(term => content.includes(term));
    });
    const summary = document.createElement("strong");
    summary.textContent = matches.length ? `${matches.length} matching pages` : "No matching pages";
    results.append(summary);
    const list = document.createElement("ul");
    for (const page of matches.slice(0, 15)) {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = base + (page.id === "454033873" ? "index.html" : `pages/${page.id}.html`);
      link.textContent = page.title;
      item.append(link);
      list.append(item);
    }
    results.append(list);
  });
})();
