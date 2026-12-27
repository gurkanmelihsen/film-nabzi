// Afiş uçuşu (View Transitions). Render'ı engelleyen bir betik olarak <head>'de yüklenir: pagereveal olayı
// ilk çizimden önce gelir, ertelenmiş (defer) betikler bunu kaçırabilir.
// Yalnızca tıklanan kartın afişine ad verilir, çünkü aynı ad sayfada tek olmalı. Film sayfasındaki afiş adını
// CSS'ten alır. Geri dönüşte (film -> katalog) eşleşen kart pagereveal'da bulunur.
(function () {
  "use strict";
  var kok = document.documentElement;
  var sessiz = function () {};

  function kartAfisi(filmAdresi) {
    var m = /\/film\/(\d+)/.exec(filmAdresi || "");
    var kart = m && document.querySelector('a.kart[href$="/film/' + m[1] + '"]');
    return kart ? { kart: kart, afis: kart.querySelector(".afis") } : null;
  }

  document.addEventListener("click", function (e) {
    var kart = e.target.closest && e.target.closest("a.kart");
    if (kart && !e.ctrlKey && !e.metaKey && !e.shiftKey) kart.querySelector(".afis").style.viewTransitionName = "afis";
  });

  window.addEventListener("pagereveal", function (e) {
    if (!e.viewTransition) return;
    e.viewTransition.ready.catch(sessiz);
    kok.classList.add("gecisli");
    var onceki = window.navigation && navigation.activation && navigation.activation.from;
    var hedef = onceki && kartAfisi(onceki.url);
    if (hedef) {
      hedef.kart.classList.add("gorundu", "aninda");
      hedef.afis.style.viewTransitionName = "afis";
    }
    e.viewTransition.finished.catch(sessiz).then(function () {
      if (hedef) hedef.afis.style.viewTransitionName = "";
    });
  });

  window.addEventListener("pageswap", function (e) {
    if (!e.viewTransition) return;
    e.viewTransition.ready.catch(sessiz);
    e.viewTransition.finished.catch(sessiz).then(function () {
      document.querySelectorAll("a.kart .afis").forEach(function (a) { a.style.viewTransitionName = ""; });
    });
  });
})();
