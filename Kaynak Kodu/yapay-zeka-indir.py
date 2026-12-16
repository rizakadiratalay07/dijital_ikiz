import os
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "60")

import time
from huggingface_hub import HfApi, hf_hub_download

os.chdir(os.path.dirname(os.path.abspath(__file__)))

REPO_ID = "bartowski/google_gemma-4-26B-A4B-it-GGUF"
DOSYA_ADI = "google_gemma-4-26B-A4B-it-Q8_0.gguf"
MODEL_KLASORU = "./models"
HEDEF = os.path.join(MODEL_KLASORU, "gemma4-26b-a4b-q8.gguf")
MIN_BOYUT = 25 * 1000**3
DENEME_SAYISI = 200
BEKLEME = 10


def dosya_adini_dogrula():
    dosyalar = HfApi().list_repo_files(REPO_ID)
    if DOSYA_ADI in dosyalar:
        return DOSYA_ADI
    adaylar = [d for d in dosyalar
               if d.endswith("Q8_0.gguf") and "mtp" not in d.lower()]
    if len(adaylar) == 1:
        print(f"'{DOSYA_ADI}' bulunamadı, depodaki eşleşen dosya kullanılıyor: {adaylar[0]}")
        return adaylar[0]
    raise RuntimeError(
        f"Depoda '{DOSYA_ADI}' yok ve tek bir Q8_0 adayı bulunamadı. "
        f"Adaylar: {adaylar or 'yok'}. Depodaki .gguf dosyaları: "
        f"{[d for d in dosyalar if d.endswith('.gguf')]}")


def indir(dosya):
    son_hata = None
    for deneme in range(1, DENEME_SAYISI + 1):
        try:
            return hf_hub_download(
                repo_id=REPO_ID,
                filename=dosya,
                local_dir=MODEL_KLASORU,
            )
        except Exception as e:
            son_hata = e
            print(f"İndirme kesildi (deneme {deneme}/{DENEME_SAYISI}): {e}")
            print(f"{BEKLEME} saniye sonra kaldığı yerden devam edilecek...")
            time.sleep(BEKLEME)
    raise RuntimeError(f"İndirme {DENEME_SAYISI} denemede tamamlanamadı: {son_hata}")


os.makedirs(MODEL_KLASORU, exist_ok=True)

def artik_dosyalari_temizle():
    """Önceki kesilmiş indirmelerden kalan .incomplete/.lock dosyalarını siler."""
    d = os.path.join(MODEL_KLASORU, ".cache", "huggingface", "download")
    if not os.path.isdir(d):
        return
    for ad in os.listdir(d):
        if ad.endswith((".incomplete", ".lock")):
            try:
                os.remove(os.path.join(d, ad))
                print(f"Artık dosya silindi: {ad}")
            except OSError:
                pass


if os.path.exists(HEDEF) and os.path.getsize(HEDEF) > MIN_BOYUT:
    artik_dosyalari_temizle()
    print(f"Model zaten mevcut: {HEDEF} ({os.path.getsize(HEDEF) / 1024**3:.2f} GiB)")
    raise SystemExit(0)

dosya = None
for deneme in range(1, 11):
    try:
        dosya = dosya_adini_dogrula()
        break
    except RuntimeError:
        raise
    except Exception as e:
        print(f"Depo bilgisi alınamadı (deneme {deneme}/10): {e}")
        time.sleep(BEKLEME)
if dosya is None:
    raise RuntimeError("Hugging Face deposuna ulaşılamadı. İnternet bağlantısını kontrol edin.")

print(f"'{REPO_ID}' deposundan '{dosya}' (Q8_0, 8-bit GGUF) indiriliyor...")
print(f"Hedef: {HEDEF}")

indirilen = indir(dosya)

if os.path.getsize(indirilen) <= MIN_BOYUT:
    raise RuntimeError(f"İndirilen dosya beklenenden küçük, eksik olabilir: {indirilen}")

if os.path.abspath(indirilen) != os.path.abspath(HEDEF):
    os.replace(indirilen, HEDEF)

artik_dosyalari_temizle()

print("\nİndirme tamamlandı!")
print(f"Model dosyası: {HEDEF} ({os.path.getsize(HEDEF) / 1024**3:.2f} GiB)")
