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
  // Chaque sélection s'ajoute aux précédentes ; chaque image peut être retirée avant l'envoi.
  // Les limites viennent du serveur via data-max-files (par source) et data-max-total
  // (poids total, micro et macro ensemble) : une image au-delà est signalée tout de suite
  // et n'est jamais envoyée.
  var chosen = {};          // nom du champ → liste des fichiers gardés
  var canEdit = typeof DataTransfer === "function";

  function mo(n) {
    var go = n >= 1073741824;
    var v = (go ? n / 1073741824 : n / 1048576).toFixed(1).replace(".", ",").replace(/,0$/, "");
    return v + (go ? " Go" : " Mo");
  }
  function totalChosen() {
    return Object.keys(chosen).reduce(function (s, k) {
      return s + chosen[k].reduce(function (t, f) { return t + f.size; }, 0);
    }, 0);
  }
  function renderTotal(maxTotal) {
    var p = document.getElementById("total-envoi");
    if (!p) return;
    var t = totalChosen();
    p.hidden = t === 0;
    p.textContent = "Total à envoyer : " + mo(t) + " sur " + mo(maxTotal) + " autorisés";
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }

  function syncInput(input) {
    var dt = new DataTransfer();
    chosen[input.name].forEach(function (f) { dt.items.add(f); });
    input.files = dt.files;   // c'est ce contenu qui part avec le formulaire
  }

  function renderList(input, refused) {
    var out = document.getElementById(input.getAttribute("data-file-list"));
    if (!out) return;
    var files = chosen[input.name] || [];
    out.textContent = "";
    if (files.length) {
      var total = files.reduce(function (s, f) { return s + f.size; }, 0);
      var head = el("div", "row");
      head.appendChild(el("span", "small", files.length + (files.length > 1 ? " images" : " image") + " · " + mo(total)));
      if (files.length > 1) {
        var all = el("button", "btn linkbtn", "Tout retirer");
        all.type = "button";
        all.setAttribute("data-remove-all", input.name);
        head.appendChild(all);
      }
      out.appendChild(head);
      var ul = el("ul", "filelist-items");
      files.forEach(function (f, i) {
        var li = el("li");
        li.appendChild(el("span", "filelist-name", f.name));
        li.appendChild(el("span", "small muted", mo(f.size)));
        var b = el("button", "btn linkbtn", "Retirer");
        b.type = "button";
        b.setAttribute("data-remove", input.name);
        b.setAttribute("data-index", String(i));
        b.setAttribute("aria-label", "Retirer " + f.name);
        li.appendChild(b);
        ul.appendChild(li);
      });
      out.appendChild(ul);
    }
    if (refused && refused.length) {
      var note = el("div", "filelist-refused");
      note.setAttribute("role", "status");
      note.appendChild(el("p", "small", refused.length > 1 ? "Non ajoutées :" : "Non ajoutée :"));
      var rl = el("ul");
      refused.forEach(function (r) { rl.appendChild(el("li", "small", r)); });
      note.appendChild(rl);
      out.appendChild(note);
    }
  }

  document.addEventListener("change", function (ev) {
    var input = ev.target;
    if (!input.matches || !input.matches("input[type=file][data-file-list]")) return;
    var maxFiles = parseInt(input.getAttribute("data-max-files"), 10) || Infinity;
    var maxTotal = parseInt(input.getAttribute("data-max-total"), 10) || Infinity;
    if (!canEdit) {           // navigateur très ancien : simple liste, le serveur vérifie
      var names = Array.prototype.map.call(input.files, function (f) { return f.name; });
      var out = document.getElementById(input.getAttribute("data-file-list"));
      if (out) out.textContent = names.length ? names.length + " image(s) : " + names.slice(0, 5).join(", ") : "";
      return;
    }
    var keep = chosen[input.name] = chosen[input.name] || [];
    var refused = [];
    Array.prototype.forEach.call(input.files, function (f) {
      var dup = keep.some(function (k) { return k.name === f.name && k.size === f.size && k.lastModified === f.lastModified; });
      if (dup) return;
      var left = maxTotal - totalChosen();
      if (f.size > left) {
        refused.push(f.name + " (" + mo(f.size) + ") : dépasserait la limite de " + mo(maxTotal) +
                     " au total, il reste " + mo(Math.max(left, 0)));
      } else if (keep.length >= maxFiles) {
        refused.push(f.name + " : limite de " + maxFiles + " images atteinte");
      } else {
        keep.push(f);
      }
    });
    syncInput(input);
    renderList(input, refused);
    renderTotal(maxTotal);
  });

  document.addEventListener("click", function (ev) {
    var one = ev.target.closest("[data-remove]");
    var all = ev.target.closest("[data-remove-all]");
    if (!one && !all) return;
    var name = (one || all).getAttribute(one ? "data-remove" : "data-remove-all");
    var input = document.querySelector("input[type=file][name='" + name + "']");
    if (!input || !chosen[name]) return;
    if (one) chosen[name].splice(parseInt(one.getAttribute("data-index"), 10), 1);
    else chosen[name] = [];
    syncInput(input);
    renderList(input, []);
    renderTotal(parseInt(input.getAttribute("data-max-total"), 10) || Infinity);
    input.focus();            // le focus ne se perd pas quand le bouton disparaît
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
