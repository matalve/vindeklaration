// Search runs entirely in the browser against one gzipped index. No requests
// leave this site once the page has loaded, and there is nothing to log.
//
// Column order matches build_index() in src/site.py. Change one, change both.
var COL = {
  NR: 0, NAME: 1, PRODUCER: 2, VINTAGE: 3, PRICE: 4, STATE: 5, COUNT: 6,
  COUNTRY: 7, CATEGORY: 8, ASSORTMENT: 9, GRAPES: 10, PAIRINGS: 11,
  ADDITIVES: 12, STOCK: 13, URL: 14, STORES: 15
};

function normalise(text) {
  return text.toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "");
}

// The substances a row declares, named. The index stores them as ids into a
// shared vocabulary, because one index file serves both languages; the page
// supplies the display names for its own language.
function additiveList(row) {
  var data = window.SITE._data, names = window.SITE.additiveNames;
  if (!data || !names) return "";
  return row[COL.ADDITIVES]
    .map(function (i) {
      var id = data.vocab.additive[i];
      return names[id] || id;
    })
    .filter(Boolean)
    .join(", ");
}

// A result row says the declaration state in words and never shows a bottle
// photograph: legal-notes §2j condition 8 keeps images off every ranked or
// filtered surface, and a row of them would also read as a shelf.
//
// It names the substances rather than only counting them. "Deklarerar 1" is a
// number the reader then has to open the wine to understand, which is exactly
// the opening-wines-one-at-a-time the site exists to remove — the built list
// pages have named them since they were written, and this is the same rule
// arriving in the two places that render rows in the browser.
function stateLabel(row) {
  if (row[COL.STATE] === "d") {
    if (row[COL.COUNT] === 0) return window.SITE.stateDeclaredZero;
    var named = additiveList(row);
    return window.SITE.stateDeclared + " " + row[COL.COUNT] +
      (named ? ": " + named : "");
  }
  if (row[COL.STATE] === "p") return window.SITE.statePartial;
  return window.SITE.stateSilent;
}

// onError is called when the index cannot be fetched or read — a shop's
// signal drops, or a 404 between deploys. Until 2026-12 nothing handled it:
// the status stayed at "…" and, with _loading never reset, no keystroke could
// try again. Only the fetch and the parse are caught. An error in the page's
// own onReady is a bug, and must not be reported to the reader as the network.
function loadIndex(onReady, onProgress, onError) {
  if (window.SITE._data) {
    onReady(window.SITE._data);
    return;
  }
  if (window.SITE._loading) return;
  window.SITE._loading = true;
  if (onProgress) onProgress();
  fetch(window.SITE.index)
    .then(function (r) {
      if (!r.ok) throw new Error("index answered " + r.status);
      return r.json();
    })
    .then(function (payload) {
      payload.wines.forEach(function (row) {
        row._n = normalise(row[COL.NAME]);
        row._p = normalise(row[COL.PRODUCER]);
      });
      window.SITE._data = payload;
      window.SITE._loading = false;
      return payload;
    })
    .then(onReady, function () {
      // Free the latch, so the next attempt actually fetches.
      window.SITE._loading = false;
      if (onError) onError();
    });
}

