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
    var on = fx !== "off";
    document.querySelectorAll("[data-toggle-fx]").forEach(function (b) {
      b.setAttribute("aria-checked", String(on));  // interrupteur : role="switch"
    });
    document.querySelectorAll("[data-fx-state]").forEach(function (s) {
      s.textContent = on ? "Activés" : "Coupés";
    });
  }

  // Menus repliables : « Le projet » (data-dropdown) et le menu sur téléphone (.topbar).
  // Le survol à la souris est géré par le CSS ; ici, le clic, le toucher et le clavier.
  function setOpen(box, button, open) {
    box.classList.toggle("open", open);
    button.setAttribute("aria-expanded", String(open));
  }
  function closeAll(except) {
    document.querySelectorAll("[data-dropdown].open, .topbar.open").forEach(function (box) {
      if (box === except || box.contains(except)) return;
      var b = box.querySelector(box.matches(".topbar") ? "[data-menu-toggle]" : "[data-dropdown-toggle]");
      if (b) setOpen(box, b, false);
    });
  }

  document.addEventListener("click", function (ev) {
    var dd = ev.target.closest("[data-dropdown-toggle]");
    if (dd) {
      var box = dd.closest("[data-dropdown]");
      closeAll(box);
      setOpen(box, dd, !box.classList.contains("open"));
      return;
    }
    var mt = ev.target.closest("[data-menu-toggle]");
    if (mt) {
      var bar = mt.closest(".topbar");
      setOpen(bar, mt, !bar.classList.contains("open"));
      return;
    }
    // Clic ailleurs : on referme les menus déroulants (pas le menu téléphone,
    // qui contient les préférences qu'on vient peut-être de changer).
    document.querySelectorAll("[data-dropdown].open").forEach(function (box) {
      if (!box.contains(ev.target)) setOpen(box, box.querySelector("[data-dropdown-toggle]"), false);
    });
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

  // Page Identifier : liste des fichiers choisis, avant l'envoi.
  document.addEventListener("change", function (ev) {
    var input = ev.target;
    if (!input.matches || !input.matches("input[type=file][data-file-list]")) return;
    var out = document.getElementById(input.getAttribute("data-file-list"));
    if (!out) return;
    var names = Array.prototype.map.call(input.files, function (f) { return f.name; });
    var shown = names.slice(0, 5).join(", ") + (names.length > 5 ? "…" : "");
    out.textContent = names.length ? names.length + (names.length > 1 ? " images : " : " image : ") + shown : "";
  });

  // Le focus quitte le menu « Le projet » (Tab) : on le referme.
  document.addEventListener("focusout", function (ev) {
    var box = ev.target.closest && ev.target.closest("[data-dropdown].open");
    if (box && !box.contains(ev.relatedTarget)) {
      setOpen(box, box.querySelector("[data-dropdown-toggle]"), false);
    }
  });

  // Échap referme le menu ouvert et rend le focus à son bouton.
  document.addEventListener("keydown", function (ev) {
    if (ev.key !== "Escape") return;
    var open = document.querySelector("[data-dropdown].open") || document.querySelector(".topbar.open");
    if (!open) return;
    var b = open.querySelector(open.matches(".topbar") ? "[data-menu-toggle]" : "[data-dropdown-toggle]");
    setOpen(open, b, false);
    b.focus();
  });

  syncButtons();
})();
