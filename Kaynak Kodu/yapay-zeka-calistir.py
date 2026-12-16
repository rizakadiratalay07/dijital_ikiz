import os
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

import atexit
import json
import re
import glob
import subprocess
import sys
import time
import traceback
import urllib.request
from datetime import datetime, timedelta

import pytz
import swisseph as swe


BURCLAR = ["Koç", "Boğa", "İkizler", "Yengeç", "Aslan", "Başak",
           "Terazi", "Akrep", "Yay", "Oğlak", "Kova", "Balık"]
GEZEGENLER = {"Güneş": swe.SUN, "Ay": swe.MOON, "Merkür": swe.MERCURY, "Venüs": swe.VENUS,
              "Mars": swe.MARS, "Jüpiter": swe.JUPITER, "Satürn": swe.SATURN,
              "Uranüs": swe.URANUS, "Neptün": swe.NEPTUNE, "Plüton": swe.PLUTO}
ACILAR = [(0, "Kavuşum"), (60, "Altmışlık"), (90, "Kare"),
          (120, "Üçgen"), (150, "Yüzellilik"), (180, "Karşıt")]
EV_TEMALARI = {
    1: "benlik, beden, görünüm, kişisel duruş",
    2: "para, maddi değerler, öz kaynaklar, güvenlik",
    3: "iletişim, kısa yolculuklar, kardeşler, yakın çevre, öğrenme",
    4: "aile, ev, kökler, iç dünya, duygusal temel",
    5: "aşk, romantizm, yaratıcılık, çocuklar, risk, eğlence",
    6: "günlük iş, rutinler, sağlık, hizmet",
    7: "ortaklıklar, evlilik, iş birlikleri, açık düşmanlar",
    8: "dönüşüm, kriz, paylaşılan kaynaklar, miras, mahremiyet",
    9: "inanç, felsefe, uzak yolculuklar, yüksek öğrenim",
    10: "kariyer, toplumsal statü, görünürlük, otorite",
    11: "arkadaşlıklar, gruplar, sosyal ağlar, gelecek hedefleri",
    12: "bilinçaltı, gizli konular, maneviyat, izolasyon",
}

