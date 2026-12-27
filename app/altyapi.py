"""Altyapı ekranı için bilgiler: uygulama hangi container'da, hangi sanal makinede, hangi sınırlarla çalışıyor.

Container kendi çekirdeğine sahip değildir; /proc ve /sys üzerinden okunan çekirdek sürümü, çalışma süresi,
CPU sayısı ve bellek, container'ın üzerinde çalıştığı Ubuntu sanal makinesine aittir. cgroup dosyaları ise
Docker'ın bu container'a koyduğu sınırları gösterir. Hiçbir değer uydurulmaz: okunamayan bilgi None döner
ve ekranda "okunamadı" yazar.
"""
from __future__ import annotations

import os
import platform
import socket
import sqlite3
import time
from importlib import metadata
from pathlib import Path

import ayarlar

BASLANGIC = time.time()   # bu Python sürecinin (gunicorn işçisi) başlama anı


def _oku(yol: str) -> str | None:
    try:
        return Path(yol).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _os_release(yol: str) -> str | None:
    metin = _oku(yol)
    if not metin:
        return None
    for satir in metin.splitlines():
        if satir.startswith("PRETTY_NAME="):
            return satir.split("=", 1)[1].strip('"')
    return None


def _sure(saniye: float | None) -> str | None:
    if saniye is None:
        return None
    saniye = int(saniye)
    g, kalan = divmod(saniye, 86400)
    s, kalan = divmod(kalan, 3600)
    d = kalan // 60
    return (f"{g} gün " if g else "") + (f"{s} sa " if s or g else "") + f"{d} dk"


def _boyut(bayt: float | None) -> str | None:
    if bayt is None:
        return None
    for birim in ("B", "KB", "MB", "GB", "TB"):
        if bayt < 1024 or birim == "TB":
            return f"{bayt:.1f} {birim}".replace(".", ",") if birim != "B" else f"{int(bayt)} B"
        bayt /= 1024


def _sanal_makine_uptime() -> float | None:
    metin = _oku("/proc/uptime")
    return float(metin.split()[0]) if metin else None


def _container_uptime() -> float | None:
    """Container'ın ilk süreci (PID 1, gunicorn ana süreci) ne zamandır çalışıyor."""
    stat, uptime = _oku("/proc/1/stat"), _sanal_makine_uptime()
    if not stat or uptime is None:
        return None
    try:
        baslangic_tik = int(stat.rsplit(")", 1)[1].split()[19])   # 22. alan: açılıştan bu yana tik
        return uptime - baslangic_tik / os.sysconf("SC_CLK_TCK")
    except (IndexError, ValueError):
        return None


def _bellek_toplam() -> float | None:
    metin = _oku("/proc/meminfo")
    if not metin:
        return None
    for satir in metin.splitlines():
        if satir.startswith("MemTotal:"):
            return int(satir.split()[1]) * 1024
    return None


def _cgroup_cpu() -> float | None:
    """cgroup v2 cpu.max: "200000 100000" -> 2.0 CPU; "max ..." -> sınırsız (None)."""
    metin = _oku("/sys/fs/cgroup/cpu.max")
    if not metin or metin.startswith("max"):
        return None
    kota, donem = metin.split()[:2]
    return int(kota) / int(donem)


def _cgroup_bellek(dosya: str) -> int | None:
    metin = _oku(f"/sys/fs/cgroup/{dosya}")
    return int(metin) if metin and metin.isdigit() else None


def _baglama_noktalari() -> list[dict]:
    """Container'a bağlanan volume'ler (/proc/self/mountinfo), yalnızca uygulamanın kullandıkları."""
    ilgili = {"/veri": "Veritabanı (adlandırılmış volume)", "/modeller": "Eğitilmiş modeller (bind mount)",
              "/egitim_verisi": "Eğitim/test verisi (bind mount)", "/afisler": "Afişler (bind mount)",
              "/host/os-release": "Sanal makinenin sürüm bilgisi (bind mount)"}
    sonuc = []
    for satir in (_oku("/proc/self/mountinfo") or "").splitlines():
        parca = satir.split()
        if len(parca) > 5 and parca[4] in ilgili:
            secenek = parca[5].split(",")
            sonuc.append({"yol": parca[4], "aciklama": ilgili[parca[4]],
                          "mod": "salt okunur" if "ro" in secenek else "okuma/yazma"})
    return sorted(sonuc, key=lambda b: b["yol"])


def _surum(paket: str) -> str | None:
    try:
        return metadata.version(paket)
    except metadata.PackageNotFoundError:
        return None


def _klasor(yol: str, uzanti: str = "") -> tuple[int, int]:
    try:
        dosyalar = [d for d in os.scandir(yol) if d.is_file() and d.name.endswith(uzanti)]
    except OSError:
        return 0, 0
    return len(dosyalar), sum(d.stat().st_size for d in dosyalar)


