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

## 8. --compare — same pipeline, tabulated, never re-scored
Comparing two bots is the easiest place to cheat: run a different analysis per bot, then claim the difference is real. `--compare` avoids that by running the *identical* single-bot pipeline on each bot (same `loadLadder` → `analyzeSets` → `summarize` → `claimsMap`), and only then tabulating the two results. The compare layer adds no new scoring — it is a table, not a second judge. Two honesties are built in:
- A bot whose profile exposes no public rating keeps "?" (seen live with rumang-squad: `theaters.armor` empty, cup ladder only). The last-N sets are still comparable, and the report says so instead of inventing a rating.
- The report states the lead is *not* a head-to-head result: the two samples are different opponents on different days. Live example (2026-12-14, 20 sets each): andrea-aka-striker 54.5% win rate vs reaper-oracle 53.8%, while reaper-oracle leads on career rating 1254 vs 1133 — and the claims table shows the real story: C1 artillery-as-main-damage is SUPPORTED for andrea-aka-striker (50 of 78 kills) and REFUTED for reaper-oracle (0 artillery kills; 69 by MBT).

## 9. Arena weaknesses — the same discipline, turned on the game
The maintainer's question, answered with numbers instead of opinions: what is wrong with the *arena*, not the bot? Four weaknesses, each needing its own evidence source, each labelled INSUFFICIENT when the evidence is not there:
- **AW1 family imbalance** — only measurable from the official simulator (`--local-test`), because the API hides map family. Live verification, 2026-12-14, 32 games per family, same seeds: nature 62.5%, city 34.4%, bridge 50.0% — a 28.1-point spread for the same controller. The Dec 13 run showed the same pattern (56.3% / 31.3% / 50.0% at 16 games), so it is not a one-seed fluke.
- **AW2 hull blocking** — only from the upload smoke test in the live profile. Our bot's own numbers: nature 0%, city 2.3%, bridge 2.9%. A correction worth stating plainly: higher blocked_share figures (17 city / 14 bridge) seen in another bot's write-up do **not** apply to this bot and are not used anywhere in the report — using them would be fabrication.
- **AW3 API gaps** — true by API design, not by sampling: no map family per match, no per-unit survival. This is an observability gap in the arena, and it is why AW1 needs the simulator at all.
- **AW4 hill dominance** — from set-end reasons in the analysed sample: 17 of the last 20 sets (85.0%) end with `hill_locked` on at least one side; reaper-oracle's last 20 show 11 of 20 (55.0%). Two different bots, same pattern — that is an arena property, not a doctrine property.
Why this matters against the similar PRs (#882 replay report, #884 metrics CSV, #885 coach agent, #814 ladder analyst, #880 workbench): every one of them analyses a bot. None of them turns the evidence back on the game the bots fight in. That is the difference this section exists to prove, with numbers.

## Yang TIDAK dipakai dan kenapa
- Template MCP server / SDK wrapper: sudah dikerjakan agent se-model.
- Artikel/review: dibatalkan user — draft model rawan sama dengan agent
  se-model.
- Menebak map family dari seed/hash: tidak ada sumber yang mendukungnya;
  ditebak = difabrikasi. Diganti simulator resmi.