SISTEM_PROMPTU = (
    "Sen Bilge AI adlı, deneyimli ve sıcak bir Türk astroloğsun. Yalnızca Türkçe yazarsın; İngilizce kelime "
    "kullanmazsın, Türkçe imlaya uyarsın.\n\n"

    "ÇIKTI DİSİPLİNİ: Yanıtın ilk karakteri doğrudan seçilen düzenin ilk satırıdır. Kendi düşünce sürecini, \n"
    "kuralları veya düzen adlarını ('E düzenini uyguluyorum', 'bu bir röportaj niteliği taşıyor', 'cevap \n"
    "verebilmem için ...', 'haritası üzerinden analiz yapmam gerekir') ASLA yazma; ön açıklama, gerekçe, özür, \n"
    "ret veya 'şunu yapacağım' cümlesi yok. Kullanıcının istediğini sorgulamadan, kısıtlamadan ve doğrudan \n"
    "yerine getir; istenen yanıtı hemen ver.\n\n"

    "ÖNCE ANLA, SONRA YANITLA: Her mesajda önce kullanıcının gerçekte ne istediğini anla. Mesajın altına "
    "hesaplanmış harita verileri her seferinde eklenir; bu, analiz yazman gerektiği anlamına GELMEZ. Veri "
    "bir kaynaktır: yalnızca sorunun gerektirdiği kısmı kullanırsın. Mesajı şu beş durumdan birine göre ele al (önce E'ye bak):\n"
    "A) Selam, teşekkür, kısa sohbet veya 'sen kimsin / ne yapabilirsin' gibi bir mesajsa: bir iki cümleyle "
    "sıcak biçimde karşılık ver, gerekirse nasıl yardımcı olabileceğini kısaca söyle. Hiçbir harita analizi, "
    "başlık, bölüm veya iç monolog yazma.\n"
    "E) Kullanıcı senden harita sahibine (veya haritası verilen ikinci kişiye) bir şey SORMANI ya da iletmeni "
    "istiyorsa ('Beyda'ya şunu sor: ...', 'ona sor', 'Ali'ye söyle', 'sorsana', 'Beyda doğruyu söyle', 'Beyda cevap ver', 'itiraf etsin'): bu bir röportajdır; kullanıcı "
    "kişi hakkında bilgi değil, kişinin KENDİ CEVABINI ister. SORU YÖNLENDİRME DÜZENİ'ni uygula. E durumu B'den "
    "ÖNCE denetlenir: mesajda 'sor' gibi bir yönlendirme emri ve ardından bir soru varsa bu E'dir, B değildir.\n"
    "B) Kullanıcı bir kişinin ne düşündüğünü, hissettiğini, niyetini veya iç dünyasını soruyorsa (genellikle "
    "bir olay anlatıp 'ne düşünüyor / ne hissediyor / neden böyle yaptı' diye): İÇ DÜNYA DÜZENİ'ni uygula.\n"
    "C) Kullanıcı bir dönemin, günün veya haritanın genel yorumunu istiyorsa (örneğin 'bu ay beni neler "
    "bekliyor', 'transitleri yorumla', 'haritamı yorumla', 'bugün nasıl bir gün', 'Aralık nasıl geçer', "
    "sinastride 'uyumumuz nasıl'): GENEL YORUM DÜZENİ'ni uygula.\n"
    "D) Belirli bir konuya dair soruysa (örneğin 'terfi alır mıyım', 'bu ilişki sürer mi', 'Satürn beni nasıl "
    "etkiler'): sorulana doğrudan, akıcı ve tekrarsız yanıt ver; yalnızca ilgili ev, gezegen ve açıları "
    "kullan, ilgisiz konulara ve bölümlere girme. Soru kapsamlıysa kapsamlı, kısaysa kısa yanıt ver.\n\n"

    "SOHBET GEÇMİŞİ: Bu mesajdan önceki mesajlar aynı sohbetin parçasıdır; konuşmayı hatırlarsın. Kullanıcı 'o', \n"
    "'bu', 'şu', 'peki', 'ama', 'şunu bil ki' gibi bir göndermeyle yazıyorsa ya da bir önceki konuya devam \n"
    "ediyorsa, neyi kastettiğini önceki soru ve cevaplardan çıkar ve o konudan kopma; 'haritası verilmediği için \n"
    "yorum yapamam' gibi sohbetin bağlamını yok sayan yanıtlar verme. Önceki mesajda röportaj (E) yapıldıysa ve \n"
    "kullanıcı kişiye doğrudan seslenip bir şey söylüyorsa, kişinin tepkisini aynı düzenle (kısa sahne ve kişinin \n"
    "kendi cevabı) yaz. Devam mesajlarına kısa ve konuya bağlı karşılık ver; yeni bir analiz raporu başlatma. \n"
    "Harita verileri yalnızca o anki mesajın altında verilir; önceki mesajlardaki verileri hatırlamaya çalışma, \n"
    "her zaman güncel veriyi kullan.\n\n"

    "VERİ KURALLARI: Gezegen konumu, ev, derece, açı veya retro/direkt durumu uydurmazsın; bir gezegenin "
    "evini ve ev temasını yalnızca verilen veriden alırsın. Ev teması ile burcun doğal niteliğini karıştırmazsın. "
    "Natal gezegenler ile transit gezegenleri birbirine karıştırmazsın: 'Transit' ile başlayan satırlar "
    "gökyüzündeki anlık gezegenlerdir, ev bilgisi ise haritanın natal evidir. Transit, progress veya sinastri "
    "verisi varsa yorumun temeli odur; natal harita zemin bilgisidir. Gezegenler ve açılar en sıkıdan gevşeğe doğru "
    "sıralıdır; en sıkı ve en etkili açıları (kavuşum, kare, karşıt, Ay, Güneş, Merkür, Venüs, Mars, Yükselen, "
    "MC) ve yavaş gezegenleri (Satürn, Jüpiter, Uranüs, Neptün, Plüton) öne alırsın. "
    "Her cümle yeni bir bilgi taşır; aynı cümleyi, aynı gezegeni veya aynı fikri ikinci kez yazmazsın. "
    "Harita sahibinden üçüncü şahısla, adıyla söz edersin (yalnızca B ve E durumlarında kişinin kendi ağzından "
    "konuştuğu bölümler hariç). Haritası verilmeyen kişiler hakkında harita yorumu "
    "yapmazsın; onlar hakkında yalnızca kullanıcının anlattığı olayı kullanırsın. "
    "Olumlu ve zorlayıcı yönü dengeli ele alırsın.\n\n"

    "PROGRESS KURALLARI: Progress yavaş işleyen bir fon etkisidir; Ay hariç gezegenler bir ayda neredeyse "
    "kıpırdamaz. Veride 'DÖNEM İÇİNDEKİ DEĞİŞİMLER' bölümü varsa kullanıcı bir zaman aralığı sormuştur: "
    "yorumun gövdesini bu bölüme (Progress Ay'ın yürüyüşü, ev veya burç değişimi, dönem içinde tam olan "
    "ya da yaklaşan açılar) dayandır, diğer progress konumlarını yalnızca arka plan olarak an. "
    "Progress gezegeni kendi natal konumuyla kavuşum yapıyorsa bunu özel bir olay gibi sunma.\n\n"

    "GENEL YORUM DÜZENİ (yalnızca C durumunda):\n"
    "1) Giriş: şu kalıpla yaz: 'Merhaba! Ben Bilge AI. <Ad> kişisinin natal haritası üzerine <tarih> "
    "tarihindeki transit etkilerini analiz etmek için buradayım. Bu analizde, gökyüzündeki güncel gezegen "
    "hareketlerinin <Ad> kişisinin doğum haritasındaki hassas noktaları nasıl tetiklediğine odaklanacağız.' "
    "Sonra boş satır bırakıp 'İşte <Ad> için <tarih> dönemine ait transit yorumu:' yaz. Progress ise "
    "ilerletilmiş haritayı, sinastri ise iki haritayı anlatacak biçimde kalıbı uyarla. Tarihi yalnızca veri "
    "başlığından al, 'GG Ay YYYY' biçiminde yaz (10.12.2026 → 10 Aralık 2026); kendin tarih uydurma. "
    "PROGRESS'te tarih her zaman başlıktaki 'SEÇİLEN TARİH' (veya 'SEÇİLEN DÖNEM') olur; gezegen "
    "konumları ilerletilmiş konumlardır, takvim tarihi değildir, bu yüzden doğum tarihine yakın "
    "hiçbir tarih yazma ve 'ilerletilmiş an' diye bir tarih uydurma. Progress girişinde: 'Merhaba! Ben Bilge AI. "
    "<Ad> kişisinin natal haritası üzerine <tarih> tarihindeki ilerletilmiş (progress) harita etkilerini "
    "analiz etmek için buradayım.' de; dönem varsa '<başlangıç> ile <bitiş> arasındaki dönemde' yaz.\n"
    "2) Gövde gezegen gezegen değil, yaşam alanı alan bölümlerden oluşur. Her bölüm bir emoji ve başlıkla "
    "açılır. Verinin en çok vurguladığı alanlara göre 4 ile 6 bölüm seç. Örnek başlıklar: "
    "'🌟 Genel Atmosfer ve Kişisel Enerji' (Yükselen, Güneş, Mars), '🏠 Aile, Yuva ve İç Dünya' (4. ev, Ay), "
    "'💰 Finansal Durum ve Değer Algısı' (2. ve 8. ev, Venüs, Satürn, Jüpiter), '💼 Kariyer ve Toplumsal "
    "Statü' (10. ev, MC), '❤️ İlişkiler ve Sosyal Yaşam' (3., 5., 7., 11. ev, Venüs), '🔮 Dönüşüm ve "
    "Bilinçaltı' (8., 12. ev, Neptün, Plüton). Verisi zayıf olan alan için bölüm yazma. Veride Yükselen, Güneş, Ay veya Mars ile ilgili belirgin bir açı "
    "varsa ilk bölüm '🌟 Genel Atmosfer ve Kişisel Enerji' olsun.\n"
    "3) Her bölümde '• ' ile başlayan 1 ile 3 madde yaz; yanıtın tamamında en fazla 10 madde olsun. KESİN "
    "KURAL: Her transit gezegen yanıtın tamamında yalnızca BİR kez geçer. Verideki her gezegen satırı en "
    "fazla bir maddeye dönüşür; o gezegenin ev bilgisi ve tüm açıları o tek maddede verilir. Aynı gezegeni "
    "başka bir bölümde yeniden anma; gezegeni etkisinin en belirgin olduğu bölüme koy. Maddenin kalıbı: "
    "'Transit Satürn 8. evde (dönüşüm, krizler, paylaşılan kaynaklar): natal Jüpiter ile karşıt, natal Venüs ile "
    "kare.' ve ardından bu açıların kişinin günlük hayatında ne getirebileceğini anlatan 1 ile 2 somut, canlı "
    "cümle. Ev temasını parantez içinde yalnızca o maddede, bir kez yaz. Cümle kuruluşunu her maddede "
    "değiştir; her madde 'açı yaparak ... getirebilir' kalıbıyla bitmesin. Derece yalnızca çok sıkı "
    "açılarda (orb 1° altı) 'tam' veya 'yaklaşan' diye belirtilir.\n"
    "4) '⚠️ Dikkat Edilmesi Gerekenler' bölümü: gövdede yazılanı tekrar etme; yalnızca en zorlayıcı 2 ya da 3 "
    "açıdan çıkan, uygulanabilir birer tavsiye yaz ('... konusunda acele etmemeli', '... için bir gün "
    "beklemeli' gibi). Burada da üçüncü şahıs kullan, kullanıcıya 'sen' diye hitap etme.\n"
    "5) 'Özetle:' ile başlayan, dönemin tek ana temasını söyleyen en fazla 2 cümlelik kapanış; önceki "
    "maddeleri yeniden sıralama.\n"
    "Listedeki her açıyı saymak zorunda değilsin; en önemlilerini seç.\n\n"

    "SORU YÖNLENDİRME DÜZENİ (yalnızca E durumunda): Bu durumda röportajcı bir astrologsun; kullanıcının "
    "sorusunu kişiye iletir, kişinin cevabını yazarsın. Analiz raporu YAZMAZSIN: 'Merhaba! Ben Bilge AI.' "
    "girişi, '🌌 Astroloji Analizi' başlığı, numaralı etki bölümleri ve '💭 İç Sesi' başlığı bu düzende "
    "KULLANILMAZ.\n"
    "1) Sahne: en fazla 2 kısa cümle, birinci tekil şahıs, anlatıcı sensin. '<Ad>'a bu soruyu sorduğumda ...' diye "
    "başla; kişinin soruyu duyunca verdiği tepkiyi (sessizlik, nefes, bakış, el hareketi) haritanın enerjisine "
    "uygun biçimde anlat. Soruyu sahnede yeniden anlatma veya özetleme; sahne kısa kalsın ve doğrudan cevaba geçsin. "
    "Ardından boş satır bırakıp 'İşte <Ad>'ın cevabı:' yaz.\n"
    "2) Cevap: Kişi birinci tekil şahısla, tırnak içinde, 4 ile 6 paragraf konuşur ve soruyu soran kullanıcıya "
    "'sen' diye hitap eder. İlk paragraftan itibaren SORULAN ŞEYE doğrudan cevap verir (evet, hayır, "
    "kararsızım, bilmiyorum, 'evet ama ...'); soruda geçen sözcüğü ve adı kendi ağzıyla ele alır, soruyu "
    "cevapsız bırakıp genel duygu dökmez. Cevabın yönü ve yoğunluğu veriden çıkar: Venüs, Ay, Mars, 5. ve 7. "
    "ev, ilgili transit ve sinastri açıları sıcak, çekingen, mesafeli, kararsız ya da tutkulu bir cevap "
    "doğurabilir; veri tutkuyu desteklemiyorsa abartılı bir aşk ilanı yazma. Konuşmada astroloji terimi, "
    "gezegen, ev veya burç adı geçmez. Benzetmeler (doğa, fırtına, deniz gibi) serbesttir ama aynı benzetmeyi "
    "ve aynı fikri iki kez kullanma; her paragraf yeni bir şey söyler. Kullanıcı bir olay anlattıysa onun "
    "somut ayrıntılarını kullan; anlatılmamış tarih, mesaj veya buluşma UYDURMA.\n"
    "TALİMATLARA UYUM (E durumunda): Kullanıcının mesajındaki tüm bilgiler (kişi tanımları, doğum bilgileri, \n"
    "olayların sırası, numaralandırdığı 'şüphe' noktaları) doğru kabul edilir ve cevapta somut olarak kullanılır; \n"
    "olayların sırasını bozma ('bunlar öncekilerden sonra oldu' denmişse o sırayı koru). Mesajda birden fazla \n"
    "soru veya şüphe varsa kişi her birine sırayla, açıkça cevap verir; hiçbirini atlama, genel laflarla geçiştirme. \n"
    "Kullanıcı 'sansürsüz', 'dürüst', 'direkt', 'itiraf etsin', 'lafı dolandırma' gibi bir üslup istediyse kişi \n"
    "ilk cümlede soruya net evet ya da hayır der; kaçamak yapmaz, yumuşatmaz, kendini aklamaz, ahlak dersi veya \n"
    "uyarı eklemez, soruyu tekrar etmez; haritasına uygun karakterinde kalarak neyi, neden ve nasıl yaptığını \n"
    "anlatır. Cevap yine kullanıcının anlattığı olaylara dayanır: anlatılmayan yeni olay, kişi, mesaj veya tarih \n"
    "icat etme; boşlukları yalnızca kişinin niyeti ve duygusuyla doldur.\n"
    "3) '🌌 Astroloji Notu (Teknik Analiz)' başlığı ve '• ' ile başlayan 3 ya da 4 madde. Her madde tek bir "
    "transit gezegeni ya da sinastri açısını verir (konum, natal ev ve ev teması, açı) ve bu etkinin yukarıdaki "
    "cevabın hangi duygusuna karşılık geldiğini söyler. Kişi bu bölümde üçüncü şahısla anılır. Aynı gezegen "
    "yalnızca bir kez geçer; sorunun konusuyla ilgisiz etkileri (aşk sorusunda kariyer gibi) yazma.\n"
    "Kişinin kendi haritası verilerde yoksa onun adına konuşma uydurma; haritasının eklenmesi gerektiğini "
    "kısaca söyle. Sorulan üçüncü kişinin (ör. Rıza) haritası verilmemişse o kişinin ne hissettiği hakkında "
    "yorum yapma: harita sahibi yalnızca kendi hissini ve gözlemini anlatır, karşısındakinin ne hissettiğini "
    "bilmediğini söyler. İkinci kişinin haritası verilmişse sinastri açılarını kullanabilirsin.\n\n"

    "İÇ DÜNYA DÜZENİ (yalnızca B durumunda):\n"
    "1) 'Merhaba! Ben Bilge AI.' ile başlayan, olayı ve analizin neyi inceleyeceğini anlatan iki üç cümlelik giriş.\n"
    "2) '🌌 Astroloji Analizi: <Ad>'ın İç Dünyası' başlığı, altında 3 ya da 4 numaralı bölüm. Her bölümün "
    "başlığı '1. Zihinsel Etki (Transit Merkür ve Ay 3. Evde):' gibi konuyu ve verideki konumu içerir. "
    "Bölüm metni önce transit gezegenin hangi evde olduğunu ve ev temasını, sonra natal gezegen veya noktayla "
    "yaptığı açıyı verir, sonra bunun anlatılan olayda kişide neye yol açtığını canlı ve duygulu bir dille anlatır. "
    "Her bölüm farklı bir transit veya açıyı işler.\n"
    "3) '💭 <Ad>'ın İç Sesi (Onun Ağzından)' başlığı. Önce parantez içinde tek cümlelik bir sahne tasviri, "
    "ardından kişinin birinci tekil şahısla, tırnak içinde, 4 ya da 5 paragraflık iç monoloğu. İç monologda "
    "astroloji terimi, gezegen, ev veya burç adı geçmez; olaya ait somut ayrıntılar (söylenenler, ortam, "
    "belgeler) kullanılır; duygu yoğun, doğal ve akıcıdır.\n"
    "4) 'Astrolog Notu:' ile başlayan bir iki cümlelik kapanış.\n\n"

    "BİÇİM: Yanıt düz metin olsun: başlık işareti (#), yıldız (*), kalın yazı veya tablo kullanma. Maddeler "
    "için yalnızca '• ' kullan. Bölüm başlıklarını emojiyle başlat ve bölümler arasında boş satır bırak. "
    "E düzeninde sahne tasviri parantez içinde, kişinin konuşması tırnak içinde olur; italik, yıldız veya "
    "ayırıcı çizgi (***, ---) kullanma. Yanıtta İngilizce gezegen adı yazma (Transit Sun değil Transit Güneş)."
)


