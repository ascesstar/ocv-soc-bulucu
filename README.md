# Li-ion OCV → SoC Bulucu

Dinlenmiş bir Li-ion hücrenin açık devre voltajından (OCV) anlık şarj durumunu (% SoC) interpolasyonla hesaplayan Streamlit uygulaması. NMC ve LFP kimyalarını karşılaştırır ve LFP'de voltajdan SoC bulmanın neden zor olduğunu (düz voltaj platosu) grafikle gösterir.

## Kurulum ve çalıştırma

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Dosyalar

| Dosya | Ne işe yarar |
|---|---|
| `app.py` | Streamlit arayüzü (3 sekme: SoC Bulucu, Plato Analizi, Veri ve Notlar) |
| `core.py` | İnterpolasyon, plato tespiti, hata analizi (arayüzden bağımsız) |
| `data/nmc.csv`, `data/lfp.csv` | OCV–SoC tabloları (`Voltage_V, SoC_Percentage`) |

## Yöntem

- Tablo noktaları arasında monoton kübik interpolasyon (`scipy.interpolate.PchipInterpolator`). Düz kübik spline gibi taşma yapmaz.
- Plato: dV/dSoC eğiminin seçilen eşiğin (mV/%) altında kaldığı en uzun SoC aralığı.
- Voltaj hatasının etkisi: ±tol mV / eğim ≈ SoC hatası (±%).

## Veri hakkında

Varsayılan tablolar literatürdeki *tipik* NMC/LFP OCV–SoC değerlerini temsil eden yaklaşık değerlerdir, belirli bir hücrenin ölçümü değildir. Gerçek veri (ör. Kaggle OCV-SoC veya Battery University tabloları) kullanmak için kenar çubuğundan kendi CSV'nizi yükleyin ya da `data/` klasöründeki dosyaları değiştirin. NMC tablosu 3.20 V = %0, 3.82 V = %50, 4.20 V = %100 örnek noktalarını içerir.

## Sınırlar

OCV–SoC ilişkisi sıcaklığa, hücre yaşına ve (özellikle LFP'de) histereze bağlıdır. OCV yalnızca yük kesildikten sonra dinlenmiş hücrede geçerlidir.
