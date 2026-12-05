(() => {
  const input = document.getElementById("search");
  const results = document.getElementById("search-results");
  const pages = window.manualSearchIndex;
  const base = document.body.dataset.base;
  const maxResults = 15;

  input.addEventListener("input", () => {
    const terms = input.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    results.replaceChildren();
    if (!terms.length) return;

    const query = terms.join(" ");
    const matches = pages.flatMap((page, index) => {
      const title = page.title.toLocaleLowerCase();
      const titleWords = title.split(/[^\p{L}\p{N}]+/u);
      const content = title + " " + page.text.toLocaleLowerCase();
      if (!terms.every(term => content.includes(term))) return [];

      const score = terms.reduce((total, term) => {
        return total + (titleWords.some(word => word.startsWith(term)) ? 10 : 0);
      }, title.includes(query) ? terms.length * 20 : 0);
      return [{ page, index, score }];
    }).sort((a, b) => b.score - a.score || a.index - b.index);

    const visibleMatches = matches.slice(0, maxResults);
    const summary = document.createElement("strong");
    summary.textContent = matches.length > visibleMatches.length
      ? `Showing ${visibleMatches.length} of ${matches.length} matching pages`
      : `${matches.length} matching ${matches.length === 1 ? "page" : "pages"}`;
    results.append(summary);

    if (!matches.length) {
      const empty = document.createElement("p");
      empty.textContent = "Try another word or phrase.";
      results.append(empty);
      return;
    }

    const list = document.createElement("ul");
    for (const { page } of visibleMatches) {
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
