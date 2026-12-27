// Film Nabzı — nabız çizgisi (EKG) ve yazarken canlı tahmin. Harici kütüphane yok.
//
// Nabız çizgisi, seyircinin olumlu oranını bir kalp monitörü gibi çizer:
//   renk     : olumlu çoğunluk camgöbeği-yeşil, karışık sarı, olumsuz çoğunluk kırmızı (renk körlüğüne uygun palet)
//   genlik   : oran yükseldikçe vuruşlar yükselir
//   düzensizlik: görüşler ikiye bölündükçe (oran %50'ye yaklaştıkça) ritim ve genlik düzensizleşir
// Aynı film her açılışta aynı çizgiyi alsın diye rastgelelik film numarasıyla tohumlanır.
(function () {
  "use strict";

  var GENISLIK = 300, ORTA = 34;

  function tohumlu(tohum) {           // küçük, tekrarlanabilir rastgele sayı üreteci (mulberry32)
    var a = (tohum * 2654435761) >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function sinif(oran) {
    if (oran === null) return "bos";
    return oran >= 0.65 ? "iyi" : oran >= 0.4 ? "orta" : "kotu";
  }

  // Bir periyotluk yol (0..GENISLIK); iki kez yan yana çizilip kaydırılınca kesintisiz döner
  function yol(oran, tohum) {
    if (oran === null) return "M0 " + ORTA + " H" + 2 * GENISLIK;
    var zar = tohumlu(tohum || 1);
    var duzensiz = 1 - Math.abs(2 * oran - 1);          // 0: herkes aynı fikirde, 1: ikiye bölünmüş
    var genlik = 10 + 20 * oran;
    var parca = [], x = 0;
    var vurus = 5, aralik = GENISLIK / vurus;
    for (var i = 0; i < vurus; i++) {
      var bas = i * aralik + (i ? (zar() - 0.5) * duzensiz * 22 : 0);
      var a = genlik * (1 - duzensiz * 0.5 * zar());
      var dalga = [[bas + 8, 0], [bas + 11, -3], [bas + 14, 0], [bas + 17, 0], [bas + 19, 4],
                   [bas + 22, -a], [bas + 25, a * 0.38], [bas + 28, 0], [bas + 34, 0], [bas + 39, -5 - 3 * oran],
                   [bas + 45, 0]];
      dalga.forEach(function (n) {
        if (n[0] > x && n[0] < GENISLIK) { parca.push([n[0], ORTA + n[1]]); x = n[0]; }
      });
    }
    var d = "M0 " + ORTA;
    [0, GENISLIK].forEach(function (kay) {
      parca.forEach(function (n) { d += " L" + (n[0] + kay).toFixed(1) + " " + n[1].toFixed(1); });
      d += " L" + (GENISLIK + kay) + " " + ORTA;
    });
    return d;
  }

  function ciz(svg, oran) {
    var o = oran === "" || oran === null || isNaN(oran) ? null : Math.max(0, Math.min(1, +oran));
    svg.setAttribute("viewBox", "0 0 " + GENISLIK + " 60");
    svg.querySelector("path").setAttribute("d", yol(o, +svg.dataset.tohum || 7));
    svg.classList.remove("iyi", "orta", "kotu", "bos");
    svg.classList.add(sinif(o));
    // Sevilen film daha hızlı ve canlı atar; sevilmeyen yavaş
    svg.style.setProperty("--sure", (o === null ? 6 : 4.6 - 2.2 * o).toFixed(2) + "s");
  }

  document.querySelectorAll("svg.ekg").forEach(function (s) { ciz(s, s.dataset.oran); });

  // ------------------------------------------------------------ Canlı tahmin
  var kutu = document.getElementById("canli");
  var alan = document.getElementById("metin");
  if (!kutu || !alan) return;
  var form = alan.form, dilSec = document.getElementById("dil");
  var csrf = form.querySelector("input[name=_csrf]").value;
  var ekg = kutu.querySelector("svg.ekg");
  var parca = function (ad) { return kutu.querySelector('[data-canli="' + ad + '"]'); };
  var bar = kutu.querySelector(".canli-bar");
  var ADLAR = { "olumlu": "Olumlu", "nötr": "Nötr", "olumsuz": "Olumsuz" };
  var DILLER = { tr: "Türkçe", en: "English" };
  var zamanlayici = null, istek = null, sonMetin = "";

  function kelimeSayisi(m) { return (m.match(/[\p{L}\p{N}_]+/gu) || []).length; }

  function goster(veri) {
    var karar = parca("karar");
    karar.className = "canli-karar";
    if (veri.durum === "kisa") {
      karar.textContent = "Yazmaya devam edin…";
      ciz(ekg, null);
      bar.classList.add("bos");
      parca("kelimeler").textContent = "";
      rontgenCiz([]);
      return;
    }
    if (veri.durum === "konu_disi") {
      karar.textContent = "Model bu kelimeleri tanımıyor";
      karar.classList.add("kisa");
      ciz(ekg, null);
      bar.classList.add("bos");
      parca("kelimeler").textContent = "";
      rontgenCiz([]);
      return;
    }
    var o = veri.olasiliklar, olumlu = o["olumlu"] || 0, notr = o["nötr"] || 0, olumsuz = o["olumsuz"] || 0;
    bar.classList.remove("bos");
    bar.children[0].style.width = olumlu * 100 + "%";
    bar.children[1].style.width = notr * 100 + "%";
    bar.children[2].style.width = olumsuz * 100 + "%";
    // Monitör: olumlu olasılığı (nötr yarı ağırlıkla) nabız oranı olarak çizilir
    ciz(ekg, olumlu + notr / 2);
    var yuzde = Math.round(veri.guven * 100);
    if (veri.durum === "belirsiz") {
      karar.textContent = "Kararsız";
      karar.classList.add("belirsiz");
      karar.title = "Model emin değil (en yakın: " + ADLAR[veri.etiket] + " %" + yuzde + ")";
    } else {
      karar.textContent = ADLAR[veri.etiket] + " · %" + yuzde;
      karar.classList.add(veri.etiket);
      karar.title = "";
    }
    rontgenCiz(veri.rontgen || []);
    var alt = parca("kelimeler");
    alt.textContent = "";
    var konular = Object.keys(veri.konular || {});
    if (konular.length) {
      var k = document.createElement("div");
      k.className = "canli-konular";
      konular.forEach(function (ad) {
        var e = document.createElement("span");
        e.className = "etiket " + veri.konular[ad];
        e.textContent = ad;
        k.appendChild(e);
      });
      alt.appendChild(k);
    }
  }

  // Her kelime, modelin kararını hangi yöne ve ne kadar çektiğine göre boyanır
  // Etkisi en güçlü kelimenin %15'inden zayıf olanlar boyanmaz; yoksa "ve", "bir" gibi kelimeler de renklenip gürültü yapar
  var ESIK = 0.03, GORELI_ESIK = 0.15, EN_AZ_OLCEK = 0.35;
  // Mevcut kelime kutuları yeniden kullanılır; böylece yazdıkça renkler yumuşakça değişir
  function rontgenCiz(kelimeler) {
    var kap = parca("rontgen"), p = parca("rontgen-metin");
    kap.hidden = !kelimeler.length;
    var olcek = EN_AZ_OLCEK;
    kelimeler.forEach(function (k) { olcek = Math.max(olcek, Math.abs(k[1])); });
    kelimeler.forEach(function (k, i) {
      var e = p.children[i] || p.appendChild(document.createElement("span"));
      var guc = Math.min(Math.abs(k[1]) / olcek, 1), etkili = Math.abs(k[1]) >= ESIK && guc >= GORELI_ESIK;
      e.textContent = k[0];
      e.className = etkili ? (k[1] > 0 ? "a" : "e") + (guc > 0.55 ? " koyu" : "") : "";
      e.style.setProperty("--g", etkili ? (0.18 + guc * 0.82).toFixed(2) : "0");
      e.title = etkili ? (k[1] > 0 ? "Olumluya" : "Olumsuza") + " çekti (" + k[1].toFixed(2) + ")" : "";
      if (k[2]) {
        e.classList.add("olumsuzlanmis");
        e.title = (e.title ? e.title + " · " : "") + "olumsuzluk kapsamında";
      }
    });
    while (p.children.length > kelimeler.length) p.lastChild.remove();
  }

  function sor() {
    var metin = alan.value.trim();
    if (metin === sonMetin) return;
    sonMetin = metin;
    parca("dil").textContent = "";
    if (kelimeSayisi(metin) < 3) { goster({ durum: "kisa" }); return; }
    if (istek) istek.abort();
    istek = new AbortController();
    var veri = new FormData();
    veri.append("metin", metin);
    veri.append("dil", dilSec ? dilSec.value : "oto");
    veri.append("_csrf", csrf);
    kutu.classList.add("bekliyor");
    fetch(kutu.dataset.adres, { method: "POST", body: veri, signal: istek.signal, credentials: "same-origin" })
      .then(function (y) { if (!y.ok) throw new Error(y.status); return y.json(); })
      .then(function (v) {
        kutu.classList.remove("bekliyor");
        parca("dil").textContent = DILLER[v.dil] || "";
        goster(v);
      })
      .catch(function (h) { if (h.name !== "AbortError") kutu.classList.remove("bekliyor"); });
  }

  function tetikle() {
    kutu.hidden = alan.value.trim() === "";
    clearTimeout(zamanlayici);
    zamanlayici = setTimeout(sor, 380);
  }
  ciz(ekg, null);
  alan.addEventListener("input", tetikle);
  if (dilSec) dilSec.addEventListener("change", function () { sonMetin = ""; tetikle(); });
})();