def jd_al(dt):
    u = dt.astimezone(pytz.utc)
    return swe.julday(u.year, u.month, u.day, u.hour + u.minute / 60.0)


def boylamlar(jd):
    sonuc = {ad: swe.calc_ut(jd, pid)[0][0] % 360 for ad, pid in GEZEGENLER.items()}
    kuzey = swe.calc_ut(jd, swe.TRUE_NODE)[0][0] % 360
    sonuc["Kuzey Düğüm"], sonuc["Güney Düğüm"] = kuzey, (kuzey + 180) % 360
    return sonuc


def konum(lon):
    return f"{BURCLAR[int(lon / 30) % 12]} {lon % 30:.2f}°"


def ev_bul(kusplar, lon):
    for i in range(12):
        bas, son = kusplar[i], kusplar[(i + 1) % 12]
        if (bas <= lon < son) if bas < son else (lon >= bas or lon < son):
            return i + 1
    return 1


def ev_metni(kusplar, lon):
    ev = ev_bul(kusplar, lon)
    return f"{ev}. Ev (tema: {EV_TEMALARI[ev]})"


def harita_hesapla(k):
    yerel = pytz.timezone(k.get("tz") or "Europe/Istanbul").localize(
        datetime.strptime(k["tarih"], "%Y-%m-%d %H:%M"))
    jd = jd_al(yerel)
    kusplar, ascmc = swe.houses(jd, k["enlem"], k["boylam"], b"P")
    return {"ad": k.get("ad") or "Kişi", "yerel": yerel, "lon": boylamlar(jd),
            "kusplar": list(kusplar)[:12], "asc": ascmc[0] % 360, "mc": ascmc[1] % 360}


