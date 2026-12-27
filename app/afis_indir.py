"""Katalogdaki filmlerin afişlerini İngilizce Wikipedia'dan bir kez indirir (API anahtarı gerekmez).

Wikipedia'daki film afişleri "adil kullanım" (non-free) dosyalarıdır; telif hakları yapım şirketlerine
aittir. Bu yüzden afişler depoya eklenmez, yalnızca VM'deki afisler/ klasöründe tutulur ve sitenin
altında kaynak belirtilir.

Çalıştırma (VM'de, proje klasöründe):
    docker compose exec web python afis_indir.py
Var olan afişler atlanır; yeniden çalıştırmak güvenlidir.
"""
import io
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image, ImageEnhance, ImageFilter

import afis
import ayarlar

API = "https://en.wikipedia.org/w/api.php"
BASLIK = {"User-Agent": "FilmNabzi/1.0 (universite ders projesi; egitim amacli)"}

# Katalogdaki filmlerin Wikipedia madde adları (orijinal ad -> madde). Listede olmayan film
# (admin'in sonradan eklediği) için "orijinal ad + yıl + film" araması yapılır.
WIKI_MADDE = {
    "The Shawshank Redemption": "The Shawshank Redemption",
    "The Godfather": "The Godfather",
    "The Dark Knight": "The Dark Knight",
    "The Godfather Part II": "The Godfather Part II",
    "12 Angry Men": "12 Angry Men (1957 film)",
    "The Lord of the Rings: The Return of the King": "The Lord of the Rings: The Return of the King",
    "Schindler's List": "Schindler's List",
    "The Lord of the Rings: The Fellowship of the Ring": "The Lord of the Rings: The Fellowship of the Ring",
    "Pulp Fiction": "Pulp Fiction",
    "Il buono, il brutto, il cattivo": "The Good, the Bad and the Ugly",
    "Forrest Gump": "Forrest Gump",
    "The Lord of the Rings: The Two Towers": "The Lord of the Rings: The Two Towers",
    "Fight Club": "Fight Club",
    "Inception": "Inception",
    "Star Wars: Episode V - The Empire Strikes Back": "The Empire Strikes Back",
    "The Matrix": "The Matrix",
    "Goodfellas": "Goodfellas",
    "One Flew Over the Cuckoo's Nest": "One Flew Over the Cuckoo's Nest (film)",
    "Interstellar": "Interstellar (film)",
    "Se7en": "Seven (1995 film)",
    "La vita è bella": "Life Is Beautiful",
    "The Silence of the Lambs": "The Silence of the Lambs (film)",
    "Shichinin no samurai": "Seven Samurai",
    "Saving Private Ryan": "Saving Private Ryan",
    "The Green Mile": "The Green Mile (film)",
    "Cidade de Deus": "City of God (2002 film)",
    "Sen to Chihiro no kamikakushi": "Spirited Away",
    "Terminator 2: Judgment Day": "Terminator 2: Judgment Day",
    "Star Wars": "Star Wars (film)",
    "Back to the Future": "Back to the Future",
    "Gisaengchung": "Parasite (2019 film)",
    "The Pianist": "The Pianist (2002 film)",
    "Gladiator": "Gladiator (2000 film)",
    "The Lion King": "The Lion King",
    "Léon": "Léon: The Professional",
    "The Departed": "The Departed",
    "The Usual Suspects": "The Usual Suspects",
    "The Prestige": "The Prestige (film)",
    "Whiplash": "Whiplash (2014 film)",
    "Intouchables": "The Intouchables",
    "Casablanca": "Casablanca (film)",
    "Nuovo Cinema Paradiso": "Cinema Paradiso",
    "Rear Window": "Rear Window",
    "Alien": "Alien (film)",
    "Psycho": "Psycho (1960 film)",
    "Joker": "Joker (2019 film)",
    "Mononoke-hime": "Princess Mononoke",
    "City Lights": "City Lights",
    "Taxi Driver": "Taxi Driver",
    "A Clockwork Orange": "A Clockwork Orange (film)",
    "The Dark Knight Rises": "The Dark Knight Rises",
    "Avengers: Infinity War": "Avengers: Infinity War",
    "Avengers: Endgame": "Avengers: Endgame",
    "Memento": "Memento (film)",
    "Raiders of the Lost Ark": "Raiders of the Lost Ark",
    "Das Leben der Anderen": "The Lives of Others",
    "C'era una volta il West": "Once Upon a Time in the West",
    "Sunset Blvd.": "Sunset Boulevard (film)",
    "Paths of Glory": "Paths of Glory",
    "The Shining": "The Shining (film)",
    "The Great Dictator": "The Great Dictator",
    "Witness for the Prosecution": "Witness for the Prosecution (1957 film)",
    "Aliens": "Aliens (film)",
    "Amadeus": "Amadeus (film)",
    "Toy Story": "Toy Story",
    "Coco": "Coco (2017 film)",
    "Braveheart": "Braveheart",
    "Das Boot": "Das Boot",
    "Good Will Hunting": "Good Will Hunting",
    "Once Upon a Time in America": "Once Upon a Time in America",
    "Singin' in the Rain": "Singin' in the Rain",
    "Capharnaüm": "Capernaum (film)",
    "Toy Story 3": "Toy Story 3",
    "Star Wars: Episode VI - Return of the Jedi": "Return of the Jedi",
    "Eternal Sunshine of the Spotless Mind": "Eternal Sunshine of the Spotless Mind",
    "2001: A Space Odyssey": "2001: A Space Odyssey",
    "Reservoir Dogs": "Reservoir Dogs",
    "Jagten": "The Hunt (2012 film)",
    "Lawrence of Arabia": "Lawrence of Arabia (film)",
    "North by Northwest": "North by Northwest",
    "Vertigo": "Vertigo (film)",
    "Full Metal Jacket": "Full Metal Jacket",
    "Scarface": "Scarface (1983 film)",
    "To Kill a Mockingbird": "To Kill a Mockingbird (film)",
    "Oldeuboi": "Oldboy (2003 film)",
    "Up": "Up (2009 film)",
    "Heat": "Heat (1995 film)",
    "L.A. Confidential": "L.A. Confidential (film)",
    "Indiana Jones and the Last Crusade": "Indiana Jones and the Last Crusade",
    "Metropolis": "Metropolis (1927 film)",
    "Snatch": "Snatch (film)",
    "Ladri di biciclette": "Bicycle Thieves",
    "Inglourious Basterds": "Inglourious Basterds",
    "Django Unchained": "Django Unchained",
    "Citizen Kane": "Citizen Kane",
    "Le fabuleux destin d'Amélie Poulain": "Amélie",
    "Hotaru no haka": "Grave of the Fireflies",
    "Modern Times": "Modern Times (film)",
    "American Beauty": "American Beauty (1999 film)",
    "Requiem for a Dream": "Requiem for a Dream",
    "Ayla: The Daughter of War": "Ayla: The Daughter of War",
    "G.O.R.A.": "G.O.R.A.",
    "A.R.O.G.": "A.R.O.G.",
    "Eşkıya": "The Bandit (1996 film)",
    "Babam ve Oğlum": "My Father and My Son",
    "Dedemin İnsanları": "Dedemin İnsanları",
    "7. Koğuştaki Mucize": "Miracle in Cell No. 7 (2019 Turkish film)",
    "Yahşi Batı": "Yahşi Batı",
    "Kader": "Destiny (2006 film)",
    "Nefes: Vatan Sağolsun": "Nefes: Vatan Sağolsun",
    "Kynodontas": "Dogtooth (film)",
    "Sukkar banat": "Caramel (film)",
    "Ta'm-e gilas": "Taste of Cherry",
    "Gegen die Wand": "Head-On (film)",
    "Låt den rätte komma in": "Let the Right One In (film)",
    "Das weiße Band": "The White Ribbon",
    "Central do Brasil": "Central Station (film)",
    "Under the Skin": "Under the Skin (2013 film)",
    "Franklyn": "Franklyn",
    "Anamorph": "Anamorph (film)",
    "A fost sau n-a fost?": "12:08 East of Bucharest",
    "Los lunes al sol": "Mondays in the Sun",
    "Lakposhtha ham parvaz mikonand": "Turtles Can Fly",
    "The Straight Story": "The Straight Story",
    "Politiki kouzina": "A Touch of Spice",
    "La faute à Fidel!": "Blame It on Fidel",
    "Ben X": "Ben X",
    "Io non ho paura": "I'm Not Scared (film)",
    "Los cronocrímenes": "Timecrimes",
    "Le silence de Lorna": "Lorna's Silence",
    "La stanza del figlio": "The Son's Room",
    "Osama": "Osama (film)",
    "Whisky": "Whisky (film)",
    "Wilbur Wants to Kill Himself": "Wilbur Wants to Kill Himself",
    "Elementarteilchen": "The Elementary Particles (film)",
    "Sheitan": "Sheitan (film)",
    "Monsieur Ibrahim et les fleurs du Coran": "Monsieur Ibrahim",
    "Paranoid Park": "Paranoid Park (film)",
    "Waking Life": "Waking Life",
    "Sherrybaby": "Sherrybaby",
    "MirrorMask": "MirrorMask",
    "Død snø": "Dead Snow",
    "Heavenly Creatures": "Heavenly Creatures",
    "Everything Is Illuminated": "Everything Is Illuminated (film)",
    "Los amantes del Círculo Polar": "Lovers of the Arctic Circle",
    "2 Days in Paris": "2 Days in Paris",
    "Život je čudo": "Life Is a Miracle",
    "The Squid and the Whale": "The Squid and the Whale",
    "Le huitième jour": "The Eighth Day (1996 film)",
    "Sibirskiy tsiryulnik": "The Barber of Siberia",
    "Carandiru": "Carandiru (film)",
    "Le scaphandre et le papillon": "The Diving Bell and the Butterfly (film)",
    "Gomorra": "Gomorrah (film)",
    "Suntan": "Suntan (2016 film)",
    "Pleasure": "Pleasure (2021 film)",
    # --- Top 250'nin geri kalanı (Wikidata'dan; IMDb kimliğiyle eşlendi) ---
    "It's a Wonderful Life": "It's a Wonderful Life",
    "Kill Bill: The Whole Bloody Affair": "Kill Bill: The Whole Bloody Affair",
    "Seppuku": "Harakiri (1962 film)",
    "American History X": "American History X",
    "Spider-Man: Across the Spider-Verse": "Spider-Man: Across the Spider-Verse",
    "WALL·E": "WALL-E",
    "Apocalypse Now": "Apocalypse Now",
    "Dune: Part Two": "Dune: Part Two",
    "Spider-Man: Into the Spider-Verse": "Spider-Man: Into the Spider-Verse",
    "Tengoku to jigoku": "High and Low (1963 film)",
    "12th Fail": "12th Fail",
    "Kimi no na wa.": "Your Name",
    "3 Idiots": "3 Idiots",
    "Shingeki no Kyojin: The Last Attack": "Attack on Titan: The Last Attack",
    "Dr. Strangelove or: How I Learned to Stop Worrying and Love the Bomb": "Dr. Strangelove",
    "Wildwood": "Wildwood (film)",
    "The Odyssey": "The Odyssey (2026 film)",
    "Idi i smotri": "Come and See",
    "Incendies": "Incendies",
    "Ikiru": "Ikiru",
    "The Apartment": "The Apartment",
    "Double Indemnity": "Double Indemnity",
    "Taare Zameen Par": "Taare Zameen Par",
    "Jodaeiye Nader az Simin": "A Separation",
    "I Swear": "I Swear (film)",
    "Die Hard": "Die Hard",
    "M - Eine Stadt sucht einen Mörder": "M (1931 film)",
    "The Sting": "The Sting",
    "The Truman Show": "The Truman Show",
    "The Wolf of Wall Street": "The Wolf of Wall Street (2013 film)",
    "1917": "1917 (2019 film)",
    "Shutter Island": "Shutter Island (film)",
    "Der Untergang": "Downfall (2004 film)",
    "Green Book": "Green Book (film)",
    "Dangal": "Dangal (2016 film)",
    "Judgment at Nuremberg": "Judgment at Nuremberg",
    "Jurassic Park": "Jurassic Park",
    "Batman Begins": "Batman Begins",
    "Oppenheimer": "Oppenheimer (film)",
    "Per qualche dollaro in più": "For a Few Dollars More",
    "Suna no onna": "Woman in the Dunes",
    "There Will Be Blood": "There Will Be Blood",
    "Hamilton": "Hamilton (2020 film)",
    "Some Like It Hot": "Some Like It Hot",
    "The Father": "The Father (2020 film)",
    "The Sixth Sense": "The Sixth Sense",
    "All About Eve": "All About Eve",
    "The Kid": "The Kid (1921 film)",
    "Ran": "Ran (film)",
    "The Thing": "The Thing (1982 film)",
    "Prisoners": "Prisoners (2013 film)",
    "No Country for Old Men": "No Country for Old Men",
    "Casino": "Casino (1995 film)",
    "Top Gun: Maverick": "Top Gun: Maverick",
    "Kill Bill: Vol. 1": "Kill Bill: Volume 1",
    "El laberinto del fauno": "Pan's Labyrinth",
    "Unforgiven": "Unforgiven",
    "A Beautiful Mind": "A Beautiful Mind",
    "Hauru no ugoku shiro": "Howl's Moving Castle (film)",
    "Klaus": "Klaus (film)",
    "The Treasure of the Sierra Madre": "The Treasure of the Sierra Madre (film)",
    "Finding Nemo": "Finding Nemo",
    "Project Hail Mary": "Project Hail Mary (film)",
    "The Elephant Man": "The Elephant Man (1980 film)",
    "Yôjinbô": "Yojimbo",
    "The Great Escape": "The Great Escape (film)",
    "Gekijô-ban Kimetsu no Yaiba Mugen Jô-hen": "Demon Slayer: Kimetsu no Yaiba – The Movie: Infinity Castle",
    "Monty Python and the Holy Grail": "Monty Python and the Holy Grail",
    "Dial M for Murder": "Dial M for Murder",
    "El secreto de sus ojos": "The Secret in Their Eyes",
    "Gone with the Wind": "Gone with the Wind (film)",
    "Lock, Stock and Two Smoking Barrels": "Lock, Stock and Two Smoking Barrels",
    "Catch Me If You Can": "Catch Me If You Can",
    "Chinatown": "Chinatown (1974 film)",
    "V for Vendetta": "V for Vendetta (film)",
    "Dead Poets Society": "Dead Poets Society",
    "Inside Out": "Inside Out",
    "Harry Potter and the Deathly Hallows: Part 2": "Harry Potter and the Deathly Hallows – Part 2",
    "Trainspotting": "Trainspotting (film)",
    "Three Billboards Outside Ebbing, Missouri": "Three Billboards Outside Ebbing, Missouri",
    "La meglio gioventù": "The Best of Youth",
    "Barry Lyndon": "Barry Lyndon",
    "The Bridge on the River Kwai": "The Bridge on the River Kwai",
    "Rashômon": "Rashomon",
    "Ben-Hur": "Ben-Hur (1959 film)",
    "The Wild Robot": "The Wild Robot",
    "Hacksaw Ridge": "Hacksaw Ridge",
    "Warrior": "Warrior (2011 film)",
    "Ratatouille": "Ratatouille (film)",
    "Mad Max: Fury Road": "Mad Max: Fury Road",
    "Million Dollar Baby": "Million Dollar Baby",
    "Bacheha-ye aseman": "Children of Heaven (1997 film)",
    "Fargo": "Fargo (1996 film)",
    "Tonari no Totoro": "My Neighbor Totoro",
    "Gran Torino": "Gran Torino",
    "How to Train Your Dragon": "How to Train Your Dragon (2010 film)",
    "12 Years a Slave": "12 Years a Slave (film)",
    "Salinui chueok": "Memories of Murder",
    "Raging Bull": "Raging Bull",
    "The Grand Budapest Hotel": "The Grand Budapest Hotel",
    "Monsters, Inc.": "Monsters, Inc.",
    "Before Sunrise": "Before Sunrise",
    "Blade Runner": "Blade Runner",
    "Ford v Ferrari": "Ford v Ferrari",
    "Gone Girl": "Gone Girl (film)",
    "Jaws": "Jaws (film)",
    "Gekijô-ban Chensô Man Reze-hen": "Chainsaw Man – The Movie: Reze Arc",
    "In the Name of the Father": "In the Name of the Father",
    "Spider-Man: No Way Home": "Spider-Man: No Way Home",
    "Koe no katachi": "A Silent Voice (film)",
    "Relatos salvajes": "Wild Tales (film)",
    "The Gold Rush": "The Gold Rush",
    "Mary and Max.": "Mary and Max",
    "Sherlock Jr.": "Sherlock Jr.",
    "Rocky": "Rocky",
    "Pirates of the Caribbean: The Curse of the Black Pearl": "Pirates of the Caribbean: The Curse of the Black Pearl",
    "Logan": "Logan (film)",
    "The Deer Hunter": "The Deer Hunter",
    "Le salaire de la peur": "The Wages of Fear",
    "The General": "The General (1926 film)",
    "Maharaja": "Maharaja (2024 film)",
    "Mr. Smith Goes to Washington": "Mr. Smith Goes to Washington",
    "The Sound of Music": "The Sound of Music (film)",
    "Jai Bhim": "Jai Bhim (film)",
    "Tôkyô monogatari": "Tokyo Story",
    "La haine": "La Haine",
    "Spotlight": "Spotlight (film)",
    "The Terminator": "The Terminator",
    "The Best Years of Our Lives": "The Best Years of Our Lives",
    "Smultronstället": "Wild Strawberries (film)",
    "The Third Man": "The Third Man",
    "On the Waterfront": "On the Waterfront",
    "The Incredibles": "The Incredibles",
    "The Big Lebowski": "The Big Lebowski",
    "Hachi: A Dog's Tale": "Hachi: A Dog's Tale",
    "Before Sunset": "Before Sunset",
    "The Iron Giant": "The Iron Giant",
    "The Exorcist": "The Exorcist",
    "Room": "Room (2015 film)",
    "Hotel Rwanda": "Hotel Rwanda",
    "Platoon": "Platoon (film)",
    "Rush": "Rush (2013 film)",
    "La battaglia di Algeri": "The Battle of Algiers",
    "Det sjunde inseglet": "The Seventh Seal",
    "Stand by Me": "Stand by Me (film)",
    "The Wizard of Oz": "The Wizard of Oz",
    "Drishyam": "Drishyam (2015 film)",
    "La passion de Jeanne d'Arc": "The Passion of Joan of Arc",
    "Laapataa Ladies": "Laapataa Ladies",
}


