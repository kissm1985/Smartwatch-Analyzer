# Verziótörténet

A VitalMart minden kiadása itt szerepel, a legújabb van elöl. A formátum a
[Keep a Changelog](https://keepachangelog.com/hu/1.1.0/) ajánlását követi, a verziószámozás
[szemantikus](https://semver.org/lang/hu/) (FŐ.MELLÉK.JAVÍTÓ). Az alkalmazás a Névjegy oldalon
ugyanezt a listát mutatja; a verziószám forrása a `pyproject.toml`.

## [1.3.0] – 2026-12-12 – Több európai referencia, olvashatóbb sötét mód

### Új
- Európai összehasonlítás az „Erősítő napok” kártyán: az azonos nemű és korú uniós felnőttek
  hány százaléka végez izomerősítő mozgást legalább heti két napon, és hányan teljesítik emellett
  a heti 150 perc aerob mozgást is (Eurostat EHIS 2019, `hlth_ehis_pe9e`, a WHO-ajánlás szerint).
- Minden olyan kártyán, amelyhez nincs hivatalos uniós adat (pl. alvás, nyugalmi pulzus, HRV,
  stressz, lépésszám), a riport ezt kiírja: „Ehhez a mérőszámhoz nincs hivatalos európai
  referenciaadat.” Becsült szám nem jelenik meg. A saját korábbi adatokhoz viszonyító kártyák
  (pl. „előző időszakhoz képest”, saját alapérték) nem kapnak ilyen sort.
- „Európai referenciaadatok forrásai” blokk a Módszertan alatt (HTML és PDF): adatkészlet, év,
  frissítés, letöltés dátuma, licenc.

### Változott
- Sötét és világos mód: minden szöveg eléri a WCAG 2.1 AA kontrasztot (4,5:1). Sötét módban
  világosabb teal alapszín sötét gombfelirattal és sötétebb kódblokk-háttér; világos módban
  minimálisan sötétebb teal, narancs, zöld és piros. A tulajdonos 2026-12-12-én jóváhagyta.
- A diagramok feliratai (tengelyek, jelmagyarázat) a téma szövegszíneit használják; világos
  módban eddig a Streamlit szürkéje csak 3,5:1 kontrasztú volt.

### Ellenőrzés
- A böngészős teszt minden oldalon, mindkét témában megméri minden látható szöveg – a
  diagramfeliratokat és a riportot is beleértve – kontrasztját; a képernyőképeket a CI eltárolja.

## [1.2.0] – 2026-12-11 – Európai összehasonlítás a riportkártyákon

### Új
- „Európai összehasonlítás” sor a riport kártyáin, a „Mit jelent?” és az „Indoklás” alatt: az
  azonos nemű és korú uniós felnőttek aránya a hivatalos Eurostat-felmérés (EHIS 2019, EU27)
  kategóriáiban, forrással és évszámmal. Érintett kártyák: heti aktív percek és testtömegindex.
- Új kártya: testtömegindex (BMI, legutóbbi) a Testösszetétel szakaszban.
- A nem és a születési év a személy profiljából (Beállítások → Személyek) jön; ha hiányzik, ha a
  nem „egyéb”, vagy ha a személy 18 év alatti, szám helyett rövid indoklás jelenik meg.
- Az adatok helyi fájlban vannak (`config/reference_eu.yaml`); a fejlesztői eszköz
  (`tools/fetch_eurostat_reference.py`) frissíti őket. Futás közben nincs hálózati kérés.

### Döntés
- A specifikáció „átlagot” kért; hivatalos, összeurópai, nem és kor szerinti átlag ezekre a
  mérőszámokra nem létezik, ezért a tulajdonos döntése alapján az Eurostat-arányok jelennek meg
  (2026-12-11). A többi kártyához nincs összehasonlítható referencia, ott a sor nem jelenik meg.

## [1.1.0] – 2026-12-10 – Új arculat, sötét mód, magyarázó riport

### Új
- Új arculat: egységes színpaletta (teal alapszín), egységes ikonkészlet (Material Symbols) a
  navigációban és az oldalcímekben, rendszerbetűkészlet; a paletta egyetlen fájlban van
  (`config/theme.yaml`); az arculatot a tulajdonos 2026-12-10-én jóváhagyta.
- Sötét mód: Beállítások → Megjelenés → Rendszer szerint / Világos / Sötét. A választás a helyi
  `settings.yaml`-ba kerül, így újraindítás után is megmarad.
- Verziószám az oldalsáv alján és új Névjegy oldal a verziótörténettel.
- Egészségügyi riport: „Hogyan olvasd ezt a riportot?” blokk (minősítések és bizonyossági
  szintek), szakaszonkénti bevezető, minden mutatónál „Mit jelent?” magyarázat és „Indoklás”
  (adatforrás, érvényes napok száma, számítási mód), minden megállapításnál a szabály indoklása.
- A HTML-riport sötét módban is olvasható (a felületen a választott témát követi).

### Változás
- A riport magyarázó szövegei a `config/rules.yaml`-ban vannak, szakmai felülvizsgálatra
  szorulóként jelölve; diagnosztikus megfogalmazást nem tartalmaznak.

## [1.0.2] – 2026-11-09 – Külső eszközök, kizárható források

### Új
- Az Apple-exportban egy iPhone- vagy alkalmazás-forrás alatt érkező külső eszközök (óra,
  karkötő, fülhallgató) adatai külön forrásként jelennek meg („‹forrás› › ‹eszköz›”).
- Beállítások → Források: bármely forrás kizárható az elemzésből; az adat megmarad.

### Javítás
- Egy korábbi óra pulzusadata nem számít többé iPhone-adatnak.

## [1.0.1] – 2026-11-08 – Indítás npm-mel, saját port, Garmin-javítás

### Új
- Indítás Node-projektként: `npm install`, `npm run dev` (a böngésző magától megnyílik).
- A felület saját portja 8610; foglaltság esetén a következő szabad portot használja.
- Sikertelen importnál a hibanaplóban a hiba helye és leírása is látszik (értékek nélkül).

### Javítás
- A valós Garmin FIT-fájlok (felhasználói profil ébredési / lefekvési idővel) miatti
  `TypeError` megszűnt; egy sérült FIT-fájl a több száz közül már nem állítja le az importot.

## [1.0.0] – 2026-11-08 – Első teljes kiadás (M9)

### Új
- Valós exporton végigtesztelt feldolgozás; `vitalmart diagnose` megosztható, értékek nélküli
  önellenőrző jelentéssel; `tools/benchmark.py` teljesítménymérés (1 GB-os export importja ~70 s).
- Teljes README: telepítés, adatvédelem, teljesítmény, hibaelhárítás.

### Javítás
- Ugyanannak az exportnak az újratöltése négyzetesen lassult (557 s → 11 s).

## [0.6.0] – 2026-11-08 – Haladó elemzés (M8)

### Új
- Események és annotációk, eltolásos (lag) korreláció, összehasonlító mód, saját nézetek
  (műszerfal), csak olvasható SQL-konzol.

## [0.5.0] – 2026-11-08 – Export (M7)

### Új
- PDF-riport tartalomjegyzékkel, XLSX / CSV / Parquet export adatszótárral, exporttörténet.

## [0.4.0] – 2026-11-08 – Egészségügyi riport (M6)

### Új
- Szabályalapú HTML-riport (szabálykatalógus, szekciók, ábrák) pillanatképekkel.

## [0.3.0] – 2026-11-08 – Elemző (M5)

### Új
- Szemantikus réteg és Elemző: mérőszámok, dimenziók, szűrők, 15 grafikontípus, mentett elemzések.

## [0.2.0] – 2026-11-08 – Származtatott mutatók és felület (M3–M4)

### Új
- Személyes alapvonal, z-pont, mozgóátlagok, alvásszabályosság, WHO-percek, adatminőségi
  ellenőrzések; Streamlit-felület (Áttekintés, Import, Adatminőség, Beállítások).

## [0.1.0] – 2026-11-08 – Import (M0–M2)

### Új
- Apple Health és Garmin Connect (JSON + FIT) import DuckDB-csillagsémába, háztartási
  személyek, idempotens és tranzakciós betöltés.
