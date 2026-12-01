// SPDX-License-Identifier: GPL-3.0-or-later
// Citation tooltips. The import links each in-text citation, like
// "(DPC 2023b)", to its entry on the References page (/references/#ref-…).
// Hovering or focusing the link shows the full reference (see tooltip.js);
// selecting it goes to the References page as a normal link.
(function () {
  "use strict";
  if (!window.DPTip) return;
  var SELECTOR = 'a[href*="/references/#ref-"]';
  var pages = {};

  function referencesPage(url) {
    if (!pages[url]) {
      pages[url] = fetch(url).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.text();
      }).then(function (html) {
        return new DOMParser().parseFromString(html, "text/html");
      });
    }
    return pages[url];
  }

  window.DPTip.attach(SELECTOR, function (a) {
    var url = a.href.split("#")[0];
    var id = decodeURIComponent(a.hash.slice(1));
    return referencesPage(url).then(function (doc) {
      var entry = doc.getElementById(id);
      if (!entry) return null;
      var box = document.createDocumentFragment();
      var name = document.createElement("strong");
      name.textContent = "Reference";
      var text = document.createElement("p");
      text.textContent = entry.textContent.trim().replace(/\s+/g, " ");
      var hint = document.createElement("p");
      hint.className = "source";
      hint.textContent = "Select the citation to see all references.";
      box.appendChild(name);
      box.appendChild(text);
      box.appendChild(hint);
      return box;
    });
  });
})();
