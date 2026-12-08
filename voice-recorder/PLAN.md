# Voice Recorder NRO — Plan (SONRA yapılacak / DEFERRED)

Switch için basit bir **sesli günlük (voice journal) kayıt uygulaması** (homebrew NRO).
Bu oturumda **yapılmadı** — fizibilite doğrulandı, scaffold hazır, kod sonra yazılacak.

## Hedef
Kaydet → `sdmc:/recordings/` altına **zaman damgalı WAV** → ekranda **zamana göre sıralı** liste.
Kontroller (öneri): A = kayıt başlat/durdur · X = listeyi yenile · B/+ = çıkış.

## ⚠️ Donanım şartı (kritik)
- **Mikrofonlu KABLOLU kulaklık (4-kutuplu TRRS / CTIA fiş)** ya da **USB mikrofon** gerekir.
- **Düz kulaklık (3-kutup TRS) çalışmaz** (mik hattı yok). **Bluetooth mikrofon ÇALIŞMAZ** (Switch BT = sadece A2DP çıkış, HFP/mik yok).
- Switch v1/Mariko'da **dahili mik yok**; tek analog giriş 3.5mm jack → `audin` onu default input olarak görür.

## Fizibilite — DOĞRULANDI (engel yok, ~400 satır, hafta sonu işi)
- libnx `audin:u` servisi homebrew NRO'dan **kısıtsız** açılıyor (applet/uygulama ayrımı yok, capability kontrolü yok).
- Resmi `switch-examples/audio/echo/source/main.c` örneği audin capture'ı NRO'dan kanıtlıyor (mik → audout echo).
- `audrec` kısıtı (sadece oyun sesi) **alakasız** — o OUTPUT capture; biz `audin` = INPUT kullanıyoruz.
- Format (sabit): **48000 Hz, 2 kanal (stereo), Int16 LE**. Buffer 0x1000 hizalı.
- WAV yazmak: 44-byte RIFF header + ham Int16 → newlib `fwrite` `sdmc:/`'ye çalışıyor.
- Liste: `opendir`/`stat` + `qsort` (st_mtime) — standart POSIX, libnx'te var.

## libnx çağrı dizisi (iskelet)
```c
audinInitialize();
u32 sr, ch; PcmFormat fmt; AudioInState st; char devOut[0x100];
audinOpenAudioIn("", devOut, 48000, 2, &sr, &ch, &fmt, &st);   // "" = default = headset mik
audinStartAudioIn();
// 0x1000 hizalı 3-4 buffer (örn. BUF=0x8000) memalign + audinAppendAudioInBuffer
// kayıt döngüsü:
//   audinWaitCaptureFinish(&rel,&cnt, 1e8);  // ~0.1s timeout (input poll için)
//   if(cnt) { fwrite(rel->buffer,1,rel->data_size,fp); audinAppendAudioInBuffer(rel); }
//   padUpdate; A basılınca dur
// WAV header'ı gerçek boyutla yeniden yaz (fseek 0), fclose.
audinStopAudioIn(); audinExit();
```
WAV header alanları: NumChannels=2, SampleRate=48000, ByteRate=192000, BlockAlign=4, BitsPerSample=16.
Dosya adı: `rec_YYYYMMDD_HHMMSS.wav` (time()/localtime — saat QuickNTP ile senkron) → isim zaten kronolojik sıralı.

## Build
- devkitPro kurulu (`/opt/devkitpro`, devkitA64 + libnx + make). Scaffold: bu klasörde `Makefile` (template'ten kopyalandı).
- `source/main.c` yazılacak. `Makefile` içinde `APP_TITLE := Voice Recorder`, `APP_AUTHOR := <your name>` ayarlanacak.
- `cd voice-recorder && make` → `voice-recorder.nro` → SD'de `/switch/voice-recorder/voice-recorder.nro`.

## Durum
- [x] Fizibilite araştırması (libnx audin + 3.5mm mik) — TAMAM
- [x] Proje klasörü + Makefile scaffold
- [ ] `source/main.c` (audin capture + WAV + liste + UI) — SONRA
- [ ] derle + SD'ye koy + mikrofonlu headset ile test
