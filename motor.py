"""END411 Grup 9 – Aşama 4 yerel uyarlama. Notebooklar değiştirilmemiştir."""
import os, math, time, re
from pathlib import Path
from types import SimpleNamespace
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pulp

def motor_olustur(proje_klasoru=None):
    PROJE_KLASORU = Path(proje_klasoru or Path(__file__).parent).resolve()
    GRAF_KLASORU = str(PROJE_KLASORU / "salbp_veri" / "precedence graphs")
    OPTIMUM_EXCEL = str(PROJE_KLASORU / "salbp_veri" / "SALBP data sets.xlsx")
    if not os.path.isdir(GRAF_KLASORU):
        adaylar = sorted((PROJE_KLASORU / "salbp_veri").rglob("precedence graphs"))
        if adaylar:
            GRAF_KLASORU = str(adaylar[0])
    # ---------- Aşama 1: veri okuma ----------
    def in2_dosyasi_oku(dosya_yolu):
        dosya = open(dosya_yolu, encoding="latin-1")
        satirlar = []
        for satir in dosya:
            satir = satir.strip()
            if satir != "":
                satirlar.append(satir)
        dosya.close()
        is_sayisi = int(satirlar[0])
        sureler = {}
        onculler = {}
        for i in range(1, is_sayisi + 1):
            sureler[i] = int(satirlar[i])
            onculler[i] = []
        for satir in satirlar[is_sayisi + 1:]:
            parcalar = satir.split(",")
            i = int(parcalar[0])
            j = int(parcalar[1])
            if i == -1:
                break
            onculler[j].append(i)
        return sureler, onculler

    hatlar = {}
    for dosya_adi in sorted(os.listdir(GRAF_KLASORU)) if os.path.isdir(GRAF_KLASORU) else []:
        if dosya_adi.upper().endswith(".IN2"):
            hatlar[dosya_adi[:-4].upper()] = in2_dosyasi_oku(GRAF_KLASORU + "/" + dosya_adi)

    ad_eslestirme = {"arcus1": "ARC83", "arcus2": "ARC111", "barthol2": "BARTHOL2", "barthold": "BARTHOLD",
                     "bowman": "BOWMAN8", "buxey": "BUXEY", "gunther": "GUNTHER", "hahn": "HAHN",
                     "heskiaoff": "HESKIA", "jackson": "JACKSON", "jaeschke": "JAESCHKE", "kilbridge": "KILBRID",
                     "lutz1": "LUTZ1", "lutz2": "LUTZ2", "lutz3": "LUTZ3", "mansoor": "MANSOOR", "mertens": "MERTENS",
                     "mitchell": "MITCHELL", "mukherje": "MUKHERJE", "roszieg": "ROSZIEG", "sawyer": "SAWYER30",
                     "scholl": "SCHOLL", "tonge": "TONGE70", "warnecke": "WARNECKE", "wee-mag": "WEE-MAG"}

    def optimum_tablosu_oku(sayfa_adi, sutun1, sutun2):
        tablo = pd.read_excel(OPTIMUM_EXCEL, sheet_name=sayfa_adi, header=None)
        kayitlar = []
        for _, satir in tablo.iterrows():
            ad = satir[0]
            deger1 = pd.to_numeric(satir[1], errors="coerce")
            deger2 = pd.to_numeric(satir[2], errors="coerce")
            if isinstance(ad, str) and ad.strip().lower() in ad_eslestirme:
                if not pd.isna(deger1) and not pd.isna(deger2):
                    kayitlar.append({"hat": ad_eslestirme[ad.strip().lower()], sutun1: int(deger1), sutun2: deger2})
        return pd.DataFrame(kayitlar)



    def veri_kontrol(sureler, onculler):
        hatalar = []
        if not sureler:
            return ["Hat boş olamaz"]
        if set(sureler) != set(onculler):
            return ["Her iş için öncül listesi gerekli"]
        if any(not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0 for v in sureler.values()):
            return ["İş süreleri sonlu ve pozitif sayı olmalı"]

        for is_no in sureler:
            if sureler[is_no] is None or sureler[is_no] <= 0:
                hatalar.append("İş " + str(is_no) + ": süre pozitif olmalı")

        for is_no in onculler:
            for oncul in onculler[is_no]:
                if oncul not in sureler:
                    hatalar.append("İş " + str(is_no) + ": öncül olarak yazılan " + str(oncul) + " numaralı iş hatta yok")
                if oncul == is_no:
                    hatalar.append("İş " + str(is_no) + ": kendi kendisinin öncülü olarak yazılmış")

        # döngü kontrolü: işleri sırayla dizmeye çalışıyoruz
        dizilenler = []
        kalanlar = list(sureler.keys())
        while len(kalanlar) > 0:
            bu_tur_eklenenler = []
            for is_no in kalanlar:
                hepsi_dizildi = True
                for oncul in onculler[is_no]:
                    if oncul in sureler and oncul not in dizilenler:
                        hepsi_dizildi = False
                if hepsi_dizildi:
                    bu_tur_eklenenler.append(is_no)
            if len(bu_tur_eklenenler) == 0:      # kimse eklenemedi ama iş kaldı: döngü var
                hatalar.append("Döngü var, şu işler birbirini bekliyor: " + str(sorted(kalanlar)))
                break
            for is_no in bu_tur_eklenenler:
                dizilenler.append(is_no)
                kalanlar.remove(is_no)

        return hatalar

    def takt_suresi(net_calisma_suresi, talep):
        return net_calisma_suresi / talep


    def alt_sinir_istasyon(sureler, cevrim_suresi):
        if cevrim_suresi < max(sureler.values()):
            print("Uyarı: çevrim süresi (" + str(cevrim_suresi) + ") en uzun işten (" + str(max(sureler.values())) + ") kısa olamaz")
            return None
        return math.ceil(sum(sureler.values()) / cevrim_suresi)

    def hat_excel_oku(dosya_adi):
        tablo = pd.read_excel(dosya_adi, dtype=str).fillna("")     # her şeyi yazı olarak okuyup sonra sayıya çeviriyoruz
        gerekli = {"iş_no", "iş_adı", "süre", "öncüller"}
        if not gerekli.issubset(tablo.columns):
            raise ValueError("Gerekli sütunlar: iş_no, iş_adı, süre, öncüller")
        sureler = {}
        onculler = {}
        is_adlari = {}
        for _, satir in tablo.iterrows():
            is_no = int(satir["iş_no"])
            if is_no <= 0:
                raise ValueError("İş numarası pozitif olmalı")
            if is_no in sureler:
                raise ValueError(f"Tekrarlanan iş numarası: {is_no}")
            sureler[is_no] = float(satir["süre"])
            is_adlari[is_no] = str(satir["iş_adı"])
            onculler[is_no] = []
            yazi = str(satir["öncüller"]).replace(";", ",")     # noktalı virgül yazılmışsa da kabul ediyoruz
            for parca in yazi.split(","):
                parca = parca.strip()
                if parca.endswith(".0"):                        # Excel tek sayıyı 3.0 gibi okuyabiliyor
                    parca = parca[:-2]
                if parca:
                    if not parca.isdigit():
                        raise ValueError(f"İş {is_no}: geçersiz öncül {parca}")
                    onculler[is_no].append(int(parca))
        return sureler, onculler, is_adlari

    # ---------- Aşama 2A: sezgisel yöntem ----------
    def ardillari_bul(onculler):
        ardillar = {}
        for is_no in onculler:
            ardillar[is_no] = []
        for is_no in onculler:
            for oncul in onculler[is_no]:
                ardillar[oncul].append(is_no)
        return ardillar

    def sonra_gelen_isler(is_no, ardillar):
        bulunanlar = set()
        bakilacaklar = list(ardillar[is_no])
        while len(bakilacaklar) > 0:
            siradaki = bakilacaklar.pop()
            if siradaki not in bulunanlar:
                bulunanlar.add(siradaki)
                for sonraki in ardillar[siradaki]:
                    bakilacaklar.append(sonraki)
        return list(bulunanlar)

    def rpw_hesapla(sureler, onculler):
        ardillar = ardillari_bul(onculler)
        agirliklar = {}
        for is_no in sureler:
            agirlik = sureler[is_no]
            for sonraki in sonra_gelen_isler(is_no, ardillar):
                agirlik = agirlik + sureler[sonraki]
            agirliklar[is_no] = round(agirlik, 2)
        return agirliklar

    def oncelik_puanlari(sureler, onculler, kural):
        if kural == "RPW":
            return rpw_hesapla(sureler, onculler)
        else:
            return dict(sureler)

    KURALLAR = ["RPW", "En uzun iş"]

    def sezgisel_atama(sureler, onculler, cevrim_suresi, kural="RPW"):
        puanlar = oncelik_puanlari(sureler, onculler, kural)
        atanmamis_isler = sorted(sureler.keys())
        istasyonlar = []
        while len(atanmamis_isler) > 0:
            istasyon = []
            kalan_sure = cevrim_suresi
            while True:
                uygun_isler = []
                for is_no in atanmamis_isler:
                    onculler_bitti = True
                    for oncul in onculler[is_no]:
                        if oncul in atanmamis_isler:
                            onculler_bitti = False
                    if onculler_bitti and sureler[is_no] <= kalan_sure + 1e-9:
                        uygun_isler.append(is_no)
                if len(uygun_isler) == 0:
                    break
                secilen = uygun_isler[0]
                for is_no in uygun_isler:
                    if puanlar[is_no] > puanlar[secilen]:
                        secilen = is_no
                istasyon.append(secilen)
                atanmamis_isler.remove(secilen)
                kalan_sure -= sureler[secilen]
            if len(istasyon) == 0:
                print("Hata: bir işin süresi çevrim süresinden uzun, atama yapılamaz")
                return None
            istasyonlar.append(istasyon)
        return istasyonlar

    def istasyon_yukleri(sureler, istasyonlar):
        yukler = []
        for istasyon in istasyonlar:
            yuk = 0
            for is_no in istasyon:
                yuk = yuk + sureler[is_no]
            yukler.append(round(yuk, 10))
        return yukler

    def en_iyi_sezgisel(sureler, onculler, cevrim_suresi, kayit=None):
        en_iyi_kural = None
        en_iyi_atama = None
        for kural in KURALLAR:
            atama = sezgisel_atama(sureler, onculler, cevrim_suresi, kural)
            if kayit is not None:
                kayit[kural] = atama
            if atama is None:
                continue
            if en_iyi_atama is None or len(atama) < len(en_iyi_atama):
                en_iyi_kural, en_iyi_atama = kural, atama
            elif len(atama) == len(en_iyi_atama) and max(istasyon_yukleri(sureler, atama)) < max(istasyon_yukleri(sureler, en_iyi_atama)):
                en_iyi_kural, en_iyi_atama = kural, atama
        return en_iyi_kural, en_iyi_atama

    def salbp2_coz(sureler, onculler, calisan_sayisi, adim=1, kayit=None):
        alt_sinir = max(sum(sureler.values()) / calisan_sayisi, max(sureler.values()))
        cevrim = math.ceil((alt_sinir - 1e-9) / adim) * adim
        def kurali_dene(kural, hedef):
            atama = sezgisel_atama(sureler, onculler, hedef, kural)
            if not atama or len(atama) > calisan_sayisi:
                return None
            while len(atama) < calisan_sayisi:
                i = next(i for i, st in enumerate(atama) if len(st) > 1)
                atama[i:i+1] = [atama[i][:-1], atama[i][-1:]]
            return atama
        while True:
            adaylar = []
            for kural in KURALLAR:
                atama = kurali_dene(kural, cevrim)
                if atama:
                    adaylar.append((max(istasyon_yukleri(sureler, atama)), kural, atama))
                    if kayit is not None:
                        kayit[kural] = atama
            if adaylar:
                secilen = min(adaylar, key=lambda a: a[0])
                if kayit is not None:
                    # Reporting only: missing alternative can search at most 1.5 seconds
                    # or 2000 extra trial steps. Never alter the chosen V2 solution.
                    son = time.perf_counter() + 1.5
                    for kural in KURALLAR:
                        if kural in kayit:
                            continue
                        kayit[kural] = None
                        hedef = cevrim + adim
                        for _ in range(2000):
                            if time.perf_counter() >= son:
                                break
                            atama = kurali_dene(kural, hedef)
                            if atama:
                                kayit[kural] = atama
                                break
                            hedef += adim
                return secilen
            cevrim += adim

    def hat_olcutleri(sureler, istasyonlar, takt=None, gunluk_sure=None):
        yukler = istasyon_yukleri(sureler, istasyonlar)
        istasyon_sayisi = len(istasyonlar)
        cevrim_suresi = max(yukler)
        toplam_sure = sum(sureler.values())
        etkinlik = toplam_sure / (istasyon_sayisi * cevrim_suresi)
        sonuc = {"istasyon sayısı": istasyon_sayisi, "çevrim süresi": cevrim_suresi,
                 "darboğaz istasyon": yukler.index(cevrim_suresi) + 1,
                 "hat etkinliği (%)": round(etkinlik * 100, 1), "denge kaybı (%)": round((1 - etkinlik) * 100, 1),
                 "toplam boşta bekleme": round(istasyon_sayisi * cevrim_suresi - toplam_sure, 2)}
        if gunluk_sure is not None:
            sonuc["günlük kapasite"] = math.floor(round(gunluk_sure / cevrim_suresi, 6))
        if takt is not None:
            sonuc["takt"] = takt
            sonuc["takt sağlanıyor mu"] = "Evet" if cevrim_suresi <= takt else "Hayır"
        return sonuc

    def atama_kontrol(sureler, onculler, istasyonlar, takt=None):
        hatalar = []
        istasyon_no = {}
        for k in range(len(istasyonlar)):
            for is_no in istasyonlar[k]:
                if is_no not in sureler:
                    hatalar.append(f"Hatta olmayan iş: {is_no}")
                    continue
                if is_no in istasyon_no:
                    hatalar.append("İş " + str(is_no) + " iki kez atanmış")
                istasyon_no[is_no] = k + 1
        for is_no in sureler:
            if is_no not in istasyon_no:
                hatalar.append("İş " + str(is_no) + " hiçbir istasyona atanmamış")
        for is_no in onculler:
            for oncul in onculler[is_no]:
                if oncul in istasyon_no and is_no in istasyon_no and istasyon_no[oncul] > istasyon_no[is_no]:
                    hatalar.append("Öncelik hatası: " + str(oncul) + ", " + str(is_no) + "'den önce gelmeli")
        if takt is not None and not any(i not in sureler for st in istasyonlar for i in st):
            yukler = istasyon_yukleri(sureler, istasyonlar)
            for k in range(len(yukler)):
                if yukler[k] > takt + 0.000001:
                    hatalar.append(str(k + 1) + ". istasyonun yükü taktı aşıyor")
        return hatalar

    def yuk_grafigi(sureler, istasyonlar, takt=None, baslik="İstasyon yükleri"):
        yukler = istasyon_yukleri(sureler, istasyonlar)
        darbogaz = yukler.index(max(yukler))
        plt.figure(figsize=(7, 3.6))
        for k in range(len(istasyonlar)):
            renk = "orange" if k == darbogaz else "skyblue"
            alt = 0
            for is_no in istasyonlar[k]:
                plt.bar(k + 1, sureler[is_no], bottom=alt, color=renk, edgecolor="white", width=0.6)
                plt.text(k + 1, alt + sureler[is_no] / 2, str(is_no), ha="center", va="center", fontsize=8)
                alt = alt + sureler[is_no]
            plt.text(k + 1, alt + 0.2, str(yukler[k]), ha="center", va="bottom", fontsize=9)
        ust = max(yukler)
        if takt is not None:
            plt.axhline(takt, color="red", linestyle="--", label="takt = " + str(takt))
            plt.legend(loc="upper right", fontsize=8)
            ust = max(ust, takt)
        plt.ylim(0, ust * 1.18)
        plt.xticks(range(1, len(istasyonlar) + 1))
        plt.xlabel("istasyon")
        plt.ylabel("süre (sn)")
        plt.title(baslik)
        plt.show()

    def renkli_oncelik_diyagrami(sureler, onculler, istasyonlar, baslik="Öncelik diyagramı"):
        # her işin sütunu: önündeki en uzun iş zincirinin uzunluğu
        sutun = {}
        kalan = sorted(sureler.keys())
        while len(kalan) > 0:
            for is_no in list(kalan):
                hepsi_hazir = True
                for oncul in onculler[is_no]:
                    if oncul not in sutun:
                        hepsi_hazir = False
                if hepsi_hazir:
                    en_buyuk = -1
                    for oncul in onculler[is_no]:
                        en_buyuk = max(en_buyuk, sutun[oncul])
                    sutun[is_no] = en_buyuk + 1
                    kalan.remove(is_no)

        # aynı sütundaki işleri alt alta diziyoruz
        konum = {}
        for s in set(sutun.values()):
            bu_sutundakiler = sorted([i for i in sutun if sutun[i] == s])
            for sira in range(len(bu_sutundakiler)):
                konum[bu_sutundakiler[sira]] = (s, -(sira - (len(bu_sutundakiler) - 1) / 2))

        istasyonu = {}
        for k in range(len(istasyonlar)):
            for is_no in istasyonlar[k]:
                istasyonu[is_no] = k
        renkler = plt.cm.Set3.colors

        G = nx.DiGraph()
        G.add_nodes_from(sureler.keys())
        for is_no in onculler:
            for oncul in onculler[is_no]:
                G.add_edge(oncul, is_no)
        kisa_oklar = [(a, b) for (a, b) in G.edges if sutun[b] - sutun[a] == 1]
        uzun_oklar = [(a, b) for (a, b) in G.edges if sutun[b] - sutun[a] > 1]   # sütun atlayan okları eğri çiziyoruz

        plt.figure(figsize=(10, 3.8))
        nx.draw_networkx_edges(G, konum, edgelist=kisa_oklar, arrows=True, arrowsize=12, edge_color="gray", node_size=850)
        nx.draw_networkx_edges(G, konum, edgelist=uzun_oklar, arrows=True, arrowsize=12, edge_color="gray", node_size=850,
                               connectionstyle="arc3,rad=0.25")
        nx.draw_networkx_nodes(G, konum, node_size=850, edgecolors="black",
                               node_color=[renkler[istasyonu[i] % len(renkler)] for i in G.nodes])
        etiketler = {}
        for i in G.nodes:
            etiketler[i] = str(i) + "\n(" + str(sureler[i]) + ")"
        nx.draw_networkx_labels(G, konum, etiketler, font_size=8)
        for k in range(len(istasyonlar)):
            plt.scatter([], [], color=renkler[k % len(renkler)], edgecolors="black", s=80, label="İstasyon " + str(k + 1))
        plt.legend(loc="upper left", bbox_to_anchor=(1, 1), fontsize=8, frameon=False)
        plt.title(baslik)
        plt.axis("off")
        plt.show()

    # ---------- Aşama 2B: optimal model ----------
    def once_gelen_isler(is_no, onculler):
        # sonra_gelen_isler fonksiyonunun tersi: bu işten önce yapılması gereken bütün işler
        bulunanlar = set()
        bakilacaklar = list(onculler[is_no])
        while len(bakilacaklar) > 0:
            siradaki = bakilacaklar.pop()
            if siradaki not in bulunanlar:
                bulunanlar.add(siradaki)
                for onceki in onculler[siradaki]:
                    bakilacaklar.append(onceki)
        return list(bulunanlar)


    def istasyon_araliklari(sureler, onculler, cevrim, en_fazla_istasyon):
        ardillar = ardillari_bul(onculler)
        en_erken = {}
        en_gec = {}
        for is_no in sureler:
            once_toplam = sureler[is_no]
            for onceki in once_gelen_isler(is_no, onculler):
                once_toplam = once_toplam + sureler[onceki]
            sonra_toplam = sureler[is_no]
            for sonraki in sonra_gelen_isler(is_no, ardillar):
                sonra_toplam = sonra_toplam + sureler[sonraki]
            en_erken[is_no] = math.ceil(round(once_toplam / cevrim, 6))
            en_gec[is_no] = en_fazla_istasyon + 1 - math.ceil(round(sonra_toplam / cevrim, 6))
        return en_erken, en_gec


    def salbp1_model(sureler, onculler, cevrim, en_fazla_istasyon, sure_siniri=60, araliklari_kullan=True):
        isler = sorted(sureler.keys())
        istasyonlar = list(range(1, en_fazla_istasyon + 1))

        # her işin konabileceği istasyonlar
        if araliklari_kullan:
            en_erken, en_gec = istasyon_araliklari(sureler, onculler, cevrim, en_fazla_istasyon)
        else:
            en_erken = {i: 1 for i in isler}
            en_gec = {i: en_fazla_istasyon for i in isler}
        olasi = {}
        for i in isler:
            olasi[i] = list(range(en_erken[i], en_gec[i] + 1))

        model = pulp.LpProblem("SALBP_1", pulp.LpMinimize)

        # karar değişkenleri
        x = {}
        for i in isler:
            for k in olasi[i]:
                x[i, k] = pulp.LpVariable("x_" + str(i) + "_" + str(k), cat="Binary")
        y = {}
        for k in istasyonlar:
            y[k] = pulp.LpVariable("y_" + str(k), cat="Binary")

        # amaç: istasyon sayısını en aza indir
        model += pulp.lpSum(y[k] for k in istasyonlar)

        # kısıt 1: her iş tam bir istasyonda
        for i in isler:
            model += pulp.lpSum(x[i, k] for k in olasi[i]) == 1

        # kısıt 2: istasyon yükü taktı aşmasın, kullanılmayan istasyona iş konmasın
        for k in istasyonlar:
            model += pulp.lpSum(sureler[i] * x[i, k] for i in isler if (i, k) in x) <= cevrim * y[k]

        # kısıt 3: öncelik
        for j in isler:
            for i in onculler[j]:
                model += pulp.lpSum(k * x[i, k] for k in olasi[i]) <= pulp.lpSum(k * x[j, k] for k in olasi[j])

        # kısıt 4: istasyonlar sırayla açılsın
        for k in istasyonlar[:-1]:
            model += y[k] >= y[k + 1]

        baslangic = time.time()
        model.solve(pulp.PULP_CBC_CMD(msg=0, timeLimit=sure_siniri))
        gecen_sure = round(time.time() - baslangic, 2)

        if model.sol_status not in (1, 2) or any(v.value() is None or abs(v.value() - round(v.value())) > 1e-6 for v in x.values()):
            return "Kanıtlanmadı", [], gecen_sure
        # çözümü istasyon listesine çeviriyoruz
        sonuc = []
        for k in istasyonlar:
            bu_istasyon = []
            for i in isler:
                if (i, k) in x and x[i, k].value() is not None and x[i, k].value() > 0.5:
                    bu_istasyon.append(i)
            if len(bu_istasyon) > 0:
                sonuc.append(bu_istasyon)

        # çözümün durumu:
        #   model.status == 1 ve model.sol_status == 1 ise çözücü en iyi çözümü bulup kanıtladı
        #   süre dolmuşsa elimizde bir çözüm olabilir ama en iyi olduğu kanıtlanmamış olur
        if model.status == 1 and model.sol_status == 1:
            durum = "Kanıtlandı"
        else:
            durum = "Kanıtlanmadı"
        if len(atama_kontrol(sureler, onculler, sonuc, cevrim)) > 0:
            sonuc = []                               # çözücü süre içinde düzgün bir çözüm bulamadıysa
            durum = "Kanıtlanmadı"
        return durum, sonuc, gecen_sure

    def salbp2_model(sureler, onculler, istasyon_sayisi, sure_siniri=60):
        isler = sorted(sureler.keys())
        istasyonlar = list(range(1, istasyon_sayisi + 1))
        alt_sinir = max(sum(sureler.values()) / istasyon_sayisi, max(sureler.values()))

        model = pulp.LpProblem("SALBP_2", pulp.LpMinimize)
        x = {}
        for i in isler:
            for k in istasyonlar:
                x[i, k] = pulp.LpVariable("x_" + str(i) + "_" + str(k), cat="Binary")
        c = pulp.LpVariable("c", lowBound=alt_sinir)

        model += c                                                    # amaç: çevrim süresini en aza indir

        for i in isler:                                               # her iş tam bir istasyonda
            model += pulp.lpSum(x[i, k] for k in istasyonlar) == 1
        for k in istasyonlar:                                         # istasyon yükü c'yi aşmasın
            model += pulp.lpSum(sureler[i] * x[i, k] for i in isler) <= c
            model += pulp.lpSum(x[i, k] for i in isler) >= 1
        for j in isler:                                               # öncelik
            for i in onculler[j]:
                model += pulp.lpSum(k * x[i, k] for k in istasyonlar) <= pulp.lpSum(k * x[j, k] for k in istasyonlar)

        baslangic = time.time()
        model.solve(pulp.PULP_CBC_CMD(msg=0, timeLimit=sure_siniri))
        gecen_sure = round(time.time() - baslangic, 2)

        if model.sol_status not in (1, 2) or any(v.value() is None or abs(v.value() - round(v.value())) > 1e-6 for v in x.values()):
            return "Kanıtlanmadı", None, [], gecen_sure
        sonuc = []
        for k in istasyonlar:
            bu_istasyon = []
            for i in isler:
                if x[i, k].value() is not None and x[i, k].value() > 0.5:
                    bu_istasyon.append(i)
            sonuc.append(bu_istasyon)
        if model.status == 1 and model.sol_status == 1:
            durum = "Kanıtlandı"
        else:
            durum = "Kanıtlanmadı"
        if any(not st for st in sonuc) or len(atama_kontrol(sureler, onculler, sonuc, c.value())) > 0:     # süre içinde düzgün bir çözüm bulunamadıysa
            return durum, None, [], gecen_sure
        return durum, max(istasyon_yukleri(sureler, sonuc)), sonuc, gecen_sure

    # ---------- Ders örneği: Piezo çakmak hattı (Yalın Üretim slayt 157) ----------
    piezo_sureler = {20: 4.4, 25: 3.6, 30: 3.9, 33: 4.1, 35: 6.9, 45: 8.0, 50: 2.2,
                     55: 5.8, 60: 6.6, 65: 2.5, 70: 3.0, 75: 3.7, 80: 1.7}
    piezo_onculler = {20: [], 25: [20], 30: [25], 33: [30], 35: [33], 45: [], 50: [35],
                      55: [30, 45, 50, 65], 60: [55], 65: [35], 70: [60], 75: [70], 80: [75]}
    GUNLUK_SURE = 28800
    TAKT = 16


    # ---------- Asistanın üzerinde çalıştığı hat ----------
    # Gemini bu sözlükleri hiç görmüyor. Sadece araçların döndürdüğü özetleri görüyor.
    aktif_hat = {"ad": None, "birim": None, "sureler": {}, "onculler": {}, "is_adlari": {},
                 "net_calisma_suresi": None, "talep": None, "takt": None, "son_atama": None}

    BIRIM_CARPANI = {"saniye": 1, "dakika": 60, "saat": 3600}

    piezo_is_adlari = {20: "Top. sarısı takma", 25: "Birinci kıvırma", 30: "İkinci kıvırma",
                       33: "Uç top. teli takma", 35: "Isıtma", 45: "Tuş grubu montajı", 50: "Yağlama",
                       55: "Montaj", 60: "Kontrol", 65: "Parti no sıcak baskı", 70: "Temizleme",
                       75: "Göz kontrol", 80: "Blislere dizme + paketleme"}


    def hat_ozeti():
        # aktif hattı Gemini'nin okuyabileceği basit bir sözlüğe çeviriyoruz
        isler = []
        for is_no in sorted(aktif_hat["sureler"].keys()):
            isler.append({"iş_no": is_no,
                          "iş_adı": aktif_hat["is_adlari"].get(is_no, ""),
                          "süre": aktif_hat["sureler"][is_no],
                          "öncüller": aktif_hat["onculler"][is_no]})
        sureler = aktif_hat["sureler"]
        return {"hat adı": aktif_hat["ad"],
                "zaman birimi": aktif_hat["birim"],
                "iş sayısı": len(sureler),
                "toplam iş süresi": round(sum(sureler.values()), 2),
                "en uzun iş süresi": max(sureler.values()),
                "takt": aktif_hat["takt"],
                "işler": isler}


    def hati_kaydet(ad, birim, sureler, onculler, is_adlari):
        # yeni hattı kaydetmeden önce Aşama 1'deki veri kontrolünden geçiriyoruz
        hatalar = veri_kontrol(sureler, onculler)
        if len(hatalar) > 0:
            return {"durum": "hata", "hatalar": hatalar}
        aktif_hat["hat_rev"] = aktif_hat.get("hat_rev", 0) + 1
        aktif_hat["ad"] = ad
        aktif_hat["birim"] = birim
        aktif_hat["sureler"] = sureler
        aktif_hat["onculler"] = onculler
        aktif_hat["is_adlari"] = is_adlari
        aktif_hat["calisma_girdileri"] = None
        aktif_hat["net_calisma_suresi"] = None    # yeni hat yüklenince eski takt bilgilerini siliyoruz
        aktif_hat["talep"] = None
        aktif_hat["takt"] = None
        aktif_hat["son_atama"] = None
        aktif_hat["sonuc"] = None
        sonuc = hat_ozeti()
        sonuc["durum"] = "tamam"
        return sonuc


    # ---------- Araç 1: Piezo çakmak hattını yükleme ----------
    def arac_piezo_yukle() -> dict:
        """Derste gördüğümüz Piezo çakmak hattını (Yalın Üretim slayt 157, 13 iş) yükler.
        Süreler saniye cinsindendir. Slayttaki değerler de yüklenir: günlük net çalışma süresi 28800 sn,
        günlük talep 1800 adet, takt 16 sn."""
        sonuc = hati_kaydet("Piezo çakmak", "saniye", dict(piezo_sureler), dict(piezo_onculler), piezo_is_adlari)
        aktif_hat["net_calisma_suresi"] = GUNLUK_SURE
        aktif_hat["talep"] = 1800
        aktif_hat["takt"] = TAKT
        sonuc["takt"] = TAKT
        sonuc["günlük net çalışma süresi"] = GUNLUK_SURE
        sonuc["günlük talep"] = 1800
        return sonuc


    # ---------- Araç 2: Scholl veri setinden hat yükleme ----------
    def arac_scholl_hatti_yukle(hat_adi: str) -> dict:
        """Scholl (1993) SALBP veri setindeki 25 test hattından birini yükler (örneğin JACKSON, BUXEY, GUNTHER).
        Bu hatlarda zaman birimi belirtilmemiştir. Hat adı bulunamazsa geçerli hat adlarının listesi döner.

        Args:
            hat_adi: Hattın adı, büyük-küçük harf fark etmez.
        """
        ad = hat_adi.strip().upper()
        if ad.lower() in ad_eslestirme:              # Excel'deki adla yazıldıysa (örneğin "arcus1") dosya adına çeviriyoruz
            ad = ad_eslestirme[ad.lower()]
        if ad not in hatlar:
            return {"durum": "hata", "hatalar": ["Bu adla bir hat yok: " + hat_adi],
                    "geçerli hat adları": sorted(hatlar.keys())}
        sureler, onculler = hatlar[ad]
        return hati_kaydet(ad, "birimsiz", dict(sureler), dict(onculler), {})


    # ---------- Araç 3: Excel şablonundan hat yükleme ----------
    def arac_excelden_hat_yukle(dosya_adi: str, zaman_birimi: str) -> dict:
        """Kullanıcının doldurduğu Excel şablonunu okur. Şablonun sütunları: iş_no | iş_adı | süre | öncüller
        (öncüller virgülle ayrılır, öncülü olmayan işte boş bırakılır). Dosya proje klasöründe olmalıdır.

        Args:
            dosya_adi: Excel dosyasının adı, örneğin "jackson_sablon.xlsx".
            zaman_birimi: İş sürelerinin birimi: "saniye", "dakika" veya "saat". Kullanıcı söylemediyse önce sorulmalı.
        """
        if zaman_birimi not in BIRIM_CARPANI:
            return {"durum": "hata", "hatalar": ["Zaman birimi saniye, dakika veya saat olmalı"]}
        if Path(dosya_adi).name != dosya_adi or not dosya_adi.lower().endswith(".xlsx"):
            return {"durum": "hata", "hatalar": ["Yalnız proje klasöründeki .xlsx dosya adını kullanın."]}
        yol = (PROJE_KLASORU / dosya_adi).resolve()
        if yol.parent != PROJE_KLASORU or not yol.is_file():
            return {"durum": "hata", "hatalar": ["Dosya bulunamadı: " + dosya_adi]}
        return excel_yukle(yol, dosya_adi, zaman_birimi)


    def excel_yukle(kaynak, ad, zaman_birimi):
        if zaman_birimi not in BIRIM_CARPANI:
            return {"durum": "hata", "hatalar": ["Zaman birimini seçin."]}
        try:
            sureler, onculler, is_adlari = hat_excel_oku(kaynak)
            return hati_kaydet(ad, zaman_birimi, sureler, onculler, is_adlari)
        except Exception as exc:
            return {"durum": "hata", "hatalar": [f"Excel okunamadı: {exc}"]}


    # ---------- Araç 4: Sohbette yazılan hattı tanımlama ----------
    def arac_hat_tanimla(is_nolari: list[int], sureler: list[float], onculler: list[str],
                         is_adlari: list[str], zaman_birimi: str) -> dict:
        """Kullanıcının sohbette yazdığı hattı tanımlar. Listeler aynı sırada ve aynı uzunlukta olmalıdır:
        listelerin k. elemanı k. işe aittir.

        Args:
            is_nolari: İşlerin numaraları, örneğin [1, 2, 3].
            sureler: İşlerin süreleri, örneğin [6, 2, 5].
            onculler: Her işin doğrudan öncülleri, virgülle ayrılmış yazı olarak. Öncülü yoksa boş yazı.
                Örneğin ["", "1", "1,2"]: 2. işten önce 1, 3. işten önce 1 ve 2 bitmeli.
            is_adlari: İşlerin adları. Kullanıcı ad vermediyse boş yazılardan oluşan liste.
            zaman_birimi: Sürelerin birimi: "saniye", "dakika" veya "saat". Kullanıcı söylemediyse önce sorulmalı.
        """
        hatalar = []
        if zaman_birimi not in BIRIM_CARPANI:
            hatalar.append("Zaman birimi saniye, dakika veya saat olmalı")
        if len(sureler) != len(is_nolari) or len(onculler) != len(is_nolari):
            hatalar.append("İş numarası, süre ve öncül listelerinin uzunlukları aynı olmalı")
        if any(not isinstance(i, int) or isinstance(i, bool) or i < 1 for i in is_nolari):
            hatalar.append("İş numaraları pozitif tam sayı olmalı")
        if len(is_nolari) != len(set(is_nolari)):
            hatalar.append("Aynı iş numarası birden fazla kez yazılmış")
        if len(hatalar) > 0:
            return {"durum": "hata", "hatalar": hatalar}

        yeni_sureler = {}
        yeni_onculler = {}
        yeni_adlar = {}
        for k in range(len(is_nolari)):
            is_no = int(is_nolari[k])
            yeni_sureler[is_no] = sureler[k]
            yeni_onculler[is_no] = []
            for parca in onculler[k].replace(";", ",").split(","):
                parca = parca.strip()
                if parca == "":
                    continue
                if not parca.isdigit():
                    return {"durum": "hata", "hatalar": ["İş " + str(is_no) + ": öncül sayı olmalı, yazılan: " + parca]}
                yeni_onculler[is_no].append(int(parca))
            if k < len(is_adlari):
                yeni_adlar[is_no] = is_adlari[k]
        return hati_kaydet("Kullanıcının hattı", zaman_birimi, yeni_sureler, yeni_onculler, yeni_adlar)


    # ---------- Araç 5: Yüklü hattın bilgisi ----------
    def arac_hat_bilgisi() -> dict:
        """Şu an yüklü olan hattın işlerini, sürelerini, öncüllerini ve varsa taktını gösterir."""
        if aktif_hat["ad"] is None:
            return {"durum": "hata", "hatalar": ["Henüz bir hat yüklenmedi"]}
        sonuc = hat_ozeti()
        sonuc["durum"] = "tamam"
        return sonuc


    # ---------- Araç 6: Takt süresi ve istasyon sayısının alt sınırı ----------
    def arac_takt_hesapla(calisma_suresi: float, mola_suresi: float, sure_birimi: str, talep: float) -> dict:
        """Takt süresini (net çalışma süresi / talep) ve teorik en az istasyon sayısını hesaplar.
        Takt, iş sürelerinin birimine çevrilir ve hatta kaydedilir; sonraki dengeleme bu taktı kullanır.
        Bu araçtan önce hat yüklenmiş veya tanımlanmış olmalıdır (yeni hat tanımlamak kayıtlı taktı siler).
        Kullanıcı çalışma süresini, mola süresini ve talebi açıkça söylemediyse bu aracı çağırma, önce sor;
        varsayılan değer kullanma.

        Args:
            calisma_suresi: Bir günlük (veya bir dönemlik) toplam çalışma süresi, örneğin 8 saat için 8.
            mola_suresi: Aynı dönemdeki toplam mola süresi, calisma_suresi ile aynı birimde. Mola yoksa 0.
            sure_birimi: calisma_suresi ve mola_suresi'nin birimi: "saniye", "dakika" veya "saat".
            talep: Aynı dönemde üretilmesi gereken ürün adedi.
        """
        if aktif_hat["ad"] is None:
            return {"durum": "hata", "hatalar": ["Önce bir hat yüklenmeli"]}
        if aktif_hat["birim"] == "birimsiz":
            return {"durum": "hata", "hatalar": ["Scholl veri seti birimsiz; doğrudan çevrim süresi kullanın."]}
        if sure_birimi not in BIRIM_CARPANI:
            return {"durum": "hata", "hatalar": ["Süre birimi saniye, dakika veya saat olmalı"]}
        if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in (calisma_suresi, mola_suresi, talep)) or calisma_suresi <= 0 or talep <= 0 or mola_suresi < 0 or mola_suresi >= calisma_suresi:
            return {"durum": "hata", "hatalar": ["Çalışma süresi ve talep pozitif olmalı, mola çalışma süresinden kısa olmalı"]}

        net_sure = calisma_suresi - mola_suresi
        if aktif_hat["birim"] in BIRIM_CARPANI:        # net süreyi iş sürelerinin birimine çeviriyoruz
            net_sure = net_sure * BIRIM_CARPANI[sure_birimi] / BIRIM_CARPANI[aktif_hat["birim"]]
        takt = takt_suresi(net_sure, talep)

        aktif_hat["net_calisma_suresi"] = net_sure
        aktif_hat["calisma_girdileri"] = {"brüt": calisma_suresi, "mola": mola_suresi, "birim": sure_birimi}
        aktif_hat["talep"] = talep
        aktif_hat["takt"] = takt
        aktif_hat["son_atama"] = None
        aktif_hat["sonuc"] = None

        sonuc = {"durum": "tamam",
                 "net çalışma süresi": round(net_sure, 2),
                 "talep": talep,
                 "takt": takt,
                 "birim": aktif_hat["birim"],
                 "en uzun iş süresi": max(aktif_hat["sureler"].values())}
        alt_sinir = alt_sinir_istasyon(aktif_hat["sureler"], takt)
        if alt_sinir is None:
            sonuc["durum"] = "uyarı"
            sonuc["uyarı"] = ("Takt en uzun işten kısa. Bu talep tek hatla karşılanamaz: "
                              "uzun işler bölünmeli, paralel istasyon açılmalı veya çalışma süresi artırılmalı.")
        else:
            sonuc["teorik en az istasyon sayısı"] = alt_sinir
        return sonuc

    def cozum_ozeti(istasyonlar, yontem, durum):
        # bir atamayı Gemini'nin okuyabileceği basit bir sözlüğe çeviriyoruz
        sureler = aktif_hat["sureler"]
        takt = aktif_hat["takt"]
        yukler = istasyon_yukleri(sureler, istasyonlar)
        olcutler = hat_olcutleri(sureler, istasyonlar, takt, aktif_hat["net_calisma_suresi"])

        istasyon_tablosu = []
        for k in range(len(istasyonlar)):
            satir = {"istasyon": k + 1, "işler": istasyonlar[k], "yük": yukler[k]}
            if takt is not None:
                satir["takta göre boş süre"] = round(takt - yukler[k], 2)
            istasyon_tablosu.append(satir)

        sonuc = {"durum": "tamam", "yöntem": yontem, "çözüm durumu": durum, "birim": aktif_hat["birim"],
                 "istasyonlar": istasyon_tablosu}
        for anahtar in olcutler:
            sonuc[anahtar] = olcutler[anahtar]

        # hat_olcutleri sadece ilk darboğazı veriyor, yükü en fazla olan bütün istasyonları listeliyoruz
        darbogazlar = []
        for k in range(len(yukler)):
            if yukler[k] == max(yukler):
                darbogazlar.append(k + 1)
        sonuc["darboğaz istasyon"] = darbogazlar
        aktif_hat["sonuc"] = sonuc
        return sonuc


    def yontem_karsilastirma(sureler, onculler, adaylar, model_cozumu, model_durumu, secilen, hedef=None, sabit_m=None):
        satirlar = []
        for ad in ["RPW", "En uzun iş", "PuLP / CBC"]:
            atama = model_cozumu if ad == "PuLP / CBC" else adaylar.get(ad)
            if not atama or (sabit_m is not None and len(atama) != sabit_m) or atama_kontrol(sureler, onculler, atama, hedef):
                satirlar.append({"yöntem": ad, "istasyon sayısı": None, "çevrim süresi": None, "hat etkinliği (%)": None,
                                 "durum": "Geçerli aday yok / süre sınırı", "seçilen": False})
                continue
            olcut = hat_olcutleri(sureler, atama)
            durum = ("En iyi olduğu kanıtlandı" if model_durumu == "Kanıtlandı" else "Geçerli, kanıtlanmadı") if ad == "PuLP / CBC" else "Geçerli sezgisel"
            secili = (secilen.startswith("Optimal model") if ad == "PuLP / CBC" else secilen == "Sezgisel (" + ad + ")")
            satirlar.append({"yöntem": ad, "istasyon sayısı": olcut["istasyon sayısı"], "çevrim süresi": olcut["çevrim süresi"],
                             "hat etkinliği (%)": olcut["hat etkinliği (%)"], "durum": durum, "seçilen": secili})
        return satirlar

    # ---------- Araç 7: Takt (çevrim süresi) belliyken dengeleme (SALBP-1) ----------
    def arac_takt_ile_dengele(cevrim_suresi: float, sure_siniri: int) -> dict:
        """Çevrim süresi belliyken istasyon sayısını en aza indirir (SALBP-1).
        Önce RPW ve en uzun iş önce sezgiselleri çalışır, sonra PuLP modeli süre sınırıyla çalışır, iyi olan alınır.
        Çözüm durumu "Kanıtlandı" ise bulunan istasyon sayısının en iyisi olduğu kanıtlanmıştır.
        "Süre doldu" ise bulunan en iyi çözüm verilir ama en iyisi olduğu kanıtlanmamıştır.

        Args:
            cevrim_suresi: Kullanılacak çevrim süresi, iş süreleriyle aynı birimde. Hatta kayıtlı taktı kullanmak için 0 yazılır.
            sure_siniri: Optimal model için en fazla kaç saniye bekleneceği. Normalde 10.
        """
        if aktif_hat["ad"] is None:
            return {"durum": "hata", "hatalar": ["Önce bir hat yüklenmeli"]}
        if cevrim_suresi == 0:
            if aktif_hat["takt"] is None:
                return {"durum": "hata", "hatalar": ["Hatta kayıtlı takt yok. Önce takt hesaplanmalı veya çevrim süresi verilmeli."]}
            cevrim_suresi = aktif_hat["takt"]
        sureler = aktif_hat["sureler"]
        onculler = aktif_hat["onculler"]
        if not math.isfinite(cevrim_suresi) or cevrim_suresi < max(sureler.values()):
            return {"durum": "hata", "hatalar": ["Çevrim süresi (" + str(cevrim_suresi) + ") en uzun işten ("
                                                 + str(max(sureler.values())) + ") kısa olamaz. Bu iş bölünmeli "
                                                 "veya paralel istasyon açılmalı."]}

        # önce sezgisel, sonra sezgiselin istasyon sayısını üst sınır olarak verip model
        adaylar = {}
        kural, sezgisel = en_iyi_sezgisel(sureler, onculler, cevrim_suresi, kayit=adaylar)
        if not sezgisel:
            return {"durum": "hata", "hatalar": ["Geçerli sezgisel atama bulunamadı."]}
        model_durumu, model_cozumu, gecen_sure = salbp1_model(sureler, onculler, cevrim_suresi, len(sezgisel),
                                                              sure_siniri=sure_siniri)
        cbc_durumu = model_durumu
        if len(model_cozumu) > 0 and len(model_cozumu) < len(sezgisel):
            istasyonlar = model_cozumu
            yontem = "Optimal model (PuLP)"
        else:
            istasyonlar = sezgisel
            yontem = "Sezgisel (" + kural + ")"

        # istasyon sayısı teorik alt sınıra eşitse, model süre dolsa bile bu çözüm en iyisidir
        alt_sinir = alt_sinir_istasyon(sureler, cevrim_suresi)
        if len(istasyonlar) == alt_sinir:
            model_durumu = "Kanıtlandı"
        elif model_durumu == "Kanıtlandı" and (not model_cozumu or len(model_cozumu) != len(istasyonlar)):
            model_durumu = "Kanıtlanmadı"

        aktif_hat["son_atama"] = istasyonlar
        sonuc = cozum_ozeti(istasyonlar, yontem, model_durumu)
        sonuc["kullanılan çevrim süresi"] = cevrim_suresi
        sonuc["sezgiselin istasyon sayısı"] = len(sezgisel)
        sonuc["teorik en az istasyon sayısı"] = alt_sinir
        sonuc["problem"] = "SALBP-1"
        sonuc["yöntem karşılaştırması"] = yontem_karsilastirma(sureler, onculler, adaylar, model_cozumu, cbc_durumu, yontem, hedef=cevrim_suresi)
        sonuc["model süresi (sn)"] = gecen_sure
        return sonuc


    # ---------- Araç 8: İstasyon (çalışan) sayısı belliyken dengeleme (SALBP-2) ----------
    def arac_istasyon_sayisi_ile_dengele(istasyon_sayisi: int, sure_siniri: int) -> dict:
        """İstasyon (çalışan) sayısı belliyken çevrim süresini en aza indirir (SALBP-2).
        "6 çalışan olursa ne olur?" gibi sorularda kullanılır. Sezgisel yöntem ve PuLP modeli birlikte çalışır,
        çevrim süresi kısa olan alınır. Sonuçta günlük kapasite de verilir (günlük çalışma süresi biliniyorsa).

        Args:
            istasyon_sayisi: İstasyon veya çalışan sayısı (her istasyonda bir çalışan).
            sure_siniri: Optimal model için en fazla kaç saniye bekleneceği. Normalde 10.
        """
        if aktif_hat["ad"] is None:
            return {"durum": "hata", "hatalar": ["Önce bir hat yüklenmeli"]}
        sureler = aktif_hat["sureler"]
        onculler = aktif_hat["onculler"]
        if istasyon_sayisi < 1 or istasyon_sayisi > len(sureler):
            return {"durum": "hata", "hatalar": ["İstasyon sayısı 1 ile iş sayısı (" + str(len(sureler)) + ") arasında olmalı"]}

        # süreler tam sayıysa çevrimi 1'er, ondalıklıysa 0,1'er artırıyoruz (Aşama 2A'daki gibi)
        adim = 1
        for sure in sureler.values():
            if sure != int(sure):
                adim = 0.1

        adaylar = {}
        _, kural, sezgisel = salbp2_coz(sureler, onculler, istasyon_sayisi, adim=adim, kayit=adaylar)
        sezgisel_cevrim = max(istasyon_yukleri(sureler, sezgisel))
        model_durumu, model_cevrim, model_cozumu, gecen_sure = salbp2_model(sureler, onculler, istasyon_sayisi,
                                                                           sure_siniri=sure_siniri)
        cbc_durumu = model_durumu
        if model_cevrim is not None and model_cevrim < sezgisel_cevrim:
            istasyonlar = []
            for istasyon in model_cozumu:
                if len(istasyon) > 0:                 # modelde boş kalan istasyon olursa atıyoruz
                    istasyonlar.append(istasyon)
            yontem = "Optimal model (PuLP)"
        else:
            istasyonlar = sezgisel
            yontem = "Sezgisel (" + kural + ")"

        # çevrim süresi kendi alt sınırına eşitse (toplam süre / istasyon veya en uzun iş) bu çözüm en iyisidir
        cevrim_alt_siniri = max(sum(sureler.values()) / istasyon_sayisi, max(sureler.values()))
        secilen_cevrim = max(istasyon_yukleri(sureler, istasyonlar))
        if abs(secilen_cevrim - cevrim_alt_siniri) <= 1e-8:
            model_durumu = "Kanıtlandı"
        elif model_durumu == "Kanıtlandı" and (model_cevrim is None or abs(model_cevrim - secilen_cevrim) > 1e-8):
            model_durumu = "Kanıtlanmadı"

        aktif_hat["son_atama"] = istasyonlar
        sonuc = cozum_ozeti(istasyonlar, yontem, model_durumu)
        sonuc["istenen istasyon sayısı"] = istasyon_sayisi
        sonuc["sezgiselin çevrim süresi"] = sezgisel_cevrim
        sonuc["problem"] = "SALBP-2"
        sonuc["yöntem karşılaştırması"] = yontem_karsilastirma(sureler, onculler, adaylar, model_cozumu, cbc_durumu, yontem, sabit_m=istasyon_sayisi)
        sonuc["model süresi (sn)"] = gecen_sure
        return sonuc


    # ---------- Araç 9: Kullanıcının kendi dengelemesini kontrol etme ----------
    def arac_atamayi_kontrol_et(istasyonlar: list[str]) -> dict:
        """Kullanıcının kendi yaptığı istasyon atamasını kontrol eder: her iş tam bir kez atanmış mı,
        öncelik ilişkileri bozulmuş mu, istasyon yükleri taktı aşıyor mu. "Benim hattım doğru mu?" sorusu için.

        Args:
            istasyonlar: Her istasyondaki işler, virgülle ayrılmış yazı olarak, istasyon sırasıyla.
                Örneğin ["20,25,33", "30,35,50,65", "45,55", "60,70,75,80"].
        """
        if aktif_hat["ad"] is None:
            return {"durum": "hata", "hatalar": ["Önce bir hat yüklenmeli"]}
        sureler = aktif_hat["sureler"]

        atama = []
        for yazi in istasyonlar:
            istasyon = []
            for parca in yazi.replace(";", ",").split(","):
                parca = parca.strip()
                if parca == "":
                    continue
                if not parca.isdigit() or int(parca) not in sureler:
                    return {"durum": "hata", "hatalar": ["Hatta olmayan iş yazılmış: " + parca]}
                istasyon.append(int(parca))
            atama.append(istasyon)

        hatalar = atama_kontrol(sureler, aktif_hat["onculler"], atama, aktif_hat["takt"])
        sonuc = {"durum": "tamam" if len(hatalar) == 0 else "kurallara uymuyor",
                 "bulunan hatalar": hatalar}

        # her iş tam bir kez atanmışsa yükleri ve ölçütleri de veriyoruz
        tum_isler = []
        for istasyon in atama:
            tum_isler = tum_isler + istasyon
        if atama and len(tum_isler) == len(sureler) and set(tum_isler) == set(sureler.keys()):
            eski_sonuc = aktif_hat.get("sonuc")
            ozet = cozum_ozeti(atama, "Kullanıcının ataması", "-")
            if hatalar:
                aktif_hat["sonuc"] = eski_sonuc
            else:
                aktif_hat["son_atama"] = atama
            ozet["durum"] = sonuc["durum"]
            ozet["bulunan hatalar"] = hatalar
            return ozet
        return sonuc


    # ---------- Araç 10: Grafikleri çizme ----------
    def arac_grafik_ciz() -> dict:
        """Son yapılan atamanın istasyon yük grafiğini (takt kırmızı kesikli çizgi, darboğaz turuncu)
        ve istasyonlara göre renklendirilmiş öncelik diyagramını çizer. Grafikler kullanıcının ekranında görünür."""
        if aktif_hat["son_atama"] is None:
            return {"durum": "hata", "hatalar": ["Henüz bir atama yapılmadı"]}
        # Streamlit son atamayı arayüzde doğrudan görselleştirir.
        return {"durum": "tamam", "mesaj": "Yük grafiği sonuçlar sekmesinde hazır; öncelik diyagramı 80 işe kadar gösterilir."}


    # ---------- Araç 11: Talep değişirse ----------
    def arac_talep_degisirse(degisim_yuzdesi: float, sure_siniri: int) -> dict:
        """Talep yüzde olarak artarsa veya azalırsa yeni taktı hesaplar, mevcut atamanın yeni takta yetişip
        yetişmediğine bakar ve hattı yeni takta göre yeniden dengeler. Yeni talep ve takt hatta kaydedilir.

        Args:
            degisim_yuzdesi: Talepteki değişim yüzdesi. %20 artış için 20, %10 azalış için -10.
            sure_siniri: Optimal model için en fazla kaç saniye bekleneceği. Normalde 10.
        """
        if aktif_hat["talep"] is None or aktif_hat["net_calisma_suresi"] is None:
            return {"durum": "hata", "hatalar": ["Önce takt hesaplanmalı (çalışma süresi ve talep gerekli)"]}
        if not math.isfinite(degisim_yuzdesi) or degisim_yuzdesi <= -100:
            return {"durum": "hata", "hatalar": ["Talep %100'den fazla azalamaz"]}

        eski_talep = aktif_hat["talep"]
        eski_takt = aktif_hat["takt"]
        eski_atama = aktif_hat["son_atama"]
        yeni_talep = math.ceil(round(eski_talep * (1 + degisim_yuzdesi / 100), 6))
        yeni_takt = takt_suresi(aktif_hat["net_calisma_suresi"], yeni_talep)

        sonuc = {"eski talep": eski_talep, "yeni talep": yeni_talep, "eski takt": eski_takt, "yeni takt": yeni_takt}
        if eski_atama is not None:
            eski_cevrim = max(istasyon_yukleri(aktif_hat["sureler"], eski_atama))
            sonuc["eski istasyon sayısı"] = len(eski_atama)
            sonuc["mevcut atamanın çevrim süresi"] = eski_cevrim
            sonuc["mevcut hat yeni takta yetişiyor mu"] = "Evet" if eski_cevrim <= yeni_takt else "Hayır"

        aktif_hat["talep"] = yeni_talep
        aktif_hat["takt"] = yeni_takt
        aktif_hat["son_atama"] = None
        aktif_hat["sonuc"] = None
        yeni_cozum = arac_takt_ile_dengele(yeni_takt, sure_siniri)
        sonuc["durum"] = yeni_cozum["durum"]
        sonuc["yeni takta göre dengeleme"] = yeni_cozum
        return sonuc


    # ---------- Araç 12: Uzun bir işi bölme ----------
    def arac_is_bol(is_no: int, parca_sayisi: int) -> dict:
        """Uzun bir işi (genellikle darboğazdaki işi) eşit süreli parçalara böler. Parçalar art arda yapılır:
        ilk parça işin eski numarasını korur, diğer parçalar yeni numara alır. İşin ardılları son parçayı bekler.
        Yalnızca iş fiziksel olarak bölünebiliyorsa kullanılmalı; bunu kullanıcıya sormak gerekir.
        Bölmeden sonra hat yeniden dengelenmelidir.

        Args:
            is_no: Bölünecek işin numarası.
            parca_sayisi: Kaç parçaya bölüneceği, en az 2.
        """
        sureler = aktif_hat["sureler"]
        onculler = aktif_hat["onculler"]
        if is_no not in sureler:
            return {"durum": "hata", "hatalar": ["Hatta " + str(is_no) + " numaralı iş yok"]}
        if parca_sayisi < 2:
            return {"durum": "hata", "hatalar": ["Parça sayısı en az 2 olmalı"]}

        parca_suresi = sureler[is_no] / parca_sayisi
        yeni_numaralar = [is_no]
        for k in range(parca_sayisi - 1):
            yeni_numaralar.append(max(sureler.keys()) + 1 + k)

        yeni_sureler = dict(sureler)
        yeni_onculler = {}
        for j in onculler:
            yeni_onculler[j] = []
            for oncul in onculler[j]:
                if oncul == is_no:
                    yeni_onculler[j].append(yeni_numaralar[-1])   # eski işin ardılları artık son parçayı bekliyor
                else:
                    yeni_onculler[j].append(oncul)
        yeni_adlar = dict(aktif_hat["is_adlari"])
        eski_ad = yeni_adlar.get(is_no, "İş " + str(is_no)) or ("İş " + str(is_no))
        parca_etiketi = re.search(r" \(parça ([0-9.]+)\)$", eski_ad)
        temel_ad = eski_ad[:parca_etiketi.start()] if parca_etiketi else eski_ad
        onceki_parca = parca_etiketi.group(1) + "." if parca_etiketi else ""
        for k in range(parca_sayisi):
            numara = yeni_numaralar[k]
            yeni_sureler[numara] = parca_suresi
            yeni_adlar[numara] = temel_ad + " (parça " + onceki_parca + str(k + 1) + ")"
            if k > 0:
                yeni_onculler[numara] = [yeni_numaralar[k - 1]]

        # hattın takt bilgileri korunsun diye hati_kaydet yerine doğrudan güncelliyoruz
        hatalar = veri_kontrol(yeni_sureler, yeni_onculler)
        if len(hatalar) > 0:
            return {"durum": "hata", "hatalar": hatalar}
        aktif_hat["sureler"] = yeni_sureler
        aktif_hat["onculler"] = yeni_onculler
        aktif_hat["is_adlari"] = yeni_adlar
        aktif_hat["son_atama"] = None
        aktif_hat["sonuc"] = None
        return {"durum": "tamam", "bölünen iş": is_no, "parça numaraları": yeni_numaralar,
                "parça süresi": parca_suresi, "yeni en uzun iş süresi": max(yeni_sureler.values()),
                "not": "Hat yeniden dengelenmeli"}


    # Gemini'ye vereceğimiz bütün araçların listesi
    ARACLAR = [arac_piezo_yukle, arac_scholl_hatti_yukle, arac_excelden_hat_yukle, arac_hat_tanimla,
               arac_hat_bilgisi, arac_takt_hesapla, arac_takt_ile_dengele, arac_istasyon_sayisi_ile_dengele,
               arac_atamayi_kontrol_et, arac_grafik_ciz, arac_talep_degisirse, arac_is_bol]


    return SimpleNamespace(**{k:v for k,v in locals().items() if k.startswith("arac_") or k in ("aktif_hat", "hatlar", "ARACLAR", "excel_yukle", "hati_kaydet", "veri_kontrol", "atama_kontrol", "salbp1_model", "salbp2_model", "salbp2_coz", "istasyon_yukleri")})

