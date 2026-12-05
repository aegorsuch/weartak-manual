const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

function createElement() {
  return {
    children: [],
    textContent: "",
    append(child) {
      this.children.push(child);
    },
    replaceChildren() {
      this.children = [];
    }
  };
}

function createSearch(pages) {
  const input = { value: "", listener: null };
  input.addEventListener = (event, listener) => {
    assert.equal(event, "input");
    input.listener = listener;
  };
  const results = createElement();
  const elements = { search: input, "search-results": results };
  const context = {
    document: {
      body: { dataset: { base: "../" } },
      getElementById: id => elements[id],
      createElement
    },
    window: { manualSearchIndex: pages }
  };
  vm.runInNewContext(fs.readFileSync("site-template/search.js", "utf8"), context);
  return { input, results };
}

const pages = [
  { id: "0", title: "Sniper Observer Plugin", text: "Server notes" },
  { id: "1", title: "Setup", text: "Configure your server" },
  { id: "2", title: "Server Setup", text: "Connection instructions" },
  ...Array.from({ length: 15 }, (_, index) => ({
    id: String(index + 3),
    title: `Workflow ${index + 1}`,
    text: "Server workflow"
  }))
];

const { input, results } = createSearch(pages);
input.value = "server";
input.listener();
assert.equal(results.children[0].textContent, "Showing 15 of 18 matching pages");
assert.equal(results.children[1].children.length, 15);
assert.equal(results.children[1].children[0].children[0].textContent, "Server Setup");
assert.equal(results.children[1].children[0].children[0].href, "../pages/2.html");
assert.notEqual(results.children[1].children[0].children[0].textContent, "Sniper Observer Plugin");

input.value = "not-a-page";
input.listener();
assert.equal(results.children[0].textContent, "0 matching pages");
assert.equal(results.children[1].textContent, "Try another word or phrase.");

input.value = "";
input.listener();
assert.deepEqual(results.children, []);

console.log("Search ranking, result limit, empty state, and clearing passed.");
