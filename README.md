# yucelkilic.github.io

Kişisel site. Tema yok; `build.py` içerik dosyalarından düz HTML üretir.

## Önizleme

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # bir kez
    .venv/bin/python build.py --serve                                    # http://localhost:8000

`master` dalına yapılan her push siteyi GitHub Actions ile yayınlar.

## Neyi nerede değiştiririm?

| Ne | Dosya |
|---|---|
| Ana sayfa metni | `content/home.md` |
| Menü, iletişim, adres | `content/site.yml` |
| CV, araştırma, ders, tanıtım (outreach), hizmet | `content/pages/*.yml` |
| Tezler (Publications sayfasında) | `content/theses.yml` |
| ADS'de olmayan yayın ve konuşmalar | `content/papers.bib` |
| Profil fotoğrafı | `static/img/profile.jpg` |

## Yeni blog yazısı

`content/posts/2027-01-15-baslik.md`:

    ---
    title: "Başlık"
    date: 2027-01-15
    lang: tr
    categories: ["Gökbilim/Astronomy"]
    ---
    Markdown metin...

## Yayınlar

Her pazartesi NASA/ADS'den otomatik alınır (`update_papers.py` -> `content/ads.bib`, `content/ads.json`).
Bunun için bir kez:

1. https://ui.adsabs.harvard.edu/user/settings/token adresinden ücretsiz token al.
2. GitHub'da *Settings > Secrets and variables > Actions* altında `ADS_TOKEN` adıyla kaydet.
3. *Actions > Build and deploy > Run workflow* ile ilk güncellemeyi başlat.

ADS, `content/site.yml` içindeki `ads_query` ile sorgulanır (ORCID). Eksik yayın varsa ADS'de ORCID ile sahiplenmek yeterli.

## Eski blog dosyaları

Eski görseller aynı yollarıyla `static/` altına konur (`static/wp-content/uploads/...`, `static/yamcinin_gucu/...`)
ve yazılarda kendiliğinden görünür. Eksikler: `python build.py --missing`.
Veritabanı dökümü ve WordPress yedeği bu depoya **konmaz**.
