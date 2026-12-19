/* The aptitude-template binding: one copy, loaded by the site base, for every surface that offers the
   select. It used to live inline in two templates -- one of them inside {% block title %}, where the
   markup is RCDATA and the script never ran at all, so the roster's select filled nothing and the
   census and dossier question cards had no binding whatsoever. D113.
   The server applies the template anyway (D99); this is the convenience that shows the numbers before
   the sheet is saved. */
(function () {
  if (window.__smAptTemplateBound) return;
  window.__smAptTemplateBound = true;

  var KEYS = ["cog", "int", "ref", "sav", "som", "wil"];

  document.addEventListener("change", function (ev) {
    var sel = ev.target && ev.target.closest ? ev.target.closest("select[data-sm-apt-template]") : null;
    if (!sel) return;
    var opt = sel.options[sel.selectedIndex];
    var form = sel.closest("form");
    if (!opt || !form || !opt.value) return;
    KEYS.forEach(function (k) {
      var inp = form.querySelector('input[name="aptitude_' + k + '"]');
      var val = opt.getAttribute("data-" + k);
      if (inp && val !== null && val !== "") inp.value = val;
    });
  });
})();
