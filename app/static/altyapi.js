// Altyapı sayfası: container'ın CPU ve bellek kullanımını 2 saniyede bir ölçüp kayan çizgi grafikte gösterir.
// Eksen, son 2 dakikadaki değerlere göre ayarlanır; aksi hâlde boştayken %0,1 CPU ve 4 GB'ın %9'u
// olan bellek, sınıra göre çizilince en altta düz bir çizgi olarak kalıyordu.
(function () {
  "use strict";
  var kutu = document.getElementById("canli-kaynak");
  if (!kutu) return;

  var ARALIK = 2000, NOKTA = 60, UST = 8, ALT = 88;
  var CPU_EN_AZ_TAVAN = 0.05, BELLEK_EN_AZ_ARALIK = 16 * 1048576;
  var grafikler = kutu.querySelectorAll(".grafik");
  var yaz = function (ad, metin) { kutu.querySelector('[data-olcum="' + ad + '"]').textContent = metin; };
  var cpuGecmis = [], bellekGecmis = [], onceki = null, zamanlayici = null;

  function boyut(bayt) {
    return bayt >= 1073741824 ? (bayt / 1073741824).toFixed(2) + " GB" : Math.round(bayt / 1048576) + " MB";
  }
  function cekirdek(c) { return (c === 0 ? "0" : c < 0.1 ? c.toFixed(3) : c.toFixed(2)) + " çekirdek"; }

  // CPU sıfırdan başlar (boşta olmak da bir bilgi); bellek ise dalgalanma görünsün diye min–maks aralığına yakınlaşır
  function eksenCpu(degerler) {
    return { alt: 0, ust: Math.max(Math.max.apply(null, degerler) * 1.3, CPU_EN_AZ_TAVAN) };
  }
  function eksenBellek(degerler) {
    var en_az = Math.min.apply(null, degerler), en_cok = Math.max.apply(null, degerler);
    var pay = Math.max((en_cok - en_az) * 0.5, BELLEK_EN_AZ_ARALIK / 2);
    return { alt: Math.max(0, en_az - pay), ust: en_cok + pay };
  }

  function ciz(grafik, degerler, eksen, sinir, bicim) {
    if (!degerler.length) return;
    var svg = grafik.querySelector("svg");
    var y = function (v) { return ALT - (v - eksen.alt) / (eksen.ust - eksen.alt) * (ALT - UST); };
    var adim = 300 / (NOKTA - 1), bas = 300 - (degerler.length - 1) * adim;
    var noktalar = degerler.map(function (v, i) { return (bas + i * adim).toFixed(1) + "," + y(v).toFixed(1); });
    svg.querySelector(".cizgi").setAttribute("d", "M" + noktalar.join("L"));
    svg.querySelector(".alan").setAttribute("d", "M" + bas.toFixed(1) + "," + ALT + "L" + noktalar.join("L") + "L300," + ALT + "Z");
    var cizgi = svg.querySelector(".sinir"), gorunur = sinir <= eksen.ust;
    cizgi.style.display = gorunur ? "" : "none";
    if (gorunur) { cizgi.setAttribute("y1", y(sinir)); cizgi.setAttribute("y2", y(sinir)); }
    grafik.querySelector(".eksen-ust").textContent = bicim(eksen.ust);
    grafik.querySelector(".eksen-alt").textContent = bicim(eksen.alt);
  }

  function ekle(dizi, deger) {
    dizi.push(deger);
    if (dizi.length > NOKTA) dizi.shift();
  }

  function olc() {
    fetch(kutu.dataset.adres, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (y) { if (!y.ok) throw new Error(y.status); return y.json(); })
      .then(function (o) {
        if (onceki && o.cpu_usec !== null && onceki.cpu_usec !== null) {
          var c = (o.cpu_usec - onceki.cpu_usec) / 1e6 / Math.max(o.zaman - onceki.zaman, 0.001);
          ekle(cpuGecmis, c);
          yaz("cpu", (c * 100 / o.cpu_siniri).toFixed(1) + "% (" + cekirdek(c) + ")");
          ciz(grafikler[0], cpuGecmis, eksenCpu(cpuGecmis), o.cpu_siniri, cekirdek);
        }
        if (o.bellek !== null) {
          ekle(bellekGecmis, o.bellek);
          yaz("bellek", boyut(o.bellek));
          ciz(grafikler[1], bellekGecmis, eksenBellek(bellekGecmis), o.bellek_siniri, boyut);
        }
        yaz("cpu-sinir", "Docker sınırı: " + o.cpu_siniri + " çekirdek");
        yaz("bellek-sinir", "Docker sınırı: " + boyut(o.bellek_siniri));
        yaz("durum", "Canlı · 2 sn'de bir");
        onceki = o;
      })
      .catch(function () {
        yaz("durum", "Ölçüm alınamadı (oturum kapanmış olabilir)");
        clearInterval(zamanlayici);
      });
  }

  // Sekme arka plandayken de ölçmeye devam eder: gösterimde başka sekmede tahmin yapılırken iz kaybolmasın
  olc();
  zamanlayici = setInterval(olc, ARALIK);
})();
