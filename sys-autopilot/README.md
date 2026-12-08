# sys-autopilot — Switch'i PC'den uzaktan kontrol (düşük bellek yamalı)

Upstream: TooTallNate/sys-autopilot 1.5.0 (commit `UPSTREAM_COMMIT`), title id `4200000000004150`, port **4150**.
Token: `~/.config/sys-autopilot/token` (PC) = `sdmc:/config/sys-autopilot/config.ini` `token=` (Switch). Repoya koyma.

## Kullanım
```bash
./switch.sh status              # pil, FW, heap
./switch.sh screenshot a.jpg    # ekran görüntüsü
./switch.sh GET '/files?path=/atmosphere/crash_reports'
./switch.sh POST /input/tap '{"buttons":["A"]}'
./switch.sh ip                  # IP'yi bulur; önce ~/.cache/switch-ip, olmazsa LAN'i tarar (~5 sn)
```
Aynı WiFi yeter, port açmaya gerek yok. `switch.local` (mDNS) bu PC'de çözülmüyor (nss-mdns yok), bu yüzden tarama.
Router'da DHCP sabitleme yapılırsa (veya `SWITCH_IP` ortam değişkeni verilirse) tarama hiç gerekmez.

## Neden yama? (2026-09-27)
Orijinal 1.5.0 boot2 ile açılışta **am çöküyordu: 2001-0132 (0x10801, svc LimitReached)**.
FW 22'de System resource limit dar. memprobe ile **ölçüldü**:
- sys-autopilot yokken System grubunda boş: **4.645 MiB**
- orijinal sys-autopilot statik ayak izi: ~6.7 MiB (4 MiB heap + 1 MiB install chunk + ...) -> sığmıyor, am açılamıyor
- yamalı: **1.965 MiB** -> sonrası boş **2.68 MiB**; boot2 ile reboot test edildi, sorunsuz.
- Heap 512 KiB, ölçülen tepe 315 KiB (`/status` -> `heap`).

`low-memory.patch` değişiklikleri: INNER_HEAP 4 MiB->512 KiB, `/install` kapalı (`AUTOPILOT_INSTALL_ENABLED 0`,
501 döner; oyun kurulumu Sphaira/CyberFoil ile), `es` servisi ve ns:am2 alt-oturumu yok, titles tamponu tekil
ve TITLES_MAX 128, bsd session 4->3, handle_table 256->128, `/status`'a heap istatistiği.

Diğer boot2'lerin kullanımı (KiB): nx-ovlloader 4348 (Ultrahand heap'i, en büyük), sys-con 1452, sys-tune 812,
MissionControl 704, sys-clk 496. Yeni boot2 sysmodule eklemeden önce **memprobe çalıştır**; boş < ~1.5 MiB kalırsa am çöker.

## Yeniden derleme / kurulum
```bash
git clone https://github.com/TooTallNate/sys-autopilot sa && cd sa && git checkout $(cat ../UPSTREAM_COMMIT)
git apply ../low-memory.patch
docker run --rm -v "$PWD":/src -w /src devkitpro/devkita64 make -j4
# sys-autopilot.nsp -> sdmc:/atmosphere/contents/4200000000004150/exefs.nsp  (+ flags/boot2.flag)
```
Derlenmiş `exefs.nsp` bu depoda yok; kendin derle.

`local-changes.patch`: upstream commit'e göre çalışma ağacındaki tüm yerel değişiklikler (low-memory yamasını da içerir; ek olarak `/input/touch`, `/input/swipe`, `/idle`, pm araçları). Bu ek kısımlar burada belgelenmemiş ve bu depo hazırlanırken derlenip test edilmedi.

## memprobe
`memprobe/` — hbmenu'den çalışan NRO. Atmosphère pm:dmnt 65001 (AtmosphereGetCurrentLimitInfo) ile
System limitini, süreç başı belleği yazar; sys-autopilot'u pm:shell ile başlatıp tekrar ölçer.
Çıktı: ekran + `sdmc:/memprobe.txt` (`./switch.sh GET '/files?path=/memprobe.txt'`).