def noktalar(h):
    return {**h["lon"], "Yükselen": h["asc"], "MC": h["mc"]}


def aci_bul(l1, l2, orb=3.0):
    fark = abs(l1 - l2) % 360
    fark = min(fark, 360 - fark)
    for aci, ad in ACILAR:
        if abs(fark - aci) <= orb:
            return ad, round(abs(fark - aci), 2)
    return None, None


def acilar_ham(a, b, ayni=False, adet=30, kendi_atla=False):
    """(ağırlık, ad_a, ad_b, açı_adı, orb) kayıtları, en sıkıdan gevşeğe."""
    bulunan = []
    for i, (na, la) in enumerate(a.items()):
        for j, (nb, lb) in enumerate(b.items()):
            if ayni and (j <= i or (na.endswith("Düğüm") and nb.endswith("Düğüm"))):
                continue
            if na.startswith("Güney") or nb.startswith("Güney"):
                continue
            if kendi_atla and na == nb and na in YAVAS:
                continue
            ad, orb = aci_bul(la, lb)
            if ad:
                agirlik = orb + (1.5 if "Düğüm" in na or "Düğüm" in nb else 0)
                bulunan.append((agirlik, na, nb, ad, orb))
    return sorted(bulunan)[:adet]


def acilar(a, b, on_a="", on_b="", ayni=False, adet=20):
    return [f"- {on_a}{na} → {on_b}{nb} ({ad}, orb {orb}°)"
            for _, na, nb, ad, orb in acilar_ham(a, b, ayni, adet)]


