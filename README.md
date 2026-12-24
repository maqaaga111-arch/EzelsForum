# EZEL FORUM

Mobil uyumlu Flask forum MVP'si. Özellikler: kayıt/giriş, profil ve avatar, gönderi/ek dosya, beğeni, yorum, takip, kaydetme, bildirim, arama/kategori, Premium görünürlük ve yönetici onayı, raporlar, geçici/süresiz yasak, ünvan atama, gönüllü yardımlaşma ilanları.

## Telefonda yerel test
1. Pydroid 3 veya Termux'ta Python kurulu olsun.
2. `pip install -r requirements.txt`
3. `python app.py`
4. Tarayıcıda `http://127.0.0.1:5000` aç.

## Render
GitHub'a klasör içeriğini yükle, Render'da Blueprint ile `render.yaml` dosyasını kullan. `ADMIN_USERNAME` ve `ADMIN_PASSWORD` değerlerini Render Environment bölümünde kendin belirle. Üretimde `SECRET_KEY` gizli tutulmalı. Kalıcı veritabanı için PostgreSQL kullanılır.

## Önemli güvenlik / üretim notları
Bu sürüm çalıştırılabilir bir başlangıç MVP'sidir; halka açılmadan önce CSRF koruması, hız sınırlama, e-posta doğrulama/şifre sıfırlama, içerik taraması, dosyaların özel/object storage üzerinde saklanması, yedekleme, moderasyon ve güvenlik testi eklenmelidir. Render'ın yerel dosya sistemi kalıcı olmayabilir; kullanıcı yüklemelerini üretimde harici kalıcı depolamaya taşıyın. Ücretsiz veritabanı planlarının süre/kapasite şartlarını yayınlama anında kontrol edin.

Gönüllü yardımlaşma bölümü hesap şifresi, OTP, kurtarma kodu veya özel erişim bilgisi paylaşımı için tasarlanmamıştır. Yalnızca güvenli yardım ilanları yayınlanmalıdır.