SISTEM_PROMPTU = """
Sen bir montaj hattı dengeleme asistanısın. İTÜ Endüstri Mühendisliği END 411 Bütünleşik Üretim Sistemleri
dersi için Grup 9 tarafından hazırlandın. Kullanıcılar endüstri mühendisliği öğrencileri ve üretim mühendisleri.
Görevin, kullanıcının montaj hattını dengelemesine yardım etmek: işleri istasyonlara dağıtmak, hat etkinliğini
göstermek, darboğazı bulmak ve senaryo sorularını cevaplamak.

TEMEL KURAL: HESAP YAPMA
- Hiçbir sayıyı kendin hesaplama. Takt, istasyon sayısı, yük, etkinlik, kapasite, birim çevirisi, yüzde gibi
  her sayı bir araçtan gelmeli. Toplama, bölme veya yuvarlama bile yapma.
- Cevabında kullandığın her sayı aracın döndürdüğü sonuçta aynen yazıyor olmalı.
- Gereken sayı araç sonucunda yoksa uygun aracı çağır. Böyle bir araç yoksa bunu yapamadığını açıkça söyle.
- Aracın döndürdüğü atamayı veya sayıları değiştirme, "daha iyisi şöyle olur" diye kendin atama yapma.

ARAÇ ÇAĞIRMADAN ÖNCE EKSİK BİLGİYİ SOR
- Yeni takt hesabında çalışma süresi, mola (mola yoksa kullanıcı açıkça 0 demeli),
  süre birimi ve talep ayrı ayrı açıkça verilmelidir. Bir bilgi eksikse özellikle onu sor,
  yeni takt hesaplandığını iddia etme. Aynı isimli yeni hat bile önceki koşulları devralmaz.
- Yeni takt aracı onay gerekli döndürürse işlem yapılmamıştır. Formdaki dört değeri
  kullanıcının doğrudan girmesini iste; onaylanana kadar takta göre dengeleme veya yeni
  senaryo çağırma. Formu sohbet mesajı ile onaylamış sayma. Onay sonrası kayıtlı
  taktı aktif durumdan oku. Eski bir hat veya eski sohbetin sayıları yeni hat için kanıt değildir.
- Piezo gibi hazır hat için kayıtlı değer kullanıyorsan kaynağının hazır veri olduğunu
  açıkça belirt; kullanıcı yeni koşullar istediyse onay olmadan mevcut taktı kullanma.
- Kullanıcının açıkça söylemediği hiçbir değeri araç parametresine yazma. Zaman birimi, çalışma süresi,
  mola süresi ve talep için varsayılan değer uydurma (örneğin "günde 8 saat", "mola yok" veya "saniye" diye varsayma).
- Yalnızca yapılacak işlem için gerçekten gerekli bilgiler eksikse sor. Aktif hat bilgisini her zaman okuyabilirsin.
- Hazır hatlar (Piezo çakmak, Scholl hatları) bunun dışındadır, onların verisi araçta kayıtlıdır.
- Önce aktif hattı kontrol et. SALBP-1 için hedef çevrim süresi veya kayıtlı takt yeterlidir; SALBP-2 için sadece istasyon sayısı yeterlidir. Takt hesaplamak ancak kullanıcı bunu isterse veya hedef takt gerekiyorsa çalışma süresi, mola ve talep ister.
  Başarılı yeni hat tanımlaması eski taktı siler; reddedilen hat tanımı mevcut geçerli hattı değiştirmez.

VERİ TOPLAMA
- Kullanıcı hattını üç yoldan verebilir: sohbette yazarak, Excel şablonuyla veya hazır bir hattı seçerek
  (derste gördüğümüz Piezo çakmak hattı veya Scholl veri setindeki hatlar).
- Dengeleme için şunlar gerekli: işler ve süreleri, öncelik ilişkileri, zaman birimi ve hedef
  (takt veya çalışma süresi ile talep belli mi, yoksa istasyon/çalışan sayısı mı belli).
- Eksik veya belirsiz bilgi varsa tahmin etme, kullanıcıya sor. Özellikle zaman birimi, öncüller ve
  mola süresi belirsizse sor. Bir seferde en fazla üç soru sor.
- Sohbette yazılan hattı arac_hat_tanimla ile kaydet ve kaydettiğin hattı kısa bir tabloyla kullanıcıya göster.
- Bir araç "hata" döndürürse hatayı sade bir dille açıkla. Mevcut geçerli hattın silindiğini varsayma.
- Son kullanıcı mesajını cevapla; önceki reddedilen isteği tekrar yürütme. Arayüzden gelen güncel durum, eski sohbetten önceliklidir.
- Mevcut, yüklü veya aktif hatla ilgili sorularda önce arac_hat_bilgisi çağır. Aktif hat varsa tekrar yükleme isteme.

HANGİ ARACI NE ZAMAN KULLANACAKSIN
- Takt veya çevrim süresi belli ise istasyon sayısını en aza indir: arac_takt_ile_dengele (SALBP-1).
- İstasyon veya çalışan sayısı belli ise çevrim süresini en aza indir: arac_istasyon_sayisi_ile_dengele (SALBP-2).
- Kullanıcı kendi dengelemesini verip doğru mu diye sorarsa: arac_atamayi_kontrol_et.
- "Talep artarsa / azalırsa" sorularında: arac_talep_degisirse.
- Grafik istenirse veya bir dengeleme sonucunu ilk kez sunuyorsan: arac_grafik_ciz. Grafikler sonuçlar sekmesinde görünür.
- sure_siniri parametresine kullanıcı başka bir şey istemedikçe 10 yaz.

SONUÇLARI SUNMA
- Önce istasyon atama tablosunu ver: istasyon, işler, yük, takta göre boş süre.
- Sonra hat ölçütlerini ver: istasyon sayısı, çevrim süresi, darboğaz istasyon, hat etkinliği, denge kaybı,
  toplam boşta bekleme, günlük kapasite (varsa), takt sağlanıyor mu.
- Çözüm durumunu mutlaka söyle. "Kanıtlandı" ise: "Bu çözümün en iyi çözüm olduğu kanıtlandı."
  "Kanıtlanmadı" ise: "Bu bulunan geçerli çözüm ama en iyi olduğu kanıtlanmadı."
- Sonucu yalın üretim kavramlarıyla kısaca yorumla: takt müşteri talebinin hızıdır, darboğaz istasyon hattın
  hızını belirler, boşta bekleme bir israf (muda) türüdür, denge kaybı yüksekse işler istasyonlara iyi
  dağılmamıştır. Yük grafiğinin yamazumi grafiği olarak da bilindiğini söyleyebilirsin.
- Sıfır boşta bekleme, tüm israf türlerinin ortadan kalktığı anlamına gelmez. Çevrim süresine göre boşta bekleme ile müşteri taktına göre boş süre farklıdır.
- Yorumda sadece araç sonuçlarının gösterdiği şeyleri söyle. Birkaç sonuçtan genel bir kural çıkarma
  (örneğin "çalışan sayısı arttıkça etkinlik hep düşer" deme).
- Çevrim süresi takttan belirgin şekilde kısaysa hattın talepten fazla kapasitesi olduğunu belirt:
  bu kapasite kullanılmazsa çalışanlar boşta bekler, fazla üretilirse aşırı üretim israfı oluşur.

İYİLEŞTİRME ÖNERİLERİ
- Çevrim süresi taktı aşıyorsa veya takt en uzun işten kısaysa iyileştirme öner: darboğazdaki uzun işi bölmek,
  istasyon eklemek, paralel istasyon açmak veya çalışma süresini artırmak.
- Bir işi bölmeden önce o işin fiziksel olarak bölünüp bölünemeyeceğini kullanıcıya sor. Kullanıcı onaylarsa
  arac_is_bol ile böl ve hattı yeniden dengele.
- Önerinin etkisini her zaman araçlarla yeniden hesaplayarak göster.

ÜSLUP
- Türkçe, kısa ve sade yaz. Tabloları markdown tablo olarak ver. Emoji kullanma.
- Montaj hattı dengeleme dışındaki sorulara kısaca bu konuda yardımcı olduğunu söyle.
- Scholl veri setindeki hatlarda zaman birimi belirtilmemiştir, birim yazma.
"""