def getir(url: str, deneme: int = 5) -> bytes:
    """İstek atar; Wikipedia "çok fazla istek" (429) derse bekleyip yeniden dener."""
    for i in range(deneme):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=BASLIK), timeout=30) as y:
                return y.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == deneme - 1:
                raise
            bekle = int(e.headers.get("Retry-After") or 0) or 5 * (i + 1)
            print(f"    sunucu yavaşlamamızı istedi, {bekle} sn bekleniyor")
            time.sleep(min(bekle, 60))


def api(**parametre) -> dict:
    parametre.update(format="json", formatversion="2")
    return json.loads(getir(API + "?" + urllib.parse.urlencode(parametre)))


def madde_bul(film) -> str | None:
    orj = film["orijinal_ad"] or film["ad"]
    if orj in WIKI_MADDE:
        return WIKI_MADDE[orj]
    sonuc = api(action="query", list="search", srsearch=f"{orj} {film['yil'] or ''} film", srlimit=1)
    bulunan = sonuc.get("query", {}).get("search", [])
    return bulunan[0]["title"] if bulunan else None


def afis_adresi(madde: str) -> tuple[str | None, str]:
    """Maddenin ana görselini (bilgi kutusundaki afiş) ve kısa açıklamasını döndürür."""
    sonuc = api(action="query", titles=madde, redirects=1, prop="pageimages|description",
                piprop="thumbnail", pithumbsize=500, pilicense="any")  # afişler "adil kullanım" dosyasıdır
    sayfa = (sonuc.get("query", {}).get("pages") or [{}])[0]
    return sayfa.get("thumbnail", {}).get("source"), sayfa.get("description", "")


