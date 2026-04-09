# Decathlon Scraper

Bu proje ilk asamada Decathlon kategori sayfasindan HTML icine gomulu urun listesini cekip temiz bir JSON dosyasina kaydeder.

Su an iki farkli kaynak tipi desteklenir:

- `decathlon.com.gr`: sayfa HTML'i icindeki gomulu `prestashop` verisi
- `decathlon.com.tr`: sayfanin okunabilir markdown kopyasi

Toplu kategori kazima icin:

- `prepare_category_csvs.py`: ham CSV'lerden sadece kategori/listing URL'lerini ayiklar
- `fetch_from_csv.py`: CSV icindeki URL'leri toplu isleyip kategori bazli JSON dosyalari uretir
- `run_all_scrapes.sh`: tum akisi onerilen ayarlarla sirayla calistirir

## Calistirma

```bash
python3 fetch_decathlon_listing.py
```

Varsayilan olarak su kategori cekilir:

- `https://www.decathlon.com.gr/el/12556-skenes-kampin-nk`

Cikti dosyasi URL'ye gore otomatik adlandirilir:

- `data/decathlon_gr_12556-skenes-kampin-nk.json`

Farkli bir kategori veya dosya yolu vermek icin:

```bash
python3 fetch_decathlon_listing.py --url "https://www.decathlon.com.gr/el/12556-skenes-kampin-nk" --output "data/custom.json"
```

Ornek TR calistirma:

```bash
python3 fetch_decathlon_listing.py --url "https://www.decathlon.com.tr/tum-sporlar/kamp/cadir-ve-golgelikler"
```

Bu durumda varsayilan cikti:

- `data/decathlon_tr_cadir-ve-golgelikler.json`

## Toplu Calistirma

Ham CSV'leri temizleyip tum kategorileri cekmek icin:

```bash
./run_all_scrapes.sh
```

Temizlenmis URL listeleri:

- `tr-category-product-listing.cleaned.csv`
- `gr-category-product-listing.cleaned.csv`

Toplu ciktilar:

- `data/batch/decathlon_gr/`
- `data/batch/decathlon_tr/`
- `data/batch/gr-manifest.csv`
- `data/batch/tr-manifest.csv`

Bir sonraki adimda ayni yapiyi Decathlon TR icin de kullanip ortak urun eslestirme ve fiyat karsilastirma katmani ekleyebiliriz.