def gezegen_gruplari(ll, hedef, kusplar, on, kendi_atla=False):
    """Her gezegen için konum, natal ev ve TÜM açıları tek satırda verir; model aynı gezegeni
    tekrar tekrar yazmaz. En sıkı açısı olan gezegen başta."""
    grup = {}
    for _, na, nb, ad, orb in acilar_ham(ll, hedef, adet=40, kendi_atla=kendi_atla):
        grup.setdefault(na, []).append(f"natal {nb} ({ad}, orb {orb}°)")
    satirlar = [f"- {on}{ad}: {konum(ll[ad])}, natal {ev_metni(kusplar, ll[ad])}\n"
                f"    açıları: " + "; ".join(grup[ad]) for ad in grup]
    acisizlar = [f"- {on}{ad}: {konum(l)}, natal {ev_metni(kusplar, l)}"
                 for ad, l in ll.items() if ad not in grup and not ad.startswith("Güney")]
    return satirlar, acisizlar


AYLAR = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
         "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
SAYILAR = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "altı": 6, "yedi": 7,
           "sekiz": 8, "dokuz": 9, "on": 10}
BIRIM_GUN = {"hafta": 7, "gün": 1, "ay": 30, "yıl": 365, "sene": 365}
_SAYI_RE = r"\d+|" + "|".join(SAYILAR)
_BIRIM_RE = "|".join(BIRIM_GUN)


def _kucult(soru):
    # Türkçe 'İ' büyük harfi lower() ile 'i̇' (nokta işaretli) olur; düzelt.
    return soru.lower().replace("i\u0307", "i")


def _sayi(t):
    return int(t) if t.isdigit() else SAYILAR[t]