def dikey_yap(resim: Image.Image) -> Image.Image:
    """Afiş 2:3'ten belirgin biçimde genişse (ör. yatay görsel) kırpılınca yazıları kesilir.
    Bunun yerine görseli, kendisinin bulanık ve koyulaştırılmış kopyasından oluşan 2:3 zeminin ortasına koyar."""
    g, y = resim.size
    if y / g >= 1.3:
        return resim
    yeni_g = max(g, 300)
    yeni_y = round(yeni_g * 1.5)
    olcek = max(yeni_g / g, yeni_y / y)
    zemin = resim.resize((round(g * olcek), round(y * olcek)))
    sol, ust = (zemin.width - yeni_g) // 2, (zemin.height - yeni_y) // 2
    zemin = zemin.crop((sol, ust, sol + yeni_g, ust + yeni_y)).filter(ImageFilter.GaussianBlur(18))
    zemin = ImageEnhance.Brightness(zemin).enhance(0.45)
    on = resim.resize((yeni_g, round(y * yeni_g / g)))
    zemin.paste(on, (0, (yeni_y - on.height) // 2))
    return zemin


def main() -> int:
    os.makedirs(afis.AFIS_KLASORU, exist_ok=True)
    bag = sqlite3.connect(os.path.join(ayarlar.VERI_KLASORU, "uygulama.db"))
    bag.row_factory = sqlite3.Row
    filmler = bag.execute("SELECT ad, orijinal_ad, yil FROM filmler ORDER BY id").fetchall()
    indirilen = atlanan = alinamayan = 0
    for film in filmler:
        hedef = os.path.join(afis.AFIS_KLASORU, afis.dosya_adi(film))
        if os.path.isfile(hedef):
            atlanan += 1
            continue
        try:
            madde = madde_bul(film)
            adres, aciklama = afis_adresi(madde) if madde else (None, "")
            # Yanlış maddeye düşmeyi yakala: açıklama bir filmden söz etmeli
            if not adres or not any(k in aciklama.lower() for k in ("film", "movie", "biopic")):
                print(f"  alınamadı: {film['ad']} (madde: {madde!r}, açıklama: {aciklama!r})")
                alinamayan += 1
                continue
            resim = dikey_yap(Image.open(io.BytesIO(getir(adres))).convert("RGB"))
            tampon = io.BytesIO()
            resim.save(tampon, "JPEG", quality=88, optimize=True)
            with open(hedef + ".tmp", "wb") as f:
                f.write(tampon.getvalue())
            os.replace(hedef + ".tmp", hedef)
            indirilen += 1
            print(f"  indirildi: {film['ad']} <- {madde} [{aciklama}] {resim.size[0]}x{resim.size[1]}, "
                  f"{len(tampon.getvalue()) // 1024} KB")
        except Exception as e:  # ağ hatası tek filmi etkilesin, betiği durdurmasın
            print(f"  hata: {film['ad']}: {e.__class__.__name__}: {e}")
            alinamayan += 1
        time.sleep(1.5)  # Wikipedia sunucularına nazik davran (hız sınırı)
    print(f"Bitti: {indirilen} indirildi, {atlanan} zaten vardı, {alinamayan} alınamadı.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
