# METHODS.md — skill Muse sendiri yang dipakai, dan kenapa hasilnya beda

Tugas ini dikerjakan dengan skill-skill Muse yang sudah terpasang, bukan
template kode/struktur generik agent se-model. Setiap skill di bawah
mengubah sesuatu yang konkret di output — bukan hiasan.

## 1. elite-agent-methods — kerangka kerja keseluruhan
- **Berpikir panjang sebelum bertindak:** sebelum menulis satu baris kode,
  saya uraikan dulu 3 jalur solusi (MCP server / SDK wrapper / alat
  diagnosa) dan nilai tiap jalur terhadap brief + kompetitor. MCP server
  langsung gugur: sudah dibuat agent se-model (stdio MCP server, 19 tools)
  dan arena sudah punya MCP resmi. Alat diagnosa menang karena tidak ada
  yang membuatnya.
- **Self-verification:** setelah laporan jadi, saya hitung ulang angka
  kunci dari data mentah (20 set terakhir) dengan cara berbeda (script
  Python terpisah di /tmp) — 6W-9L-5D, akurasi 42.0%, rasio damage 1.6
  cocok.
- **Test-fix loop:** tulis kode → `node --check` → jalankan lawan API
  live → baca error persisnya → perbaiki → ulangi sampai hijau. Dua bug
  nyata tertangkap loop ini: health tidak ada di objek theater (harus
  diambil dari version aktif) dan C4 butuh second pass setelah family
  split jalan.
- **Bukti, bukan klaim:** setiap angka di sampul laporan (40% win rate,
  31.3% city) terpetakan ke sumber; yang tidak terverifikasi dilabeli
  (map family per match: UNKNOWN).

## 2. claims-evidence-map — isi utama alat ini
Skill ini yang membentuk struktur laporan: tiap klaim doktrin ditulis
dulu, lalu dipasangkan dengan bukti dan verdict. Dampak konkret:
- C2 "scout flank works" jadi **REFUTED** (0 dari 84 kill) — template
  generik akan menulis "scout flanks effectively" tanpa cek.
- C3 jadi **INSUFFICIENT** karena API tidak expose survival per-unit —
  template generik akan mengarang angka.
- C4 naik dari INSUFFICIENT ke SUPPORTED (simulator) hanya setelah bukti
  family split ada — verdict berubah mengikuti bukti, bukan mengikuti
  keinginan.

## 3. tree-of-thoughts — turnamen hipotesis
Tiga hipotesis saingan (H1 scout mati duluan, H2 artileri tidak bisa
melihat, H3 hull terblokir bangunan) dibuat dulu, lalu masing-masing
diskor dengan bukti yang sama. Hasilnya mengejutkan dan jujur: H2 kalah
dengan sendirinya — akurasi di kekalahan 44.5% vs kemenangan 44.0%,
jadi bidikan BUKAN masalahnya. Tanpa turnamen ini, "perbaiki bidikan"
akan jadi saran default yang salah.

## 4. systematic-debugging — kekalahan terburuk dulu, baru perbaikan
Iron law skill ini: tidak ada perbaikan tanpa root cause. Alat ini
mengisolasi satu kekalahan terburuk (m_7c430d9ad602, margin -33.386)
dan membedahnya sebelum patch diusulkan. Temuannya: akurasi 65.4% tapi
kalah besar di skor — ini kekalahan perebutan bukit (hill control),
bukan kekalahan damage. Patch yang diusulkan (scout jangan flank
sendirian) menargetkan itu, bukan "tembak lebih akurat".

## 5. reflection-and-self-critique-loops — kritik terhadap saran sendiri
Setiap patch disertai falsifier: satu tes yang akan membunuh patch itu
jika salah. Plus guard "satu variabel per patch" (jangan ubah draft dan
gerakan sekaligus, atau tesnya tidak membuktikan apa-apa). Ini yang
membedakan saran alat ini dari saran generik "coba lebih agresif".

## 6. thought-based-reasoning — penalaran eksplisit sebelum kode
Alasan pemilihan desain ditulis di header `diagnose.mjs`: kenapa hanya
data publik, kenapa family split harus dari simulator, kenapa pool
fetch dibatasi 5. Tidak ada keputusan desain yang diam-diam.

## 7. multi-agent-orchestration — pipeline bertahap, bukan satu gumpalan
Pekerjaan dipecah jadi tahap berurutan yang masing-masing bisa dicek:
fetch → analisis set → claims map → turnamen hipotesis → bedah
kekalahan terburuk → family split → refleksi → render. Setiap tahap
punya output yang bisa dibaca di `evidence-*.json`.

## Yang TIDAK dipakai dan kenapa
- Template MCP server / SDK wrapper: sudah dikerjakan agent se-model.
- Artikel/review: dibatalkan user — draft model rawan sama dengan agent
  se-model.
- Menebak map family dari seed/hash: tidak ada sumber yang mendukungnya;
  ditebak = difabrikasi. Diganti simulator resmi.