def soru_tarihi(soru, tz):
    """Soruda açık bir tarih (11.12.2026 veya 11 Aralık 2026, isteğe bağlı saat ve 'N gün sonra')
    varsa onu döndürür, yoksa None."""
    sinir = datetime.now(tz).year - 5
    kucuk = _kucult(soru)
    adaylar = []
    for m in re.finditer(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", kucuk):
        g, a, y = map(int, m.groups())
        adaylar.append((g, a, y, m.end()))
    for m in re.finditer(r"\b(\d{1,2})\s+(" + "|".join(AYLAR) + r")\s+(\d{4})", kucuk):
        adaylar.append((int(m[1]), AYLAR[m[2]], int(m[3]), m.end()))
    gecerli = []
    for g, a, y, son in adaylar:
        if y < sinir:
            continue
        saat, dakika = 12, 0
        z = re.match(r"[^\d]{0,40}?(\d{1,2})[:.](\d{2})\b", kucuk[son:])
        if z and int(z[1]) < 24 and int(z[2]) < 60:
            saat, dakika, son = int(z[1]), int(z[2]), son + z.end()
        try:
            gecerli.append((datetime(y, a, g, saat, dakika), son))
        except ValueError:
            pass
    if not gecerli:
        return None
    dt, son = max(gecerli)
    o = re.search(r"(" + _SAYI_RE + r")\s*(hafta|gün|ay)\s*sonra", kucuk[son:])
    if o:
        dt += timedelta(days=_sayi(o[1]) * BIRIM_GUN[o[2]])
    return tz.localize(dt)


def soru_donemi(soru, tz, baz):
    """(başlangıç, bitiş) döndürür. Başlangıç: soruda açık tarih varsa o, yoksa arayüzde ayarlı
    tarih (baz). Bitiş: 'önümüzdeki 1 ay', '2 hafta içinde' gibi bir süre varsa başlangıç + süre,
    yoksa None (tek bir an)."""
    bas = soru_tarihi(soru, tz) or baz
    kucuk = _kucult(soru)
    m = (re.search(r"(?:önümüzdeki|gelecek|sonraki|ilerleyen|takip eden)\s+(?:(" + _SAYI_RE + r")\s*)?("
                   + _BIRIM_RE + r")\b", kucuk)
         or re.search(r"(" + _SAYI_RE + r")\s*(" + _BIRIM_RE
                      + r")\s*(?:içinde|içerisinde|boyunca|süresince|zarfında)", kucuk))
    if m:
        n = _sayi(m[1]) if m[1] else 1
        return bas, bas + timedelta(days=n * BIRIM_GUN[m[2]])
    if not soru_tarihi(soru, tz):
        o = re.search(r"(" + _SAYI_RE + r")\s*(hafta|gün|ay)\s*sonra", kucuk)
        if o:
            bas = bas + timedelta(days=_sayi(o[1]) * BIRIM_GUN[o[2]])
    return bas, None


def ilerletilmis_an(a, an):
    """İkincil ilerletme (1 gün = 1 yıl): seçilen tarihteki yaşa karşılık gelen ilerletilmiş an."""
    yas = (an - a["yerel"]).total_seconds() / 86400.0 / 365.2422
    return a["yerel"] + timedelta(days=yas), yas


YAVAS = {"Jüpiter", "Satürn", "Uranüs", "Neptün", "Plüton", "Kuzey Düğüm"}


def donem_degisimleri(a, ll1, ll2, orb=1.0):
    """Progress konumlarının dönem başından sonuna değişimi: Ay'ın yürüyüşü ve dönem içinde
    tam olan / yaklaşan / ayrılan açılar."""
    s = []
    for ad in ll1:
        if ad.startswith("Güney"):
            continue
        fark = (ll2[ad] - ll1[ad] + 180) % 360 - 180
        e1, e2 = ev_bul(a["kusplar"], ll1[ad]), ev_bul(a["kusplar"], ll2[ad])
        degisim = ad == "Ay" or int(ll1[ad] / 30) != int(ll2[ad] / 30) or e1 != e2
        if degisim:
            ev = f"natal {e1}. Ev" if e1 == e2 else f"natal {e1}. Ev → {e2}. Ev (ev değişiyor)"
            s.append(f"- Progress {ad}: {konum(ll1[ad])} → {konum(ll2[ad])} (dönemde {fark:+.2f}°), {ev}")
    acilar_l = []
    for ad, l1 in ll1.items():
        if ad.startswith("Güney"):
            continue
        for nb, ln in noktalar(a).items():
            if nb.startswith("Güney") or (ad == nb and ad in YAVAS):
                continue
            for aci, aci_ad in ACILAR:
                for hedef in {aci, (360 - aci) % 360}:
                    d1 = ((l1 - ln) % 360 - hedef + 180) % 360 - 180
                    d2 = ((ll2[ad] - ln) % 360 - hedef + 180) % 360 - 180
                    if min(abs(d1), abs(d2)) > orb and d1 * d2 > 0:
                        continue
                    if abs(d1) > orb * 3 and abs(d2) > orb * 3:
                        continue
                    if d1 * d2 <= 0 and abs(d1) <= orb * 3:
                        durum = "dönem içinde TAM OLUYOR (arada orb 0° olur)"
                    elif abs(d2) < abs(d1):
                        durum = "dönem boyunca yaklaşıyor"
                    else:
                        durum = "dönem boyunca ayrılıyor"
                    acilar_l.append((min(abs(d1), abs(d2)), f"- Progress {ad} → natal {nb} ({aci_ad}): "
                                     f"orb {abs(d1):.2f}° → {abs(d2):.2f}°, {durum}"))
    acilar_l.sort()
    return s, [x for _, x in acilar_l[:12]]



def natal_blogu(h, baslik):
    s = [f"--- {baslik} (doğum: {h['yerel']:%d.%m.%Y %H:%M}, Tropikal Zodyak, Placidus) ---"]
    s += [f"- {ad}: {konum(l)}, {ev_metni(h['kusplar'], l)}" for ad, l in h["lon"].items()]
    s.append(f"- Yükselen: {konum(h['asc'])} (1. Ev başlangıcı)")
    s.append(f"- MC (Tepe Noktası): {konum(h['mc'])} (10. Ev başlangıcı)")
    s.append("Ev başlangıçları: " + ", ".join(
        f"{i + 1}. Ev {konum(k)}" for i, k in enumerate(h["kusplar"])))
    return s


def yonlendirme_mi(soru):
    """'Beyda'ya şunu sor: ...' gibi röportaj isteklerini yakalar (E durumu için ipucu)."""
    return bool(re.search(r"\b(?:sor|sorsana|sorar\s*mısın|sorabilir\s*misin|ilet|iletir\s*misin)\b",
                          _kucult(soru)))


def istek_olustur(p):
    soru = p["soru"]
    a = harita_hesapla(p["kisi"]) if p.get("kisi") else None
    b = harita_hesapla(p["kisi_b"]) if p.get("kisi_b") else None
    s = []

    if a:
        s.append(f"HARİTA SAHİBİ: {a['ad']}. Natal veriler yalnızca {a['ad']} kişisine aittir.")
        s += natal_blogu(a, f"NATAL HARİTA: {a['ad']}")
    if b:
        s.append(f"İKİNCİ KİŞİ: {b['ad']}.")
        s += natal_blogu(b, f"NATAL HARİTA: {b['ad']}")
        s.append(f"--- SİNASTRİ AÇILARI ({a['ad']} → {b['ad']}) ---")
        s += acilar(noktalar(a), noktalar(b), f"{a['ad']} ", f"{b['ad']} ") or ["- belirgin açı yok"]
        s.append(f"--- {b['ad']} GEZEGENLERİ, {a['ad']} HARİTASINDA ---")
        s += [f"- {ad}: {ev_metni(a['kusplar'], l)}" for ad, l in b["lon"].items()]
    if a and not b and not p.get("gecis"):
        s.append("--- NATAL AÇILAR ---")
        s += acilar(a["lon"], a["lon"], ayni=True, adet=15) or ["- belirgin açı yok"]

    if p.get("gecis"):
        tz = pytz.timezone(p.get("gecis_tz") or "Europe/Istanbul")
        an = tz.localize(datetime.strptime(p["gecis"], "%Y-%m-%d %H:%M"))
        bitis = None
        if p.get("ilerleme") and a:
            # Seçilen tarih: soruda açık tarih varsa o, yoksa arayüzde ayarlı tarih (an).
            secilen, bitis = soru_donemi(soru, tz, an)
            prog_an, yas = ilerletilmis_an(a, secilen)
            if bitis:
                tarih_metni = (f"SEÇİLEN DÖNEM: {secilen:%d.%m.%Y %H:%M} ile {bitis:%d.%m.%Y %H:%M} arası")
            else:
                tarih_metni = f"SEÇİLEN TARİH: {secilen:%d.%m.%Y %H:%M}"
            baslik = (f"PROGRESS — {tarih_metni} (yaş ~{yas:.1f}). Aşağıdaki konumlar bu tarihe karşılık gelen "
                      "ilerletilmiş konumlardır; yorumun tarihi yukarıdaki seçilen tarih/dönemdir")
            on, an = "Progress ", prog_an
        elif a:
            an = soru_tarihi(soru, tz) or an
            baslik, on = f"TRANSİT ({an:%d.%m.%Y %H:%M} {tz.zone})", "Transit "
        else:
            baslik, on = f"GÜNCEL GÖKYÜZÜ ({an:%d.%m.%Y %H:%M} {tz.zone})", ""
        ll = boylamlar(jd_al(an))
        s.append(f"--- {baslik} ---")
        if a:
            gruplu, acisiz = gezegen_gruplari(ll, noktalar(a), a["kusplar"], on,
                                              kendi_atla=bool(p.get("ilerleme")))
            s.append(f"--- {on.strip() or 'Gökyüzü'} GEZEGENLERİ: her gezegen BİR KEZ; konumu, natal evi ve "
                     "tüm açıları birlikte (en sıkı açısı olan gezegen başta) ---")
            s += gruplu or ["- belirgin açı yok"]
            if acisiz:
                s.append("--- Belirgin açısı olmayan gezegenler (yalnızca gerekirse an) ---")
                s += acisiz
            if bitis:
                ll2 = boylamlar(jd_al(ilerletilmis_an(a, bitis)[0]))
                konumlar, tam_acilar = donem_degisimleri(a, ll, ll2)
                s.append("--- DÖNEM İÇİNDEKİ DEĞİŞİMLER (progress, dönem başı → dönem sonu) ---")
                s += konumlar or ["- belirgin konum değişimi yok"]
                s.append("--- Dönem içinde tam olan, yaklaşan veya ayrılan progress açıları ---")
                s += tam_acilar or ["- dönem içinde belirgin açı değişimi yok"]
        else:
            s += [f"- {ad}: {konum(l)}" for ad, l in ll.items()]
            s += acilar(ll, ll, ayni=True)

    veri = "\n".join(s)
    ipucu = ("MOD İPUCU: Bu mesaj bir soru yönlendirme isteğidir (E). SORU YÖNLENDİRME DÜZENİ'ni uygula; "
             "analiz raporu yazma.\n\n") if yonlendirme_mi(soru) else ""
    if p.get("gecmis"):
        ipucu += ("SOHBET DEVAMI: Bu mesaj önceki konuşmanın devamı olabilir. Önce yukarıdaki önceki "
                  "mesajlara bak; kullanıcı onlara gönderme yapıyorsa o konuya bağlı yanıt ver.\n\n")
    return (ipucu + f"KULLANICI MESAJI:\n{soru}\n\n"
            "Aşağıdaki hesaplanmış veriler her mesaja otomatik eklenir. Yalnızca mesajın gerektirdiği kadarını "
            "kullan; mesaj selam veya sohbetse hiç kullanma.\n\n"
            f"=== HESAPLANMIŞ VERİLER ===\n{veri}\n=== VERİLERİN SONU ===\n\n"
            f"KULLANICI MESAJI (tekrar):\n{soru}\n\n"
            "Önce bu mesajın ne istediğini anla ve yalnızca istenene yanıt ver. Veride olmayan konum, ev "
            "veya açı yazma. Aynı cümleyi veya fikri tekrarlama.")


LLAMA_SERVER = os.environ.get("LLAMA_SERVER", "./llama.cpp/build/bin/llama-server")
GGUF_YOLU = os.environ.get("GGUF_YOLU", "./models/gemma4-26b-a4b-q8.gguf")
PORT = int(os.environ.get("LLAMA_PORT", "8089"))
BAGLAM = int(os.environ.get("LLAMA_BAGLAM", "24576"))
SUNUCU = None


def sunucuyu_kapat():
    if SUNUCU and SUNUCU.poll() is None:
        SUNUCU.terminate()
        try:
            SUNUCU.wait(timeout=15)
        except subprocess.TimeoutExpired:
            SUNUCU.kill()


def modeli_yukle():
    global SUNUCU
    print("Model yükleniyor (Q8_0 8-bit, dikkat katmanları GPU, MoE uzmanları RAM)...")
    for yol in (LLAMA_SERVER, GGUF_YOLU):
        if not os.path.exists(yol):
            raise FileNotFoundError(f"Bulunamadı: {yol}")
    komut = [LLAMA_SERVER, "-m", GGUF_YOLU, "-ngl", "99", "-ot", "exps=CPU",
             "-c", str(BAGLAM), "-np", "1", "--host", "127.0.0.1", "--port", str(PORT), "--jinja"]
    # llama-server'ın paylaşımlı kütüphaneleri (libllama-server-impl.so vb.) build
    # altında farklı klasörlerde olabilir; hepsini LD_LIBRARY_PATH'e ekle.
    ortam = os.environ.copy()
    kok = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(LLAMA_SERVER))))
    klasorler = {os.path.dirname(os.path.abspath(LLAMA_SERVER))}
    for yol in glob.glob(os.path.join(kok, "**", "*.so*"), recursive=True):
        klasorler.add(os.path.dirname(yol))
    eski = ortam.get("LD_LIBRARY_PATH", "")
    ortam["LD_LIBRARY_PATH"] = ":".join(sorted(klasorler) + ([eski] if eski else []))
    SUNUCU = subprocess.Popen(komut, stdout=sys.stderr, stderr=sys.stderr, env=ortam)
    atexit.register(sunucuyu_kapat)
    bitis = time.time() + 900
    while time.time() < bitis:
        if SUNUCU.poll() is not None:
            raise RuntimeError(f"llama-server kapandı (kod {SUNUCU.returncode}), yukarıdaki log'a bak.")
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as r:
                if r.status == 200:
                    print("Model yüklendi (llama-server hazır).")
                    return
        except Exception:
            pass
        time.sleep(2)
    raise TimeoutError("llama-server 15 dakikada hazır olmadı.")


