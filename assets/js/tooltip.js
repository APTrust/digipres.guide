// SPDX-License-Identifier: GPL-3.0-or-later
// One shared tooltip for links in the toolkit text: glossary terms (glossary.js)
// and citations (citations.js). Meets WCAG 1.4.13: it shows on hover or
// keyboard focus, stays while the pointer moves onto it, and Escape hides it.
// Only on devices that can hover; elsewhere the links work as plain links.
//
//   DPTip.attach(selector, function (link) { return Promise of a Node or null })
//   DPTip.hide()
(function () {
  "use strict";
  var hover = window.matchMedia("(hover: hover)").matches;
  var handlers = [];
  var tip = null, tipFor = null, pending = null, showTimer = 0, hideTimer = 0;

  function hide() {
    clearTimeout(showTimer);
    clearTimeout(hideTimer);
    pending = null;
    if (!tip || tip.hidden) return;
    tip.hidden = true;
    if (tipFor) tipFor.removeAttribute("aria-describedby");
    tipFor = null;
  }

  function laterHide() {
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hide, 250);
  }

  function place(a) {
    // Below the link, or above it when there isn't room; kept inside the page width.
    var r = a.getBoundingClientRect();
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var left = Math.max(8, Math.min(r.left, document.documentElement.clientWidth - w - 8));
    var top = r.bottom + 6;
    if (top + h > window.innerHeight && r.top - h - 6 > 0) top = r.top - h - 6;
    tip.style.left = (left + window.scrollX) + "px";
    tip.style.top = (top + window.scrollY) + "px";
  }

  function show(a, handler) {
    clearTimeout(hideTimer);
    if (a === tipFor) return;
    pending = a;
    handler.content(a).then(function (node) {
      if (pending !== a || !node) return;
      if (!tip) {
        tip = document.createElement("div");
        tip.className = "term-tip";
        tip.id = "dp-tip";
        tip.setAttribute("role", "tooltip");
        tip.hidden = true;
        tip.addEventListener("mouseenter", function () { clearTimeout(hideTimer); });
        tip.addEventListener("mouseleave", laterHide);
        document.body.appendChild(tip);
      }
      if (tipFor && tipFor !== a) tipFor.removeAttribute("aria-describedby");
      tip.textContent = "";
      tip.appendChild(node);
      tip.hidden = false;
      tipFor = a;
      a.setAttribute("aria-describedby", "dp-tip");
      place(a);
    }).catch(function () {});
  }

  function find(el) {
    if (!el || !el.closest) return null;
    for (var i = 0; i < handlers.length; i++) {
      var a = el.closest(handlers[i].selector);
      if (a) return { a: a, h: handlers[i] };
    }
    return null;
  }

  if (hover) {
    document.addEventListener("mouseover", function (e) {
      var f = find(e.target);
      if (!f) return;
      clearTimeout(hideTimer);
      if (f.a === tipFor) return;
      clearTimeout(showTimer);
      showTimer = setTimeout(function () { show(f.a, f.h); }, 300);
    });
    document.addEventListener("mouseout", function (e) {
      var f = find(e.target);
      if (!f || (e.relatedTarget && f.a.contains(e.relatedTarget))) return;
      clearTimeout(showTimer);
      laterHide();
    });
    document.addEventListener("focusin", function (e) {
      var f = find(e.target);
      if (f) show(f.a, f.h);
    });
    document.addEventListener("focusout", function (e) {
      if (find(e.target)) hide();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && tip && !tip.hidden) hide();
    });
    document.addEventListener("click", function (e) {
      if (find(e.target)) hide();
    });
    window.addEventListener("scroll", function () {
      if (tipFor && !tipFor.matches(":hover, :focus")) hide();
    }, { passive: true });
  }

  window.DPTip = {
    attach: function (selector, content) { handlers.push({ selector: selector, content: content }); },
    hide: hide
  };
})();
