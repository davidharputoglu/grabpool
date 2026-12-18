/* Grabpool 0.1 — logique de l'interface web locale. */
(function () {
  "use strict";

  // ------------------------------------------------------------------ constantes

  var THEMES = [
    { id: "turquoise", name: "Turquoise", note: "Thème principal", colors: ["#0fa9a0", "#0a4a46", "#edf6f5"] },
    { id: "aigue-marine", name: "Aigue-marine", note: "Bleu-vert clair", colors: ["#1eafc4", "#0b4d61", "#ecf7fa"] },
    { id: "ocean", name: "Océan", note: "Bleu profond", colors: ["#3b82f6", "#123466", "#edf3fc"] },
    { id: "amethyste", name: "Améthyste", note: "Violet doux", colors: ["#8b5cf6", "#35216f", "#f4f1fc"] },
    { id: "emeraude", name: "Émeraude", note: "Vert nature", colors: ["#1fb564", "#0b4a2c", "#eef8f1"] },
    { id: "ambre", name: "Ambre", note: "Orange chaleureux", colors: ["#f97316", "#5a2b0d", "#fdf4ec"] },
    { id: "rose", name: "Rose", note: "Framboise", colors: ["#ec4899", "#61183f", "#fdf0f6"] },
    { id: "sombre", name: "Sombre", note: "Mode nuit", colors: ["#2dd4bf", "#131e2a", "#0c141d"] },
    { id: "noir", name: "Noir", note: "Noir absolu (OLED)", colors: ["#22d3ee", "#0b0b0d", "#000000"] }
  ];

  var i18n = window.GrabpoolI18n;
  var t = i18n.t;
  var KIND_LABELS = {};
  var STATUS_LABELS = {};
  var QUALITY_LABELS = {};
  var ACTION_LABELS = {};
  var VIEWS = {};

  function buildLabels() {
    KIND_LABELS = { video: t("Vidéo"), music: t("Musique"), images: t("Images"), file: t("Fichier") };
    STATUS_LABELS = {
      queued: t("En attente"),
      downloading: t("En cours"),
      paused: t("En pause"),
      completed: t("Terminé"),
      error: t("Erreur"),
      cancelled: t("Annulé")
    };
    QUALITY_LABELS = { best: t("Meilleure qualité"), "1080p": t("1080p max"), "720p": t("720p max"), audio: t("Audio seul") };
    ACTION_LABELS = {
      paused: t("Mis en pause"),
      pause_requested: t("Mise en pause demandée"),
      queued: t("Remis en attente"),
      pause_cancelled: t("Pause annulée, téléchargement maintenu"),
      cancelled: t("Annulé"),
      cancel_requested: t("Annulation demandée"),
      removed: t("Retiré de la liste"),
      busy: t("Non retiré : téléchargement en cours")
    };
    VIEWS = {
      queue: { title: t("File d'attente"), eyebrow: t("Tableau de bord") },
      history: { title: t("Historique"), eyebrow: t("Vue d'ensemble") },
      settings: { title: t("Réglages"), eyebrow: t("Préférences") }
    };
  }

  var ICONS = {
    video: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="13" height="14" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="m16 10 5-2.5v9L16 14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>',
    music: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18V6l10-2v12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><circle cx="6.5" cy="18" r="2.5" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="16.5" cy="16" r="2.5" fill="none" stroke="currentColor" stroke-width="1.8"/></svg>',
    images: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="8.5" cy="9.5" r="1.5" fill="currentColor"/><path d="m4 17 5-4 3.5 3 3-2.5L20 17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    file: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5Z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M14 3v5h5M9 13h6M9 17h4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    pause: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5v14M15 5v14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>',
    play: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12-7.5-12-7.5Z" fill="currentColor"/></svg>',
    cancel: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="m9 9 6 6M15 9l-6 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    retry: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 6.3M20 4v7h-7" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    remove: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M10 11v5M14 11v5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    copy: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M5 15V6a2 2 0 0 1 2-2h9" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>',
    inbox: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 13 6.5 5h11L20 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-5Z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M4 13h5l1 2.5h4L15 13h5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>',
    clock: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 7.5V12l3 2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    download: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11m0 0-4-4m4 4 4-4M5 19h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    checkSmall: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    alert: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4 3 19.5h18L12 4Z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M12 10v4.5M12 17.2v.1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="m20 20-3.5-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>'
  };

  // ------------------------------------------------------------------ état

  var state = null;
  var currentView = "queue";
  var searchQuery = "";
  var configDirty = false;
  var refreshing = false;
  var connected = true;

  var els = {};

  function byId(id) {
    return document.getElementById(id);
  }

  // ------------------------------------------------------------------ utilitaires

  function truncate(text, max) {
    var valeur = String(text || "");
    return valeur.length <= max ? valeur : valeur.slice(0, max - 1) + "…";
  }

  function baseName(path) {
    var morceaux = String(path || "").split(/[\\/]/);
    return morceaux[morceaux.length - 1] || path;
  }

  function deriveName(raw) {
    try {
      var u = new URL(raw);
      var morceaux = u.pathname.split("/").filter(Boolean);
      var dernier = morceaux.length ? decodeURIComponent(morceaux[morceaux.length - 1]) : "";
      if (dernier && dernier.indexOf(".") !== -1) {
        return dernier;
      }
      return u.hostname + (u.pathname && u.pathname !== "/" ? u.pathname : "");
    } catch (_error) {
      return raw;
    }
  }

  function formatDate(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "";
    try {
      return d.toLocaleString(i18n.locale(), { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    } catch (_error) {
      return iso;
    }
  }

  function statusLabel(job) {
    if (job.status === "downloading" && job.cancel_requested) return t("Annulation…");
    if (job.status === "downloading" && job.pause_requested) return t("Pause…");
    return STATUS_LABELS[job.status] || job.status;
  }

  function toast(message, type) {
    var el = document.createElement("div");
    el.className = "toast" + (type === "error" ? " is-error" : type === "info" ? " is-info" : "");
    el.textContent = message;
    els.toasts.appendChild(el);
    window.setTimeout(function () {
      el.classList.add("is-leaving");
      window.setTimeout(function () {
        if (el.parentNode) el.parentNode.removeChild(el);
      }, 240);
    }, 3600);
  }

  function setBanner(message) {
    if (message) {
      els.banner.textContent = message;
      els.banner.hidden = false;
    } else {
      els.banner.hidden = true;
      els.banner.textContent = "";
    }
  }

  async function api(path, body) {
    var options = body === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          cache: "no-store",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body)
        };
    var response;
    try {
      response = await fetch(path, options);
    } catch (_error) {
      throw new Error(t("Connexion au moteur impossible. Vérifiez que Grabpool est démarré."));
    }
    var data = null;
    try {
      data = await response.json();
    } catch (_error) {
      data = null;
    }
    if (!response.ok) {
      throw new Error(t((data && data.error) || "Erreur du serveur ({code}).", { code: response.status }));
    }
    return data;
  }

  // ------------------------------------------------------------------ thèmes

  function themeById(id) {
    for (var i = 0; i < THEMES.length; i++) {
      if (THEMES[i].id === id) return THEMES[i];
    }
    return THEMES[0];
  }

  function applyTheme(id, options) {
    options = options || {};
    var theme = themeById(id);
    document.documentElement.setAttribute("data-theme", theme.id);
    if (options.save !== false) {
      try {
        localStorage.setItem("grabpool.theme", theme.id);
      } catch (_error) {
        /* stockage local indisponible : le thème reste appliqué pour la session */
      }
    }
    syncThemeUI(theme.id);
    if (options.notify) {
      toast(t("Thème « {name} » appliqué.", { name: t(theme.name) }));
    }
  }

  function syncThemeUI(id) {
    els.themeQuick.value = id;
    var cartes = els.themeGrid.querySelectorAll(".theme-card");
    for (var i = 0; i < cartes.length; i++) {
      var selectionnee = cartes[i].dataset.theme === id;
      cartes[i].classList.toggle("is-selected", selectionnee);
      cartes[i].setAttribute("aria-checked", selectionnee ? "true" : "false");
    }
  }

  function buildThemeUI() {
    for (var i = 0; i < THEMES.length; i++) {
      var theme = THEMES[i];

      var option = document.createElement("option");
      option.value = theme.id;
      option.textContent = t(theme.name);
      els.themeQuick.appendChild(option);

      var bouton = document.createElement("button");
      bouton.type = "button";
      bouton.className = "theme-card";
      bouton.dataset.theme = theme.id;
      bouton.setAttribute("role", "radio");
      bouton.setAttribute("aria-checked", "false");
      bouton.title = t(theme.name) + " — " + t(theme.note);

      var nuances = document.createElement("span");
      nuances.className = "theme-swatches";
      for (var j = 0; j < theme.colors.length; j++) {
        var pastille = document.createElement("span");
        pastille.className = "theme-swatch";
        pastille.style.background = theme.colors[j];
        nuances.appendChild(pastille);
      }

      var nom = document.createElement("span");
      nom.className = "theme-name";
      nom.textContent = t(theme.name);

      var note = document.createElement("span");
      note.className = "theme-note";
      note.textContent = t(theme.note);

      var coche = document.createElement("span");
      coche.className = "theme-check";
      coche.innerHTML = ICONS.checkSmall;

      bouton.appendChild(nuances);
      bouton.appendChild(nom);
      bouton.appendChild(note);
      bouton.appendChild(coche);
      bouton.addEventListener("click", function (id) {
        return function () {
          applyTheme(id, { notify: true });
        };
      }(theme.id));
      els.themeGrid.appendChild(bouton);
    }
  }

  function applyReduceMotion(enabled, options) {
    options = options || {};
    if (enabled) {
      document.documentElement.setAttribute("data-reduce-motion", "true");
    } else {
      document.documentElement.removeAttribute("data-reduce-motion");
    }
    els.reduceMotion.checked = !!enabled;
    if (options.save !== false) {
      try {
        localStorage.setItem("grabpool.reduceMotion", enabled ? "1" : "0");
      } catch (_error) {
        /* ignore */
      }
    }
  }

  // ------------------------------------------------------------------ rendu

  function setEngineStatus(engine, online) {
    var dot = els.engineDot;
    dot.className = "status-dot";
    if (!online) {
      dot.classList.add("is-offline");
      els.engineLabel.textContent = t("Hors ligne");
      els.engineDesc.textContent = t("Serveur indisponible.");
      return;
    }
    if (engine.last_error) {
      dot.classList.add("is-error");
      els.engineLabel.textContent = t("Attention");
      els.engineDesc.textContent = truncate(engine.last_error, 110);
      els.engineDesc.title = engine.last_error;
    } else if (engine.running) {
      dot.classList.add("is-running");
      els.engineLabel.textContent = t("Moteur actif");
      els.engineDesc.textContent = t("Téléchargements en cours.");
      els.engineDesc.title = "";
    } else if (engine.auto) {
      dot.classList.add("is-ready");
      els.engineLabel.textContent = t("Moteur prêt");
      els.engineDesc.textContent = t("En attente de nouveaux liens.");
      els.engineDesc.title = "";
    } else {
      els.engineLabel.textContent = t("Moteur en pause");
      els.engineDesc.textContent = t("Traitement automatique désactivé.");
      els.engineDesc.title = "";
    }
  }

  function statCard(key, label, icon, value) {
    var carte = document.createElement("div");
    carte.className = "stat-card stat-" + key;
    var icone = document.createElement("span");
    icone.className = "stat-icon";
    icone.innerHTML = icon;
    var info = document.createElement("div");
    info.className = "stat-info";
    var valeur = document.createElement("div");
    valeur.className = "stat-value";
    valeur.textContent = String(value || 0);
    var libelle = document.createElement("div");
    libelle.className = "stat-label";
    libelle.textContent = label;
    info.appendChild(valeur);
    info.appendChild(libelle);
    carte.appendChild(icone);
    carte.appendChild(info);
    return carte;
  }

  function renderStats(stats) {
    var cartes = [
      statCard("downloading", t("En cours"), ICONS.download, stats.downloading),
      statCard("queued", t("En attente"), ICONS.clock, stats.queued),
      statCard("paused", t("En pause"), ICONS.pause, stats.paused),
      statCard("completed", t("Terminés"), ICONS.check, stats.completed),
      statCard("error", t("Erreurs"), ICONS.alert, stats.error)
    ];
    els.stats.replaceChildren.apply(els.stats, cartes);
  }

  function renderActivity(engine, online) {
    els.activityList.replaceChildren();
    var events = (engine && engine.events) ? engine.events.slice().reverse() : [];
    if (!events.length) {
      var vide = document.createElement("li");
      vide.className = "activity-empty";
      vide.textContent = online
        ? t("Aucun événement pour l'instant. Ajoutez un lien pour commencer.")
        : t("Aucune activité disponible.");
      els.activityList.appendChild(vide);
      return;
    }
    for (var i = 0; i < events.length; i++) {
      var item = document.createElement("li");
      item.className = "activity-item";
      var heure = document.createElement("span");
      heure.className = "activity-time";
      heure.textContent = events[i].time || "";
      var message = document.createElement("span");
      message.className = "activity-message";
      message.textContent = i18n.translateServerMessage(events[i].message || "");
      item.appendChild(heure);
      item.appendChild(message);
      els.activityList.appendChild(item);
    }
  }

  function emptyState(icon, title, text) {
    var boite = document.createElement("div");
    boite.className = "empty-state";
    var icone = document.createElement("span");
    icone.className = "empty-icon";
    icone.innerHTML = icon;
    var titre = document.createElement("span");
    titre.className = "empty-title";
    titre.textContent = title;
    var texte = document.createElement("span");
    texte.className = "empty-text";
    texte.textContent = text;
    boite.appendChild(icone);
    boite.appendChild(titre);
    boite.appendChild(texte);
    return boite;
  }

  function actionButton(action, jobId, icon, label, danger) {
    var bouton = document.createElement("button");
    bouton.type = "button";
    bouton.className = "icon-btn" + (danger ? " icon-btn-danger" : "");
    bouton.dataset.action = action;
    bouton.dataset.id = String(jobId);
    bouton.title = label;
    bouton.setAttribute("aria-label", label);
    bouton.innerHTML = icon;
    return bouton;
  }

  function metaChip(text, titleText) {
    var chip = document.createElement("span");
    chip.className = "meta-chip";
    chip.textContent = text;
    if (titleText) chip.title = titleText;
    return chip;
  }

  function buildJobCard(job, isHistory) {
    var carte = document.createElement("article");
    carte.className = "job-card";
    carte.dataset.id = String(job.id);

    var icone = document.createElement("div");
    icone.className = "job-icon kind-" + job.kind;
    icone.innerHTML = ICONS[job.kind] || ICONS.file;

    var corps = document.createElement("div");
    corps.className = "job-body";

    var haut = document.createElement("div");
    haut.className = "job-top";

    var ligneTitre = document.createElement("div");
    ligneTitre.className = "job-title-row";

    var titre = document.createElement("span");
    titre.className = "job-title";
    titre.textContent = job.title || deriveName(job.url);
    titre.title = job.url;

    var badge = document.createElement("span");
    badge.className = "badge badge-" + job.status;
    badge.textContent = statusLabel(job);

    ligneTitre.appendChild(titre);
    ligneTitre.appendChild(badge);

    var pourcentage = document.createElement("span");
    pourcentage.className = "job-percent";
    if (job.status === "error" || job.status === "cancelled") {
      pourcentage.hidden = true;
    } else {
      pourcentage.textContent = Math.round(job.progress || 0) + " %";
    }
    haut.appendChild(ligneTitre);
    haut.appendChild(pourcentage);
    corps.appendChild(haut);

    var url = document.createElement("p");
    url.className = "job-url";
    url.textContent = job.url;
    url.title = job.url;
    corps.appendChild(url);

    if (!isHistory) {
      var barre = document.createElement("div");
      barre.className = "progress";
      barre.setAttribute("role", "progressbar");
      barre.setAttribute("aria-valuemin", "0");
      barre.setAttribute("aria-valuemax", "100");
      barre.setAttribute("aria-valuenow", String(Math.round(job.progress || 0)));
      var remplissage = document.createElement("div");
      remplissage.className = "progress-fill" + (job.status === "downloading" && !job.pause_requested && !job.cancel_requested ? " is-active" : "");
      remplissage.style.width = Math.max(0, Math.min(100, job.progress || 0)) + "%";
      barre.appendChild(remplissage);
      corps.appendChild(barre);
    }

    var meta = document.createElement("div");
    meta.className = "job-meta";
    meta.appendChild(metaChip(KIND_LABELS[job.kind] || job.kind));
    if (job.kind === "video" || job.kind === "music") {
      if (job.quality) meta.appendChild(metaChip(QUALITY_LABELS[job.quality] || job.quality));
      if (job.kind === "music" || job.quality === "audio") {
        meta.appendChild(metaChip(String(job.audio_format || "mp3").toUpperCase()));
      }
      if (job.group_requested) meta.appendChild(metaChip(t("Groupe entier")));
    }
    if (job.kind === "images") {
      meta.appendChild(metaChip(job.make_cbz ? t("Archive .cbz") : t("Images seules")));
    }
    if (job.attempts > 1) {
      meta.appendChild(metaChip(t("Essai n° {n}", { n: job.attempts })));
    }
    if (isHistory && job.finished_at) {
      var date = formatDate(job.finished_at);
      if (date) meta.appendChild(metaChip(t("Terminé le {date}", { date: date })));
    }
    corps.appendChild(meta);

    if (job.error) {
      var erreur = document.createElement("p");
      erreur.className = "job-error";
      erreur.textContent = job.error;
      corps.appendChild(erreur);
    }

    if (isHistory && job.outputs && job.outputs.length) {
      var sorties = document.createElement("p");
      sorties.className = "job-outputs";
      var nomsFichiers = job.outputs.map(baseName).join(", ");
      sorties.textContent = job.outputs.length > 1
        ? t("Sorties : {files}", { files: nomsFichiers })
        : t("Sortie : {files}", { files: nomsFichiers });
      sorties.title = job.outputs.join("\n");
      corps.appendChild(sorties);
    } else if (isHistory && job.dest_dir) {
      var dossier = document.createElement("p");
      dossier.className = "job-outputs";
      dossier.textContent = t("Dossier : {dir}", { dir: job.dest_dir });
      corps.appendChild(dossier);
    }

    var actions = document.createElement("div");
    actions.className = "job-actions";
    var id = job.id;

    if (job.status === "queued") {
      actions.appendChild(actionButton("pause", id, ICONS.pause, t("Mettre en pause")));
      actions.appendChild(actionButton("cancel", id, ICONS.cancel, t("Annuler"), true));
    } else if (job.status === "downloading") {
      if (job.pause_requested) {
        actions.appendChild(actionButton("resume", id, ICONS.play, t("Annuler la mise en pause")));
      } else {
        actions.appendChild(actionButton("pause", id, ICONS.pause, t("Mettre en pause")));
      }
      if (!job.cancel_requested) {
        actions.appendChild(actionButton("cancel", id, ICONS.cancel, t("Annuler le téléchargement"), true));
      }
    } else if (job.status === "paused") {
      actions.appendChild(actionButton("resume", id, ICONS.play, t("Reprendre")));
      actions.appendChild(actionButton("cancel", id, ICONS.cancel, t("Annuler"), true));
    } else if (job.status === "error" || job.status === "cancelled") {
      actions.appendChild(actionButton("retry", id, ICONS.retry, t("Réessayer")));
      actions.appendChild(actionButton("remove", id, ICONS.remove, t("Retirer de la liste"), true));
    } else if (job.status === "completed") {
      if (job.dest_dir) {
        actions.appendChild(actionButton("copy", id, ICONS.copy, t("Copier le dossier de destination")));
      }
      actions.appendChild(actionButton("remove", id, ICONS.remove, t("Retirer de la liste (les fichiers restent sur le disque)"), true));
    }

    carte.appendChild(icone);
    carte.appendChild(corps);
    carte.appendChild(actions);
    return carte;
  }

  function renderJobList(container, jobs, sources, emptyIcon, emptyTitle, emptyText, isHistory) {
    if (!jobs.length) {
      container.replaceChildren(emptyState(emptyIcon, emptyTitle, emptyText));
      return;
    }
    var anciennes = new Map();
    for (var i = 0; i < container.children.length; i++) {
      var enfant = container.children[i];
      if (enfant.classList && enfant.classList.contains("job-card")) {
        anciennes.set(enfant.dataset.id, enfant);
      }
    }
    var noeuds = [];
    for (var j = 0; j < jobs.length; j++) {
      var job = jobs[j];
      var cle = String(job.id);
      var signature = JSON.stringify(sources[cle] || job) + (isHistory ? "|h" : "|a");
      var ancien = anciennes.get(cle);
      if (ancien && ancien.dataset.sig === signature) {
        anciennes.delete(cle);
        noeuds.push(ancien);
      } else {
        anciennes.delete(cle);
        var nouveau = buildJobCard(job, isHistory);
        nouveau.dataset.sig = signature;
        noeuds.push(nouveau);
      }
    }
    var identique = container.children.length === noeuds.length;
    if (identique) {
      for (var k = 0; k < noeuds.length; k++) {
        if (container.children[k] !== noeuds[k]) {
          identique = false;
          break;
        }
      }
    }
    if (!identique) {
      container.replaceChildren.apply(container, noeuds);
    }
  }

  function filterJobs(jobs) {
    if (!searchQuery) return jobs;
    return jobs.filter(function (job) {
      var texte = ((job.title || "") + " " + job.url + " " + job.dest_dir).toLowerCase();
      return texte.indexOf(searchQuery) !== -1;
    });
  }

  function renderLists() {
    if (!state) return;
    var jobs = filterJobs(state.jobs || []);
    var historique = filterJobs(state.history || []);
    var sources = {};
    (state.jobs || []).concat(state.history || []).forEach(function (job) {
      sources[String(job.id)] = job;
    });

    if ((state.jobs || []).length === 0) {
      els.queueSubtitle.textContent = t("Aucun travail en cours.");
      renderJobList(
        els.queueList, jobs, sources, ICONS.inbox,
        t("Votre file est vide"),
        t("Collez un ou plusieurs liens dans le formulaire ci-dessus pour lancer un téléchargement.")
      );
    } else if (!jobs.length) {
      els.queueSubtitle.textContent = t("Aucun résultat pour cette recherche.");
      renderJobList(
        els.queueList, jobs, sources, ICONS.search,
        t("Aucun résultat"),
        t("Aucun travail actif ne correspond à « {q} ».", { q: els.search.value.trim() })
      );
    } else {
      var enCours = (state.jobs || []).filter(function (job) { return job.status === "downloading"; }).length;
      els.queueSubtitle.textContent = t("Travaux dans la file : {n}.", { n: (state.jobs || []).length })
        + (enCours ? t(" · {n} en cours", { n: enCours }) : "");
      renderJobList(els.queueList, jobs, sources, ICONS.inbox, t("Votre file est vide"), "");
    }

    if ((state.history || []).length === 0) {
      renderJobList(
        els.historyList, historique, sources, ICONS.clock,
        t("Aucun téléchargement terminé"),
        t("Les travaux terminés, annulés ou en erreur apparaîtront ici."),
        true
      );
    } else if (!historique.length) {
      renderJobList(
        els.historyList, historique, sources, ICONS.search,
        t("Aucun résultat"),
        t("Aucun travail de l'historique ne correspond à « {q} ».", { q: els.search.value.trim() }),
        true
      );
    } else {
      renderJobList(els.historyList, historique, sources, ICONS.clock, "", "", true);
    }
  }

  function setCheckboxIfIdle(checkbox, value) {
    if (document.activeElement !== checkbox) {
      checkbox.checked = !!value;
    }
  }

  function syncConfigInputs(config) {
    if (!config) return;
    if (!configDirty && document.activeElement !== els.configDir) {
      els.configDir.value = config.download_dir || "";
    }
    if (!configDirty && document.activeElement !== els.configParallel) {
      els.configParallel.value = config.max_parallel != null ? String(config.max_parallel) : "";
    }
  }

  function render(data, online) {
    var engine = data.engine || {};
    els.badgeActive.textContent = String((data.jobs || []).length);
    els.badgeActive.dataset.zero = (data.jobs || []).length ? "0" : "1";
    els.badgeHistory.textContent = String((data.history || []).length);
    els.badgeHistory.dataset.zero = (data.history || []).length ? "0" : "1";

    setEngineStatus(engine, online);
    setCheckboxIfIdle(els.autoToggle, engine.auto);
    setCheckboxIfIdle(els.autoToggleSettings, engine.auto);

    renderStats(data.stats || {});
    renderActivity(engine, online);

    els.dataDir.textContent = data.data_dir || "—";
    els.aboutVersion.textContent = data.version || "0.1";
    syncConfigInputs(data.config);
    renderLists();
  }

  // ------------------------------------------------------------------ actions

  async function refresh() {
    if (refreshing) return;
    refreshing = true;
    try {
      var data = await api("/api/state");
      connected = true;
      state = data;
      setBanner("");
      render(data, true);
    } catch (_error) {
      connected = false;
      setBanner(t("Connexion à Grabpool impossible. Vérifiez que le serveur est démarré puis réessayez."));
      setEngineStatus({ running: false, auto: true, last_error: null, events: [] }, false);
    } finally {
      refreshing = false;
    }
  }

  function findJob(id) {
    if (!state) return null;
    var listes = (state.jobs || []).concat(state.history || []);
    for (var i = 0; i < listes.length; i++) {
      if (String(listes[i].id) === String(id)) return listes[i];
    }
    return null;
  }

  async function copyText(text) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        throw new Error("presse-papiers indisponible");
      }
      toast(t("Chemin copié dans le presse-papiers."));
    } catch (_error) {
      var zone = document.createElement("textarea");
      zone.value = text;
      zone.setAttribute("readonly", "");
      zone.style.position = "fixed";
      zone.style.opacity = "0";
      document.body.appendChild(zone);
      zone.select();
      var ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (_error2) {
        ok = false;
      }
      document.body.removeChild(zone);
      toast(ok ? t("Chemin copié dans le presse-papiers.") : t("Impossible de copier le chemin."), ok ? "success" : "error");
    }
  }

  async function performAction(action, target) {
    if (action === "copy") {
      var job = findJob(target);
      if (job && job.dest_dir) await copyText(job.dest_dir);
      return;
    }
    if (action === "cancel" && target !== "all") {
      var cible = findJob(target);
      if (cible && !window.confirm(t("Annuler le travail #{id} et supprimer ses fichiers partiels ?", { id: target }))) {
        return;
      }
    }
    try {
      var resultat = await api("/api/action", { action: action, target: String(target) });
      var resultats = resultat.results || [];
      if (!resultats.length) {
        toast(t("Aucun changement."), "info");
      } else if (String(target) === "all") {
        toast(t("Travaux mis à jour : {n}.", { n: resultats.length }));
      } else {
        var premier = resultats[0];
        toast((ACTION_LABELS[premier.action] || t("Mis à jour")) + " : #" + premier.job.id, premier.action === "busy" ? "error" : "success");
      }
      await refresh();
    } catch (erreur) {
      toast(erreur.message, "error");
    }
  }

  function setFeedback(element, message, isError) {
    element.hidden = !message;
    element.className = "feedback" + (isError ? " is-error" : "");
    element.textContent = message || "";
  }

  function updateAddFieldsVisibility() {
    var type = els.kind.value;
    var qualite = els.quality.value;
    var audioVisible = type === "music" || qualite === "audio";
    els.fieldAudio.hidden = !audioVisible;
    els.cbz.closest(".check").hidden = !(type === "auto" || type === "images");
    els.group.closest(".check").hidden = !(type === "auto" || type === "video" || type === "music");
  }

  async function submitAddForm(event) {
    event.preventDefault();
    var urls = els.urls.value.split(/\r?\n/).map(function (ligne) { return ligne.trim(); }).filter(Boolean);
    if (!urls.length) {
      setFeedback(els.addFeedback, t("Collez au moins un lien (un par ligne)."), true);
      els.urls.focus();
      return;
    }
    var payload = {
      urls: urls,
      kind: els.kind.value,
      quality: els.quality.value,
      audio_format: els.audioFormat.value,
      group: els.group.checked,
      cbz: els.cbz.checked,
      dest_dir: els.destDir.value.trim() || null
    };
    els.addSubmit.disabled = true;
    var libelle = els.addSubmit.textContent;
    els.addSubmit.textContent = t("Ajout en cours…");
    try {
      var resultat = await api("/api/jobs", payload);
      var ajoutes = (resultat.added || []).length;
      var erreurs = resultat.errors || [];
      if (ajoutes) {
        els.urls.value = "";
      }
      if (erreurs.length) {
        var details = erreurs.map(function (e) {
          return "« " + truncate(e.url, 60) + " » : " + e.message;
        }).join(" · ");
        setFeedback(els.addFeedback, t("Liens ajoutés : {n}. Erreurs : {e} : {details}", { n: ajoutes, e: erreurs.length, details: details }), true);
        toast(t("Liens en erreur : {n}.", { n: erreurs.length }), "error");
      } else {
        setFeedback(els.addFeedback, t("Liens ajoutés à la file : {n}.", { n: ajoutes }), false);
        toast(t("Liens ajoutés à la file : {n}.", { n: ajoutes }));
      }
      await refresh();
    } catch (erreur) {
      setFeedback(els.addFeedback, erreur.message, true);
      toast(erreur.message, "error");
    } finally {
      els.addSubmit.disabled = false;
      els.addSubmit.textContent = libelle;
    }
  }

  async function submitConfigForm(event) {
    event.preventDefault();
    var dossier = els.configDir.value.trim();
    var parallele = Number(els.configParallel.value);
    if (!dossier) {
      setFeedback(els.configFeedback, t("Indiquez un dossier de téléchargement."), true);
      els.configDir.focus();
      return;
    }
    if (!Number.isInteger(parallele) || parallele < 1) {
      setFeedback(els.configFeedback, t("Le nombre de téléchargements en parallèle doit être un entier supérieur ou égal à 1."), true);
      els.configParallel.focus();
      return;
    }
    var bouton = els.configForm.querySelector("button[type=submit]");
    bouton.disabled = true;
    try {
      await api("/api/config", { download_dir: dossier, max_parallel: parallele });
      configDirty = false;
      setFeedback(els.configFeedback, t("Réglages enregistrés."), false);
      toast(t("Réglages enregistrés."));
      await refresh();
      els.configDir.value = dossier;
    } catch (erreur) {
      setFeedback(els.configFeedback, erreur.message, true);
      toast(erreur.message, "error");
    } finally {
      bouton.disabled = false;
    }
  }

  async function setAuto(enabled, source) {
    try {
      await api("/api/engine", { auto: enabled });
      if (source !== "sidebar") els.autoToggle.checked = enabled;
      if (source !== "settings") els.autoToggleSettings.checked = enabled;
      toast(enabled ? t("Traitement automatique activé.") : t("Traitement automatique désactivé."), "info");
      await refresh();
    } catch (erreur) {
      els.autoToggle.checked = !enabled;
      els.autoToggleSettings.checked = !enabled;
      toast(erreur.message, "error");
    }
  }

  function switchView(view) {
    if (!VIEWS[view]) view = "queue";
    currentView = view;
    var items = document.querySelectorAll(".nav-item");
    for (var i = 0; i < items.length; i++) {
      var actif = items[i].dataset.view === view;
      items[i].classList.toggle("is-active", actif);
      if (actif) items[i].setAttribute("aria-current", "page");
      else items[i].removeAttribute("aria-current");
    }
    var sections = document.querySelectorAll(".view");
    for (var j = 0; j < sections.length; j++) {
      sections[j].hidden = sections[j].id !== "view-" + view;
    }
    els.viewTitle.textContent = VIEWS[view].title;
    els.viewEyebrow.textContent = VIEWS[view].eyebrow;
    els.searchWrap.hidden = view === "settings";
    if (view === "settings") {
      configDirty = false;
      setFeedback(els.configFeedback, "", false);
      if (state) syncConfigInputs(state.config);
    }
    renderLists();
  }

  // ------------------------------------------------------------------ événements

  function bindEvents() {
    var navItems = document.querySelectorAll(".nav-item");
    for (var i = 0; i < navItems.length; i++) {
      navItems[i].addEventListener("click", function () {
        switchView(this.dataset.view);
      });
    }

    els.themeQuick.addEventListener("change", function () {
      applyTheme(els.themeQuick.value, { notify: true });
    });
    els.reduceMotion.addEventListener("change", function () {
      applyReduceMotion(els.reduceMotion.checked);
    });
    els.autoToggle.addEventListener("change", function () { setAuto(els.autoToggle.checked, "sidebar"); });
    els.autoToggleSettings.addEventListener("change", function () { setAuto(els.autoToggleSettings.checked, "settings"); });

    if (els.languageSelect) {
      els.languageSelect.addEventListener("change", async function () {
        var code = els.languageSelect.value;
        try {
          await api("/api/config", { language: code });
        } catch (_error) {
          /* le choix local reste appliqué */
        }
        try {
          localStorage.setItem("grabpool.lang", code);
        } catch (_error) {
          /* ignore */
        }
        window.location.reload();
      });
    }

    els.addForm.addEventListener("submit", submitAddForm);
    els.kind.addEventListener("change", updateAddFieldsVisibility);
    els.quality.addEventListener("change", updateAddFieldsVisibility);

    els.configForm.addEventListener("submit", submitConfigForm);
    els.configDir.addEventListener("input", function () { configDirty = true; });
    els.configParallel.addEventListener("input", function () { configDirty = true; });

    els.search.addEventListener("input", function () {
      searchQuery = els.search.value.trim().toLowerCase();
      renderLists();
    });

    els.focusAdd.addEventListener("click", function () {
      switchView("queue");
      els.urls.focus();
      els.urls.scrollIntoView({ behavior: "smooth", block: "center" });
    });

    els.queueList.addEventListener("click", function (event) {
      var bouton = event.target.closest ? event.target.closest("[data-action]") : null;
      if (bouton) performAction(bouton.dataset.action, bouton.dataset.id);
    });
    els.historyList.addEventListener("click", function (event) {
      var bouton = event.target.closest ? event.target.closest("[data-action]") : null;
      if (bouton) performAction(bouton.dataset.action, bouton.dataset.id);
    });

    var bulk = document.querySelectorAll("[data-bulk]");
    for (var j = 0; j < bulk.length; j++) {
      bulk[j].addEventListener("click", function () {
        performAction(this.dataset.bulk, "all");
      });
    }

    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) refresh();
    });
  }

  function buildLanguageUI() {
    if (!els.languageSelect) return;
    els.languageSelect.replaceChildren();
    for (var i = 0; i < i18n.LANGS.length; i++) {
      var option = document.createElement("option");
      option.value = i18n.LANGS[i].code;
      option.textContent = i18n.LANGS[i].name;
      els.languageSelect.appendChild(option);
    }
    els.languageSelect.value = i18n.lang;
  }

  async function init() {
    var langueServeur = null;
    try {
      var pre = await api("/api/state");
      state = pre;
      langueServeur = pre && pre.config ? pre.config.language : null;
    } catch (_error) {
      state = null;
    }
    i18n.setLanguage(i18n.detect(langueServeur), { save: false });
    buildLabels();

    els = {
      banner: byId("banner"),
      badgeActive: byId("badge-active"),
      badgeHistory: byId("badge-history"),
      engineDot: byId("engine-dot"),
      engineLabel: byId("engine-label"),
      engineDesc: byId("engine-desc"),
      autoToggle: byId("auto-toggle"),
      autoToggleSettings: byId("auto-toggle-settings"),
      viewTitle: byId("view-title"),
      viewEyebrow: byId("view-eyebrow"),
      search: byId("search"),
      searchWrap: byId("search").closest(".search"),
      themeQuick: byId("theme-quick"),
      themeGrid: byId("theme-grid"),
      focusAdd: byId("focus-add"),
      addForm: byId("add-form"),
      urls: byId("urls"),
      kind: byId("kind"),
      quality: byId("quality"),
      fieldAudio: byId("field-audio"),
      audioFormat: byId("audio-format"),
      destDir: byId("dest-dir"),
      group: byId("group"),
      cbz: byId("cbz"),
      addSubmit: byId("add-submit"),
      addFeedback: byId("add-feedback"),
      stats: byId("stats"),
      queueSubtitle: byId("queue-subtitle"),
      queueList: byId("queue-list"),
      activityList: byId("activity-list"),
      historyList: byId("history-list"),
      configForm: byId("config-form"),
      configDir: byId("config-dir"),
      configParallel: byId("config-parallel"),
      configFeedback: byId("config-feedback"),
      reduceMotion: byId("reduce-motion"),
      dataDir: byId("data-dir"),
      aboutVersion: byId("about-version"),
      languageSelect: byId("language-select"),
      toasts: byId("toasts")
    };

    buildLanguageUI();
    buildThemeUI();

    var themeInitial = "turquoise";
    var motionInitial = false;
    try {
      var themeSauve = localStorage.getItem("grabpool.theme");
      if (themeSauve && THEMES.some(function (theme) { return theme.id === themeSauve; })) {
        themeInitial = themeSauve;
      }
      motionInitial = localStorage.getItem("grabpool.reduceMotion") === "1";
    } catch (_error) {
      themeInitial = "turquoise";
    }
    applyTheme(themeInitial, { save: false });
    applyReduceMotion(motionInitial, { save: false });

    i18n.applyDom(document.body);
    document.title = t("Grabpool — Tableau de bord");

    updateAddFieldsVisibility();
    bindEvents();
    switchView("queue");
    if (state) {
      render(state, true);
    } else {
      refresh();
    }
    window.setInterval(refresh, 1000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