(function () {
  // Whichever field this page has — the header's on every page, and it is the
  // only one now that the front page's own box is gone. All three parts have to
  // be present: /hitta loads this script and has the header field but no
  // results list, and binding there would throw on the first keystroke.
  var input = document.querySelector("[data-search]");
  var list = document.getElementById("results");
  var hint = document.getElementById("hint");
  if (!input || !list || !hint) return;

  // The count and "no matches" are written here, so a screen reader should
  // hear them change. Set here as well as in the template, so it holds
  // whichever template the hint comes from.
  if (!hint.hasAttribute("aria-live")) hint.setAttribute("aria-live", "polite");

  // Fifty at a time. The cap keeps a two-letter query from building thousands
  // of rows on a phone; the button is what makes the rest reachable at all.
  var PAGE = 50;
  var limit = PAGE;
  var hits = [];
  var more = document.createElement("button");
  more.type = "button";
  more.className = "more-results";
  more.hidden = true;
  list.parentNode.insertBefore(more, list.nextSibling);
  more.addEventListener("click", function () {
    limit += PAGE;
    render(hits);
  });

  function render(all) {
    var rows = all.slice(0, limit);
    var total = all.length;
    list.innerHTML = "";
    more.hidden = rows.length >= total;
    if (!more.hidden) {
      more.textContent = window.SITE.showMore
        .replace("{n}", Math.min(PAGE, total - rows.length));
    }
    if (!rows.length) {
      hint.textContent = window.SITE.noResults;
      return;
    }
    hint.textContent =
      rows.length < total
        ? window.SITE.showing + " " + rows.length + " " + window.SITE.of +
          " " + total + " " + window.SITE.resultsCount
        : total + " " + window.SITE.resultsCount;
    var frag = document.createDocumentFragment();
    rows.forEach(function (row) {
      var li = document.createElement("li");
      var a = document.createElement("a");
      a.href = "/" + row[COL.URL] + "/";
      a.textContent = row[COL.NAME] + (row[COL.VINTAGE] ? " " + row[COL.VINTAGE] : "");
      var meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = [
        row[COL.PRODUCER],
        window.SITE._data.vocab.country[row[COL.COUNTRY]],
        row[COL.PRICE] ? Math.round(row[COL.PRICE]) + " kr" : ""
      ].filter(Boolean).join(" · ");
      var state = document.createElement("span");
      state.className = "state state-" + row[COL.STATE];
      state.textContent = stateLabel(row);
      li.appendChild(a);
      li.appendChild(meta);
      li.appendChild(state);
      frag.appendChild(li);
    });
    list.appendChild(frag);
  }

  function search(query) {
    var data = window.SITE._data;
    if (!data) return;
    var q = normalise(query.trim());
    if (q.length < 2) {
      hits = [];
      list.innerHTML = "";
      more.hidden = true;
      hint.textContent = window.SITE.hint;
      return;
    }
    // A bare number is almost always an article number off a shelf label.
    var byNumber = /^\d+$/.test(q);
    hits = [];
    limit = PAGE;
    for (var i = 0; i < data.wines.length; i++) {
      var row = data.wines[i];
      var match = byNumber
        ? row[COL.NR].indexOf(q) === 0
        : row._n.indexOf(q) !== -1 || row._p.indexOf(q) !== -1;
      if (match) hits.push(row);
    }
    render(hits);
  }

  // The query goes into the address as it is typed, so Back from a wine page
  // returns to these results rather than to an empty box. replaceState, not
  // pushState: one entry per search, not one per keystroke.
  function remember(query) {
    if (!window.history || !window.history.replaceState) return;
    var url = new URL(window.location.href);
    if (query.trim().length >= 2) url.searchParams.set("q", query.trim());
    else url.searchParams.delete("q");
    window.history.replaceState(null, "", url.pathname + url.search + url.hash);
  }

  function go() {
    remember(input.value);
    loadIndex(function () { search(input.value); },
              function () { hint.textContent = "…"; },
              function () { hint.textContent = window.SITE.searchFailed; });
  }

  // The index is a couple of megabytes uncompressed, so it is fetched on the
  // first keystroke rather than on load — the front page has to be readable on
  // a shop's signal.
  input.addEventListener("focus", go, { once: true });
  input.addEventListener("input", go);

  // The header on every other page is a plain form pointing here, so a reader
  // who searched from a wine page arrives with ?q= and expects to see results
  // rather than an empty box. This is also what makes that form work with
  // scripting off: without this it still lands here with the query visible.
  var q = new URLSearchParams(window.location.search).get("q");
  if (q) {
    input.value = q;
    go();
  }
})();
