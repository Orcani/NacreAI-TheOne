// NacreAI : préférences d'affichage et reflet nacré au survol.
// Aucune dépendance. Les préférences restent dans le navigateur (localStorage).
(function () {
  "use strict";
  var root = document.documentElement;

  function save(key, value) {
    try { localStorage.setItem(key, value); } catch (e) { /* navigation privée : sans effet */ }
  }

  function syncButtons() {
    var theme = root.getAttribute("data-theme");
    var fx = root.getAttribute("data-fx");
    document.querySelectorAll("[data-set-theme]").forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-set-theme") === theme));
    });
    document.querySelectorAll("[data-toggle-fx]").forEach(function (b) {
      var on = fx !== "off";
      b.setAttribute("aria-pressed", String(on));
      b.textContent = on ? "Effets nacrés : activés" : "Effets nacrés : désactivés";
    });
  }

  document.addEventListener("click", function (ev) {
    var t = ev.target.closest("[data-set-theme]");
    if (t) {
      var theme = t.getAttribute("data-set-theme");
      root.setAttribute("data-theme", theme);
      save("nacre-theme", theme);
      syncButtons();
      return;
    }
    if (ev.target.closest("[data-toggle-fx]")) {
      var fx = root.getAttribute("data-fx") === "off" ? "on" : "off";
      root.setAttribute("data-fx", fx);
      save("nacre-fx", fx);
      syncButtons();
    }
  });

  // Reflet nacré : position du pointeur dans la zone survolée.
  // La teinte tourne avec la position horizontale, comme une coquille qu'on incline.
  var pending = null, scheduled = false;
  document.addEventListener("pointermove", function (ev) {
    if (root.getAttribute("data-fx") === "off" || ev.pointerType === "touch") return;
    var zone = ev.target.closest && ev.target.closest(".zone");
    if (!zone) return;
    pending = { zone: zone, x: ev.clientX, y: ev.clientY };
    if (scheduled) return;          // au plus un calcul par image affichée
    scheduled = true;
    requestAnimationFrame(function () {
      scheduled = false;
      var p = pending; pending = null;
      if (!p) return;
      var r = p.zone.getBoundingClientRect();
      var x = p.x - r.left, y = p.y - r.top;
      p.zone.style.setProperty("--mx", x + "px");
      p.zone.style.setProperty("--my", y + "px");
      p.zone.style.setProperty("--angle", Math.round((x / Math.max(r.width, 1)) * 180) + "deg");
    });
  }, { passive: true });

  syncButtons();
})();