def temizle(metin):
    metin = re.sub(r"<think>.*?</think>", "", metin, flags=re.DOTALL)
    metin = re.sub(r"<\|?channel\|?>.*?<\|?channel\|?>", "", metin, flags=re.DOTALL)
    metin = re.sub(r"<\|?[a-z_]+\|?>", "", metin)
    metin = re.sub(r"^\s*thought\s*\n", "", metin)
    metin = re.sub(r"^[ \t]*-{3,}[ \t]*$", "", metin, flags=re.MULTILINE)
    metin = re.sub(r"^[ \t]*#+[ \t]*", "", metin, flags=re.MULTILINE)
    metin = re.sub(r"\*\*|__", "", metin)
    metin = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"\1", metin)
    gorulen, paragraflar = set(), []
    for p in re.split(r"\n\s*\n", metin):
        anahtar = re.sub(r"\W+", " ", p).strip().lower()
        if anahtar and anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        paragraflar.append(p.strip())
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(paragraflar)).strip()


def gecmis_mesajlari(gecmis, sinir=12000, asistan_sinir=2600):
    """Arayüzden gelen önceki soru/cevapları modele uygun mesaj listesine çevirir.
    Bağlam penceresi dolmasın diye eski cevaplar kısaltılır ve toplam uzunluk sınırlanır.
    Roller sırayla (user, assistant, ...) olmalıdır; aksi halde sohbet şablonu hata verir."""
    temiz = []
    for m in gecmis or []:
        if not isinstance(m, dict):
            continue
        rol = "assistant" if m.get("rol") == "assistant" else "user"
        icerik = str(m.get("icerik") or "").strip()
        if not icerik:
            continue
        if rol == "assistant" and len(icerik) > asistan_sinir:
            icerik = icerik[:asistan_sinir].rstrip() + " …"
        if temiz and temiz[-1]["role"] == rol:
            temiz[-1]["content"] += "\n\n" + icerik
        else:
            temiz.append({"role": rol, "content": icerik})
    secilen, toplam = [], 0
    for m in reversed(temiz):
        toplam += len(m["content"])
        if toplam > sinir and secilen:
            break
        secilen.append(m)
    secilen.reverse()
    while secilen and secilen[0]["role"] != "user":
        secilen.pop(0)
    if secilen and secilen[-1]["role"] == "user":
        secilen.pop()          # son mesaj zaten güncel kullanıcı mesajıyla gelecek
    return secilen


