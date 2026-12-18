/* Grabpool — moteur de traduction de l'interface (sans dépendance externe).
 *
 * Les clés sont les textes français d'origine. Chaque langue enregistre un
 * dictionnaire français -> traduction. Si une traduction manque, l'anglais
 * sert de repli, puis le français.
 */
(function (global) {
  "use strict";

  var LANGS = [
    { code: "fr", name: "Français", dir: "ltr" },
    { code: "en", name: "English", dir: "ltr" },
    { code: "es", name: "Español", dir: "ltr" },
    { code: "it", name: "Italiano", dir: "ltr" },
    { code: "pt", name: "Português", dir: "ltr" },
    { code: "ar", name: "العربية", dir: "rtl" },
    { code: "tr", name: "Türkçe", dir: "ltr" },
    { code: "az", name: "Azərbaycanca", dir: "ltr" },
    { code: "tk", name: "Türkmençe", dir: "ltr" },
    { code: "uz", name: "Oʻzbekcha", dir: "ltr" },
    { code: "kk", name: "Қазақша", dir: "ltr" },
    { code: "ky", name: "Кыргызча", dir: "ltr" },
    { code: "tt", name: "Татарча", dir: "ltr" },
    { code: "ba", name: "Башҡортса", dir: "ltr" },
    { code: "cv", name: "Чӑвашла", dir: "ltr" },
    { code: "sah", name: "Саха тыла", dir: "ltr" },
    { code: "ug", name: "ئۇيغۇرچە", dir: "rtl" },
    { code: "kaa", name: "Qaraqalpaqsha", dir: "ltr" },
    { code: "gag", name: "Gagauzça", dir: "ltr" },
    { code: "crh", name: "Qırımtatarca", dir: "ltr" }
  ];

  var DICTS = {};
  var current = "fr";

  function meta(code) {
    for (var i = 0; i < LANGS.length; i++) {
      if (LANGS[i].code === code) return LANGS[i];
    }
    return LANGS[0];
  }

  function normalize(code) {
    var texte = String(code || "").toLowerCase().replace("_", "-");
    var base = texte.split("-")[0];
    for (var i = 0; i < LANGS.length; i++) {
      if (LANGS[i].code === base) return base;
    }
    return null;
  }

  function register(code, dict) {
    if (normalize(code)) DICTS[code] = dict;
  }

  function detect(serverLang) {
    try {
      var sauve = localStorage.getItem("grabpool.lang");
      if (normalize(sauve)) return normalize(sauve);
    } catch (_error) {
      /* stockage local indisponible */
    }
    var serveur = normalize(serverLang);
    if (serveur) return serveur;
    var navigateur = [];
    try {
      if (navigator.languages && navigator.languages.length) navigateur = navigator.languages;
      else if (navigator.language) navigateur = [navigator.language];
    } catch (_error) {
      navigateur = [];
    }
    for (var i = 0; i < navigateur.length; i++) {
      var langue = normalize(navigateur[i]);
      if (langue) return langue;
    }
    return "fr";
  }

  function setLanguage(code, options) {
    var choisi = normalize(code) || "fr";
    current = choisi;
    var infos = meta(choisi);
    document.documentElement.lang = choisi;
    document.documentElement.dir = infos.dir;
    if (!options || options.save !== false) {
      try {
        localStorage.setItem("grabpool.lang", choisi);
      } catch (_error) {
        /* ignore */
      }
    }
  }

  function lookup(text) {
    if (current === "fr") return text;
    var dict = DICTS[current];
    if (dict && Object.prototype.hasOwnProperty.call(dict, text)) return dict[text];
    var anglais = DICTS.en;
    if (anglais && Object.prototype.hasOwnProperty.call(anglais, text)) return anglais[text];
    return text;
  }

  function t(text, vars) {
    var sortie = lookup(String(text));
    if (vars) {
      sortie = sortie.replace(/\{(\w+)\}/g, function (morceau, cle) {
        return Object.prototype.hasOwnProperty.call(vars, cle) ? String(vars[cle]) : morceau;
      });
    }
    return sortie;
  }

  var ATTRIBUTS = ["placeholder", "title", "aria-label", "alt"];

  function applyDom(racine) {
    if (current === "fr") return;
    var noeudRacine = racine || document.body;
    if (!noeudRacine) return;

    if (document.createTreeWalker) {
      var walker = document.createTreeWalker(noeudRacine, NodeFilter.SHOW_TEXT, {
        acceptNode: function (node) {
          var parent = node.parentNode;
          if (!parent) return NodeFilter.FILTER_REJECT;
          var tag = parent.nodeName;
          if (tag === "SCRIPT" || tag === "STYLE" || tag === "PRE" || tag === "TEXTAREA") {
            return NodeFilter.FILTER_REJECT;
          }
          if (parent.closest && parent.closest("[data-no-i18n]")) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        }
      });
      var noeuds = [];
      while (walker.nextNode()) noeuds.push(walker.currentNode);
      for (var i = 0; i < noeuds.length; i++) {
        var noeud = noeuds[i];
        var brut = noeud.nodeValue;
        var texte = brut.replace(/\s+/g, " ").trim();
        if (!texte) continue;
        var traduit = lookup(texte);
        if (traduit !== texte) {
          var debut = brut.search(/\S/);
          var fin = brut.length - brut.split("").reverse().join("").search(/\S/);
          noeud.nodeValue = brut.slice(0, debut) + traduit + brut.slice(fin);
        }
      }
    }

    if (noeudRacine.querySelectorAll) {
      var elements = noeudRacine.querySelectorAll("[placeholder],[title],[aria-label],[alt]");
      for (var j = 0; j < elements.length; j++) {
        var element = elements[j];
        if (element.closest && element.closest("[data-no-i18n]")) continue;
        for (var k = 0; k < ATTRIBUTS.length; k++) {
          var attribut = ATTRIBUTS[k];
          var valeur = element.getAttribute(attribut);
          if (!valeur) continue;
          var nouvelle = lookup(valeur);
          if (nouvelle !== valeur) element.setAttribute(attribut, nouvelle);
        }
      }
    }
  }

  var KIND_FR = { video: "Vidéo", music: "Musique", images: "Images", file: "Fichier" };

  function translateServerMessage(message) {
    var texte = String(message || "");
    var m;
    if ((m = /^Démarrage #(\d+) \[(\w+)\] : (.*)$/.exec(texte))) {
      return t("Démarrage #{id} [{kind}] : {url}", {
        id: m[1],
        kind: t(KIND_FR[m[2]] || m[2]),
        url: m[3]
      });
    }
    if ((m = /^Terminé #(\d+) : (\d+) fichier\(s\) -> (.*)$/.exec(texte))) {
      return t("Terminé #{id} : {n} fichier(s) -> {dir}", { id: m[1], n: m[2], dir: m[3] });
    }
    if ((m = /^En pause #(\d+) : (.*)$/.exec(texte))) {
      return t("En pause #{id} : {url}", { id: m[1], url: m[2] });
    }
    if ((m = /^Annulé #(\d+) : (.*)$/.exec(texte))) {
      return t("Annulé #{id} : {url}", { id: m[1], url: m[2] });
    }
    if ((m = /^Erreur #(\d+) : (.*)$/.exec(texte))) {
      return t("Erreur #{id} : {msg}", { id: m[1], msg: m[2] });
    }
    if ((m = /^Reprise après interruption #(\d+) : (.*)$/.exec(texte))) {
      return t("Reprise après interruption #{id} : {url}", { id: m[1], url: m[2] });
    }
    if ((m = /^File traitée : (\d+) terminé\(s\), (\d+) erreur\(s\), (\d+) en pause, (\d+) annulé\(s\)\.$/.exec(texte))) {
      return t("File traitée : {c} terminé(s), {e} erreur(s), {p} en pause, {a} annulé(s).", {
        c: m[1],
        e: m[2],
        p: m[3],
        a: m[4]
      });
    }
    if (texte === "Arrêt demandé : mise en pause des téléchargements en cours...") {
      return t("Arrêt demandé : mise en pause des téléchargements en cours...");
    }
    if ((m = /^Erreur interne : (.*)$/.exec(texte))) {
      return t("Erreur interne : {msg}", { msg: m[1] });
    }
    return texte;
  }

  global.GrabpoolI18n = {
    LANGS: LANGS,
    register: register,
    t: t,
    applyDom: applyDom,
    setLanguage: setLanguage,
    detect: detect,
    normalize: normalize,
    meta: meta,
    locale: function () {
      return current;
    },
    translateServerMessage: translateServerMessage,
    get lang() {
      return current;
    }
  };
})(window);
