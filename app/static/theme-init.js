/* Applique le thème et les préférences d'affichage avant le premier rendu. */
(function () {
  "use strict";
  var THEMES = [
    "turquoise", "aigue-marine", "ocean", "amethyste", "emeraude",
    "ambre", "rose", "sombre", "noir"
  ];
  try {
    var theme = localStorage.getItem("grabpool.theme");
    document.documentElement.setAttribute("data-theme", THEMES.indexOf(theme) !== -1 ? theme : "turquoise");
    if (localStorage.getItem("grabpool.reduceMotion") === "1") {
      document.documentElement.setAttribute("data-reduce-motion", "true");
    }
  } catch (_error) {
    document.documentElement.setAttribute("data-theme", "turquoise");
  }
})();