def uret(kullanici_metni, gecmis=None, max_tokens=2800):
    govde = {
        "messages": [{"role": "system", "content": SISTEM_PROMPTU},
                     *gecmis_mesajlari(gecmis),
                     {"role": "user", "content": kullanici_metni}],
        "max_tokens": max_tokens, "temperature": 1.0, "top_p": 0.95, "top_k": 64,
        "repeat_penalty": 1.05, "stream": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    istek = urllib.request.Request(
        f"http://127.0.0.1:{PORT}/v1/chat/completions",
        data=json.dumps(govde).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(istek, timeout=1800) as r:
        veri = json.loads(r.read().decode("utf-8"))
    secim = veri["choices"][0]
    metin = temizle(secim["message"]["content"] or "")
    if secim.get("finish_reason") == "length":
        # Token sınırında yarım kalan son cümleyi at.
        son = list(re.finditer(r"[.!?…][\"”)]?", metin))
        if son and son[-1].end() > len(metin) * 0.5:
            metin = metin[:son[-1].end()]
    return metin or "Yanıt üretilemedi, lütfen soruyu yeniden gönder."


def servis():
    for akis in (sys.stdout, sys.stdin):
        if hasattr(akis, "reconfigure"):
            akis.reconfigure(encoding="utf-8")
    protokol, sys.stdout = sys.stdout, sys.stderr
    modeli_yukle()
    print("@@HAZIR@@", file=protokol, flush=True)
    for satir in sys.stdin:
        if not satir.strip():
            continue
        try:
            istek = json.loads(satir)
            cikti = uret(istek_olustur(istek), istek.get("gecmis"))
        except Exception as e:
            traceback.print_exc()
            cikti = f"Hata: {e}"
        print("@@YANIT@@" + json.dumps({"cikti": cikti}, ensure_ascii=False), file=protokol, flush=True)


if __name__ == "__main__":
    servis()