def _cgroup_cpu_kullanim() -> int | None:
    """cgroup v2 cpu.stat'taki usage_usec: container'ın başından beri harcadığı toplam CPU süresi (µs)."""
    for satir in (_oku("/sys/fs/cgroup/cpu.stat") or "").splitlines():
        ad, _, deger = satir.partition(" ")
        if ad == "usage_usec" and deger.isdigit():
            return int(deger)
    return None


def olcum() -> dict:
    """Canlı grafik için anlık ölçüm. CPU yüzdesi istemcide iki ölçüm arasındaki farktan hesaplanır."""
    return {
        "zaman": time.monotonic(),
        "cpu_usec": _cgroup_cpu_kullanim(),
        "cpu_siniri": _cgroup_cpu() or os.cpu_count(),
        "bellek": _cgroup_bellek("memory.current"),
        "bellek_siniri": _cgroup_bellek("memory.max") or _bellek_toplam(),
    }


def bilgiler(istek_adresi: str) -> dict:
    hipervizor = _oku("/sys/class/dmi/id/product_name")       # VirtualBox'ta "VirtualBox"
    uretici = _oku("/sys/class/dmi/id/sys_vendor")            # "innotek GmbH" (VirtualBox'ın üreticisi)
    cpu_siniri, bellek_siniri = _cgroup_cpu(), _cgroup_bellek("memory.max")
    bellek_kullanim = _cgroup_bellek("memory.current")
    vt = Path(ayarlar.VERITABANI)
    try:
        disk = os.statvfs(ayarlar.VERI_KLASORU)
        disk_bos, disk_toplam = disk.f_bavail * disk.f_frsize, disk.f_blocks * disk.f_frsize
    except OSError:
        disk_bos = disk_toplam = None
    afis_adet, afis_boyut = _klasor(os.environ.get("AFIS_KLASORU", "/afisler"), ".jpg")
    modeller = []
    for ad in ("tr_model.joblib", "imdb_model.joblib"):
        yol = Path(ayarlar.MODEL_KLASORU) / ad
        if yol.exists():
            modeller.append({"ad": ad, "boyut": _boyut(yol.stat().st_size),
                             "tarih": time.strftime("%d.%m.%Y %H:%M", time.localtime(yol.stat().st_mtime))})
    try:
        ip = socket.gethostbyname(socket.gethostname())
    except OSError:
        ip = None
    sayilar = {}
    try:
        with sqlite3.connect(f"file:{vt}?mode=ro", uri=True) as bag:
            sayilar = {"film": bag.execute("SELECT COUNT(*) FROM filmler").fetchone()[0],
                       "yorum": bag.execute("SELECT COUNT(*) FROM yorumlar").fetchone()[0],
                       "kullanici": bag.execute("SELECT COUNT(*) FROM yorumlar WHERE kaynak='kullanici'").fetchone()[0]}
    except sqlite3.Error:
        pass
    return {
        "fiziksel": {"hipervizor": hipervizor, "uretici": uretici},
        "vm": {
            "isletim_sistemi": _os_release("/host/os-release"),
            "cekirdek": platform.release(),
            "mimari": platform.machine(),
            "cpu": os.cpu_count(),
            "bellek": _boyut(_bellek_toplam()),
            "acik_kalma": _sure(_sanal_makine_uptime()),
        },
        "container": {
            "kimlik": socket.gethostname(),        # Docker, container kimliğinin ilk 12 hanesini ana makine adı yapar
            "ip": ip,
            "imaj": os.environ.get("UYGULAMA_IMAJI"),
            "isletim_sistemi": _os_release("/etc/os-release"),
            "acik_kalma": _sure(_container_uptime()),
            "surec_acik_kalma": _sure(time.time() - BASLANGIC),
            "cpu_siniri": cpu_siniri,
            "bellek_siniri": _boyut(bellek_siniri) if bellek_siniri else None,
            "bellek_kullanim": _boyut(bellek_kullanim),
            "bellek_orani": (bellek_kullanim / bellek_siniri) if bellek_kullanim and bellek_siniri else None,
            "kullanici": f"{os.getuid()} ({'root değil' if os.getuid() else 'root'})",
        },
        "uygulama": {
            "python": platform.python_version(),
            "paketler": {p: _surum(p) for p in ("flask", "gunicorn", "scikit-learn", "pandas", "pillow")},
            "erisim": istek_adresi,
        },
        "depolama": {
            "baglamalar": _baglama_noktalari(),
            "veritabani": _boyut(vt.stat().st_size) if vt.exists() else None,
            "disk_bos": _boyut(disk_bos), "disk_toplam": _boyut(disk_toplam),
            "afis_adet": afis_adet, "afis_boyut": _boyut(afis_boyut),
            "modeller": modeller,
        },
        "sayilar": sayilar,
    }
