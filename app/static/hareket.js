// Film Nabzı — giriş animasyonları. Harici kütüphane yok.
// html.hareket yoksa (JS kapalı ya da "hareketi azalt" açık) hiçbir şey yapılmaz; içerik doğrudan görünür.
(function () {
  "use strict";
  var kok = document.documentElement;

  if (!kok.classList.contains("hareket")) return;

  // Kaydırdıkça beliren öğeler: aynı anda görünür olanlar sırayla (kademeli) gelir
  function belirmeyiBaslat() {
    var ogeler = document.querySelectorAll("[data-belir]");
    if (!("IntersectionObserver" in window)) {
      ogeler.forEach(function (o) { o.classList.add("gorundu"); });
      return;
    }
    var gozcu = new IntersectionObserver(function (girdiler) {
      var sira = 0;
      girdiler.forEach(function (g) {
        if (!g.isIntersecting) return;
        g.target.style.setProperty("--s", Math.min(sira++, 12));
        g.target.classList.add("gorundu");
        gozcu.unobserve(g.target);
      });
    }, { rootMargin: "0px 0px -6% 0px", threshold: 0.08 });
    ogeler.forEach(function (o) { gozcu.observe(o); });
  }

  // Oturumdaki ilk ziyarette katalogda kısa açılış perdesi (head'deki betik "acilista" sınıfını ekler)
  if (kok.classList.contains("acilista")) {
    var perde = document.createElement("div");
    perde.id = "acilis";
    perde.setAttribute("role", "presentation");
    var cizgiler = "";
    for (var i = 0; i < 9; i++) {
      cizgiler += '<i style="animation-delay:' + (i * 0.09).toFixed(2) + 's"></i>';
    }
    perde.innerHTML = '<div class="acilis-ic"><div class="cizgiler">' + cizgiler + "</div>" +
      '<div class="acilis-ad">Film Nabzı</div><div class="acilis-alt">Yorumların nabzını tutar</div></div>';
    document.body.appendChild(perde);
    try { sessionStorage.setItem("fn-acilis", "1"); } catch (e) { /* gizli mod: her seferinde gösterilir */ }

    var bitti = false;
    var bitir = function () {
      if (bitti) return;
      bitti = true;
      kok.classList.remove("acilista");
      perde.classList.add("kalk");
      setTimeout(belirmeyiBaslat, 250);
      setTimeout(function () { perde.remove(); }, 1000);
    };
    perde.addEventListener("click", bitir);
    document.addEventListener("keydown", bitir, { once: true });
    setTimeout(bitir, 1900);
  } else {
    belirmeyiBaslat();
  }
})();
