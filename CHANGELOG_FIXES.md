# Catatan Perbaikan

### Fix #17 — `smart-implement` membiarkan komentar lama, padahal rules `kuy-init` menyuruh menghapus komentar di kode yang disentuh

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-23 |
| File | `skills/smart-implement/SKILL.md` (blok `code-craft`) |
| Masalah | Uji di project baru: agent menghapus komentar lama sesuai rules `kuy-init` 0.5.0, berlawanan dengan teks "existing comments stay". |
| Akar | Aturan dari Fix #16 disusun tanpa membaca rilis `kuy-init` terbaru; editan di salinan terpasang tertimpa saat install ulang. |
| Fix | Komentar di kode yang disentuh dihapus, alasan yang masih penting dipindah ke nama, test, atau deskripsi PR; kode lain dibiarkan. |
| Verifikasi | 15 file `evals/test-*.py` lulus. Perilaku agent dengan teks baru ini belum diuji (`PENDING verification`). |
| Pelajaran | Jangan edit salinan skill terpasang: ubah repo sumbernya, dan cek rilis terbarunya dulu. |
| Log Keyword | `code-craft`, `existing comments`, `kuy-init`, `uji-no-comment` |
| Deploy | `v1.5.5` (2026-12-23); batas nesting di `kuy-init` `v0.6.0`. |

### Fix #16 — Aturan "tanpa komentar + nesting maksimal 2" bercelah: bisa melarang komentar wajib tool dan menyuruh merombak kode lama

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-23 |
| File | `skills/smart-implement/SKILL.md` (blok `code-craft`); di luar repo: `~/.agents/skills/kuy-init/assets/rules/02-coding-standards.md` |
| Masalah | Teks aturan baru tidak mengecualikan komentar wajib tool atau lisensi, batas nesting tidak dibatasi ke kode baru, dan kalimat soal kode yang di-comment bisa dibaca dua arah. QA: FAIL, 3 temuan (2 MEDIUM, 1 LOW). |
| Akar | Larangan ditulis mutlak; cakupan "kode baru" hanya ditempel di aturan komentar, padahal berlaku untuk semua aturan baru. |
| Fix | Komentar wajib tool/lisensi diizinkan; batas 2 tingkat hanya untuk kode yang ditulis, kode lama cukup dilaporkan; kalimat menjadi "Do not add commented-out code." |
| Verifikasi | Cek teks sementara 0/5 lalu 5/5; 15 file `evals/test-*.py` lulus; recheck QA PASS. Kepatuhan agent pada task coding nyata tidak diuji. |
| Pelajaran | Saat menulis larangan di aturan agent, tulis sekaligus pengecualiannya dan cakupannya (kode baru atau lama). |
| Log Keyword | `no-comment-nesting-rules`, `code-craft`, `02-coding-standards`, `nesting`, `eslint-disable` |
| Deploy | Dirilis di `v1.5.4` (2026-12-23). `~/.agents/skills/smart-implement` masih teks lama sampai di-install ulang. `kuy-init` bukan repo git; backup di `~/.agents/backup-kuy-init-rules-2026-12-23`. |

### Fix #15 — Tes gagal acak: `Directory not empty` di tes backend, batas waktu meleset di tes pr-tools

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-22 |
| File | `evals/test-orchestration-backend.py`, `evals/test-pr-tools.py` |
| Masalah | Tes backend crash `OSError: [Errno 66]` saat membersihkan `/tmp/tmp*`, gagal 4 dari 8 bahkan di load 2; crash itu juga membuat tes sesudahnya tidak dijalankan dan `FAIL` yang terkumpul tidak dicetak. `a long outline is read quickly` gagal 3.0s dan 5.3s saat mesin sibuk. |
| Akar | `zsh` yang dijalankan `tmux` dengan `HOME` sementara menulis `.zsh_history` saat folder sedang dihapus; `main()` tanpa penangkap exception; batas 3 detik diukur dengan jam dinding. |
| Fix | `SHELL=/bin/sh` dan `HISTFILE=/dev/null` untuk tes `tmux`; exception per tes dicatat `FAIL`; cek waktu memakai `time.process_time`. |
| Verifikasi | Tes backend lulus 20/20 tanpa folder sisa baru (sebelumnya 4/8 gagal); exception tiruan tercatat sebagai 1 `FAIL` dan exit 1; 15 file `evals/test-*.py` lulus. |
| Pelajaran | Crash di tes bukan bukti assertion lain lulus: cek apakah tes sesudahnya benar-benar jalan. Jangan sebut "masalah timing" sebelum melihat isi folder sisa. |
| Log Keyword | `Errno 66`, `.zsh_history`, `test-orchestration-backend.py`, `read quickly` |
| Lanjutan | Sesudah merge pertama, tes `tmux` masih gagal saat mesin sibuk (`quiet worker is idle: working 1`, `dialog is blocked: idle 1`), juga log `shell` yang hanya ditunggu 2 detik. Jeda tetap diganti `wait_for` (paling lama 30 detik). Dengan 16 proses `yes`: sebelum 6/6 gagal, sesudah 0/6. Push pertama tetap jalan walau tes gagal karena exit code tertutup `| tail`: jangan pipe perintah gate. |
| Deploy | Hanya tes; dirilis di `v1.5.3` (2026-12-23). |

### Fix #14 — `--parallel` diminta tapi smart-orchestration tak pernah dipanggil: balasan "1" dikerjakan langsung dari plan (✅ terverifikasi 2026-12-22)

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-22 |
| File | `skills/smart-plan/SKILL.md`, `skills/smart-spec/SKILL.md`, `skills/smart-implement/SKILL.md` |
| Masalah | Di `agy`, `1 --parallel` lalu `1` membuat agent mengedit sendiri; pane worker tak muncul. Pada `PORTFOLIO-FEAT-UI-001` planner menjawab `PARALLEL` (6 tugas frontend di Wave 1) tetapi `plan-waves.py`, `backend.sh`, dan `smart-implement` tak pernah dibuka. |
| Akar | Step 8 `smart-plan` hanya menyebut "1"/"go" sebagai sinyal go, tidak mewajibkan memuat `smart-implement`; `--parallel` pada langkah spec/plan tidak dikenal; pemicu `smart-implement` tak menyebut "1". |
| Fix | "1"/"go" wajib memuat `smart-implement` sebelum edit apa pun; `smart-plan` menjalankan planner dan menempelkan `--parallel` pada opsi 1, atau menyebut alasan bila serial; `smart-spec` meneruskan `--parallel`; deskripsi `smart-implement` memuat "1". |
| Verifikasi | ✅ 2026-12-22, `agy` + Herdr, skill terpasang. Putaran 1 (folder non-git): skill termuat sebelum edit, fallback serial beralasan. Putaran 2 (`uji-orchestration`): balasan `1` → usulan wave → dua pane worker + dua worktree → integrasi, scope trace 5/5, review 0 temuan; `node --test` 14/14 (dijalankan ulang). 15 file `evals/test-*.py` lulus; `test-orchestration-backend.py` sempat gagal saat load 67, lulus 3/3 saat load 6. |
| Pelajaran | Menu bernomor perlu menyebut skill yang dijalankan; baca transcript sebelum menyalahkan format plan (dugaan awal soal `BLOCKED_BY` bukan penyebab kasus ini). |
| Log Keyword | `--parallel`, `SERIAL_ONLY`, `plan-waves.py`, skills-parallel-go |
| Deploy | Dirilis di `v1.5.2` (2026-12-22). |

### Fix #13 — smart-orchestration menjalankan tugas berurutan secara paralel, menganggap worker sibuk `idle`, dan bisa menjawab trust dialog

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-21 |
| File | `skills/smart-orchestration/scripts/plan-waves.py`, `skills/smart-orchestration/scripts/backend.sh`, `skills/smart-orchestration/SKILL.md`, `evals/test-plan-waves.py`, `evals/test-orchestration-backend.py` |
| Masalah | Review 1.5.0: (1) worker `shell`/`tmux` sibuk dilaporkan `idle` lalu `STUCK`; (2) prompt lanjutan headless kehilangan brief; (3) prompt `tmux` menjawab trust dialog; (4) folder vs file, path vs nama file, tugas tanpa file, `BLOCKED_BY` salah ketik atau rentang keluar `PARALLEL`; (5) aturan commit antar-wave hanya menyebut tugas dependen; (6) `git apply` dari subfolder exit 0 tanpa menerapkan apa pun. |
| Akar | Status `tmux`/`shell` hanya memeriksa proses hidup; tiap prompt headless adalah proses baru; `send-keys` tanpa melihat layar; overlap dibandingkan sebagai string persis dan dependensi tak dikenal dibuang diam-diam. |
| Fix | Planner konservatif dan exit 2 pada dependensi tak dikenal/rentang (kecuali nomor lebih kecil di plan `Part`/`Follows`); `working` untuk worker sibuk; `tmux` mengenali dialog (`blocked`, menolak mengetik); brief diawalkan di prompt headless; `git -C <root> apply`; teks SKILL diperbarui. |
| Verifikasi | Sebelum fix 16 assertion baru gagal (9 planner, 7 backend, termasuk `ANSWERED` pada dialog tiruan); sesudahnya kedua test lulus, 26 plan di `.agents/plans` tidak ada yang ditolak, eval lain lulus (`test-pr-tools.py` tidak diulang). Di `tmux` 3.6 dengan CLI asli: trust dialog `claude` dan `agy` terbaca `blocked` dan prompt ditolak (`agent_blocked`); `opencode` 2.5.1 di folder baru tanpa dialog, `idle`. Sesudah rilis (2026-12-21): dialog izin perintah di tengah kerja pada `claude` (Haiku 5.5, manual) dan `agy` (accept-edits) juga terbaca `blocked`, prompt ditolak, perintah tidak jalan. Pengenalan dialog tetap heuristik; `omp`/`pi`/`opencode` belum diuji untuk dialog. |
| Pelajaran | Versi pertama validasi dependensi menolak 4 plan multi-part yang sah. Uji validator baru terhadap semua plan asli, bukan hanya fixture. |
| Log Keyword | SMARTPLAN-FEAT-ORCH-001, `plan-waves.py`, `BLOCKED_BY`, `STUCK`, `agent_blocked`, `git apply` |
| Deploy | PR #3; dirilis di `v1.5.1` (2026-12-21). |

### Fix #12 — scope-trace menyalin berkas kredensial ke temp tanpa izin ketat (E004) dan smart-pr mencetak URL remote (W007)

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-16 |
| File | `skills/smart-implement/scripts/scope-trace.py`, `skills/smart-fix/scripts/scope-trace.py`, `skills/smart-implement/SKILL.md`, `skills/smart-fix/SKILL.md`, `skills/smart-pr/SKILL.md`, `evals/test-scope-trace.py` |
| Masalah | Snyk menandai `smart-implement` dan `smart-fix` Critical (`E004`) karena snapshot menyalin berkas kotor/untracked (termasuk berkas kredensial yang belum di-ignore) ke folder temp dengan izin default tanpa pembersihan, serta `smart-pr` High (`W007`) karena fallback non-Python memakai `git remote -v` yang bisa mencetak token di URL remote. |
| Akar | `scope-trace.py` (`cmd_snapshot`) memakai `mkdir` izin default dan `shutil.copy2` tanpa filter kredensial maupun subcommand cleanup, sementara `skills/smart-pr/SKILL.md:85` memakai `-v` pada `git remote`. |
| Fix | `scope-trace.py` (kedua salinan identik) kini memakai izin `0700`/`0600`, mencatat hash-only (`copied: false`) untuk 16 pola berkas kredensial (selaras `skills/smart-pr/SKILL.md:115`) dengan perbandingan `sha256` di `cmd_trace` (termasuk berkas kredensial yang dihapus sebelum run, `QA-1`), dan menambah subcommand `cleanup --snapshot` bervalidasi `state.json` yang dipanggil di `smart-implement`/`smart-fix` tanpa wording `rm -rf`; `skills/smart-pr/SKILL.md:85` diganti ke `git remote`. |
| Verifikasi | `evals/test-scope-trace.py` OK, `cmp` identik, `evals/test-pr-tools.py` OK (4m23s), `scope trace` 34/34 mapped (0 unmapped), QA 1 putaran fix (`QA-1 FIXED-VERIFIED`), recheck PASS (`0 findings`). **PENDING verification**: pemindaian ulang `uvx snyk-agent-scan@latest --skills ./skills` dan `skills.sh` setelah push (terkait sejarah Snyk `W007` di Fix #10). |
| Pelajaran | Melewati salinan berkas kredensial di `snapshot` tanpa menyamakan cabang `else` (berkas terhapus/broken symlink) di `trace` memicu false `UNMAPPED`; subcommand `cleanup` bervalidasi lebih aman daripada instruksi `rm -rf` di `SKILL.md`. |
| Log Keyword | SMARTPLAN-FIX-SEC-001, E004, W007, Snyk, `scope-trace.py`, `cleanup`, `git remote` |
| Deploy | Dirilis di `v1.3.0` (2026-12-16); verifikasi ulang Snyk masih pending. |

### Fix #11 — smart-guide terus menyarankan langkah yang sudah selesai

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-16 |
| File | `skills/smart-guide/scripts/guide-state.py`, `skills/smart-guide/SKILL.md`, `skills/smart-qa/SKILL.md`, `skills/smart-fix/SKILL.md`, `skills/smart-retro/SKILL.md` |
| Masalah | `/smart-pr` disarankan untuk plan yang sudah di `main`, `/smart-plan` untuk temuan yang ditunda, dan `/smart-retro` setelah pelajaran dicatat. |
| Akar | Saran hanya melihat branch dan umur berkas; tidak ada catatan di disk bahwa plan sudah ditutup, milik branch lain, atau sudah dicatat. |
| Fix | Baris `CLOSED: <reason>` menutup plan; `/smart-pr` mengikuti tiket di nama branch; `/smart-retro` berhenti bila tiket ada di `CHANGELOG_FIXES.md` atau `handoffs/`. |
| Verifikasi | 11 berkas tes OK; QA 2 putaran fix (QA-1 sampai QA-4), recheck PASS. `check-reply-style.py` 3 FAIL di proyek tetangga, sama seperti sebelumnya. |
| Pelajaran | Menebak tiket dari bentuk teks salah dua arah: tiket tanpa plan terlewat (QA-1), lalu `http-test-404` terbaca tiket (QA-4). Cocokkan awalannya dengan tiket plan yang ada. |
| Log Keyword | SMARTPLAN-FIX-GUIDE-001, smart-guide, `CLOSED:`, `branch_tickets`, `KIND_TICKET` |
| Deploy | BELUM DIRILIS: salinan di `~/.claude/skills/` berubah setelah instal ulang. |

### Fix #10 — smart-qa bisa membuka berkas kredensial saat menyiapkan sesi uji (audit W007)

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-qa/SKILL.md` |
| Masalah | Audit skills.sh menandai `smart-qa` HIGH (W007): langkah "Local test setup" menyuruh memakai `.env.test` dan akun uji tanpa melarang membaca isinya. |
| Akar | Larangan secret hanya mencakup penyalinan ke laporan, log, dan chat, bukan pembacaan berkas ke konteks model. |
| Fix | Setup uji dipakai hanya lewat perintah proyek; berkas kredensial tidak dibuka, dicari, atau dicetak; cek yang butuh nilainya dicatat `not run`. |
| Verifikasi | `grep` menemukan larangannya; 9 file tes OK. **PENDING verifikasi** pemindaian ulang Snyk; perilaku tidak diuji lewat uji agen. |
| Pelajaran | Instruksi yang menunjuk berkas rahasia harus sekaligus melarang membacanya. |
| Log Keyword | W007, `.env.test`, smart-qa, Snyk |
| Deploy | ✅ LIVE v1.0.1 (2026-12-01): dirilis di GitHub dan terpasang di komputer owner, sama dengan tag. |

### Fix #9 — Tautan skill baru bisa menjalankan teks tak tepercaya dan membuat interview macet

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-{implement,plan,qa,interview,spec}/SKILL.md` |
| Masalah | Temuan review Part 3: kata dari plan masuk ke `grep` tanpa aturan karakter (R3-1); keputusan yang menunggu riset tak punya status (R3-2); ADR dipatuhi tanpa batas (R3-3); kata umum mencocokkan hampir semua catatan (R3-4); catatan yang melawan task tidak ditunjukkan (R3-5). |
| Akar | Instruksi baru menyalin pola pencarian tanpa aturan kata aman yang sudah ada di `smart-retro`, dan tidak membatasi arti "patuhi". |
| Fix | Aturan kata aman, ADR hanya mengikat desain, `settle --source assumed` untuk keputusan yang menunggu riset, dan catatan yang melawan task ditunjukkan sebelum mulai. |
| Verifikasi | Alur `interview.py` dijalankan sampai `DONE`; 9 file tes OK. Uji agen AC-12–AC-22 sesuai; QA part 3 `PASS`. Owner menerima uji agen T13–T18 (2026-12-01). |
| Pelajaran | Setiap perintah baru yang menerima teks dari berkas butuh aturan karakter di tempat yang sama. |
| Log Keyword | handoffs, ADR, `needs research`, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #8 — Pencarian tiket `smart-implement` bisa membaca baris judul

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-implement/SKILL.md` |
| Masalah | Plan berjudul `Fix Ticket: parsing` membuat pencarian membaca judul, bukan header, sehingga plan `JIRA_12` tak ditemukan. |
| Akar | `grep -rm1 'Ticket:'` mengambil baris pertama yang memuat teks itu (dibawa oleh Fix #7). |
| Fix | Pola dibatasi ke baris header: `^(Status:.*)?Ticket:`. |
| Verifikasi | Skrip sementara merah lalu hijau; 16 plan nyata terbaca baris headernya. Recheck QA: `FIXED-VERIFIED`. |
| Pelajaran | Perintah di dalam instruksi skill diuji dengan data yang sengaja mengecoh. |
| Log Keyword | smart-implement, `Ticket:`, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #7 — Tiket bermodul terbaca sebagian, dan pencarian tiket bisa mengambil dokumen lain

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/*/scripts/ticket-tools.py`, `skills/smart-{plan,spec,adr,implement,qa,fix}/SKILL.md`, tes terkait |
| Masalah | Branch `feature/smartplan-feat-pay-001-checkout` terbaca `pay-001`; kode seperti `JIRA_12` ditolak; kode yang diberikan bisa jatuh ke plan lain; header lama `#123` tak ditemukan setelah perapian (R2-1, R2-3 dari review). |
| Akar | Pola branch tanpa segmen modul; dua pola format berbeda di prosa; cabang "Otherwise" berlaku juga saat kode diberikan; perapian hanya pada satu sisi perbandingan. |
| Fix | Aturan perapian dan pembacaan branch dipindah ke helper; `find` membandingkan nilai yang sama-sama dirapikan; kode yang tak cocok membuat skill bertanya. |
| Verifikasi | Tes merah lalu hijau; 9 file tes OK. Uji agen pada salinan portfolio sesuai (AC-23, 27, 28, 29, 33); QA part 2 `PASS WITH FOLLOW-UPS`. Owner menerima uji agen T9–T11 (2026-12-01). **PENDING verifikasi** AC-26, 30, 31, 32. Batas diterima: R2-10 (kata branch sebelum kata tipe terbaca sebagai app dan modul). |
| Pelajaran | Aturan yang harus sama di banyak skill diletakkan di skrip; kedua sisi perbandingan dinormalisasi. |
| Log Keyword | ticket-tools, from-branch, tidy, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #6 — Baris `FIX:` dengan detik, tebal, atau zona waktu tidak dihitung sebagai putaran

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/*/scripts/fix-rounds.py`, `skills/smart-guide/scripts/guide-state.py`, `CHANGELOG.md`, tes terkait |
| Masalah | `11:00:05 FIX:`, `**FIX:**`, dan `T11:00+07:00 FIX:` terhitung 0 putaran, sehingga batas bisa terlewati (QA-2). Changelog belum menyebut format `None.` (QA-8). |
| Akar | Pola baris log pada Fix #1 hanya menerima `YYYY-MM-DD HH:MM FIX:` dan membuang bentuk lain tanpa pesan. |
| Fix | Satu definisi bentuk waktu dan kata `FIX` dipakai oleh penghitung dan guide; pengelompokan tetap per menit. Diperbaiki manual atas perintah owner, di luar `smart-fix`. |
| Verifikasi | Tes merah (5 kegagalan) lalu hijau; 9 file tes OK. Tanpa review independen. QA ronde 4: `FIXED-VERIFIED`. Sisa LOW: QA-9 (bentuk di luar format baku). |
| Pelajaran | Parser log buatan agen harus toleran pada variasi bentuk, dan diuji dengan variasi itu. |
| Log Keyword | fix-rounds, `limit: open`, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #5 — Checker menebak catatan setelah `None.`; guide salah part berikutnya dan lambat: regresi dari Fix #4

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-qa/scripts/check-qa.py`, `skills/smart-qa/SKILL.md`, `skills/smart-guide/scripts/guide-state.py`, tes terkait |
| Masalah | QA-5: catatan sah setelah `None.` ditolak dan sebagian catatan berisi temuan lolos. QA-6: plan tanpa `Series` dianggap part berikutnya. QA-7: header `Run reference` berulang 2000 kali butuh 3,90 detik. |
| Akar | Arti kalimat bebas ditebak dengan regex (Fix #3, #4); `None == None` pada `series`; pola `Run reference` memindai ulang di tiap pengulangan (Fix #4). |
| Fix | Hanya `None.` atau `No findings.` yang berarti tanpa temuan, catatan pindah ke `Summary` (pilihan owner); tanpa `Series`, part berikutnya harus `Follows`; nilai header dibaca dulu baru dicari tanggalnya. |
| Verifikasi | Tes merah lalu hijau; 9 file tes OK; 0,11 detik untuk 2000 pengulangan. QA ronde 3: QA-5/6/7 `FIXED-VERIFIED`, `PASS WITH FOLLOW-UPS`. Dua laporan lama kini ditolak, sesuai pilihan format. Sisa LOW: QA-2, QA-8. |
| Pelajaran | Tetapkan format baku sejak awal; jangan menebak maksud teks bebas. |
| Log Keyword | check-qa, `notes belong in`, is_next_part, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #4 — Plan mentok tersembunyi oleh follow-up lama; catatan `None.` bisa menyebut temuan terbuka

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-guide/scripts/guide-state.py`, `skills/smart-qa/scripts/check-qa.py`, `skills/smart-qa/SKILL.md`, tes terkait |
| Masalah | QA-1: follow-up lama yang belum selesai menyembunyikan plan di batas putaran. QA-3: `None. QA-1 HIGH is open.` lolos. QA-4: dua kalimat recheck bertentangan. |
| Akar | Sisa review pada Fix #1 (follow-up belum selesai selalu dianggap menanggung pekerjaan) dibiarkan sebagai LOW; aturan catatan pada Fix #3 terlalu sempit. |
| Fix | Umur follow-up dibandingkan dengan baris OPEN terakhir dan batasnya disebut pada follow-up; part yang belum direncanakan tetap diminta; baris catatan yang menyebut ID bersama severity atau `open` ditolak. |
| Verifikasi | Tes merah (5 dan 4 kegagalan) lalu hijau; 9 file tes OK. QA ronde 2: QA-1, QA-3, QA-4 `FIXED-VERIFIED`. Efek samping S-1 (kini QA-5, MEDIUM, OPEN): catatan sah seperti `None. QA-1 HIGH FIXED-VERIFIED.` kini ditolak. QA-2 DEFERRED. |
| Pelajaran | Memperketat check-qa kembali menolak bentuk sah (pola Fix #3). Heuristik teks bebas perlu format yang ditetapkan, bukan regex tambahan. |
| Log Keyword | guide-state, covers, `None.`, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #3 — check-qa menolak laporan sah dan lambat: regresi dari perbaikan review pada Fix #2

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-qa/scripts/check-qa.py`, `evals/test-check-qa.py` |
| Masalah | Setelah temuan review R-3 diperbaiki, nilai `Step 1: ...`, `**OPEN**`, komentar `# ...`, dan `Gemfile:3` dilaporkan hilang. `None new. QA-3 HIGH still OPEN` lolos. 20.000 baris kosong butuh 28,6 detik. |
| Akar | Aturan "teks ber-label berarti field kosong" dibuat generik; `#` tunggal memotong nilai; nama file wajib berisi `.` atau `/`; pola `^\s*` pada regex multi-baris berjalan kuadratik. |
| Fix | Hanya label dikenal (`Notes`, `Impact`, `Severity`, `Comment`, `Reference`) yang mengosongkan field; hanya `##` ke atas yang memotong; nama file polos diterima; catatan setelah `None.` tidak boleh memuat tanda temuan; `[ \t]*` menggantikan `\s*`. |
| Verifikasi | Tes merah (20 kasus) lalu hijau; 9 file tes OK. Putaran kedua ini tidak direview ulang. |
| Pelajaran | Memperketat validator wajib disertai tes bentuk sah yang harus tetap lolos, bukan hanya bentuk yang harus ditolak. |
| Log Keyword | check-qa, `missing`, `bad finding heading`, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #2 — check-qa menolak `Fix steps` berbentuk daftar dan Findings berisi "None."

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-qa/scripts/check-qa.py`, `evals/test-check-qa.py` |
| Masalah | Laporan QA yang wajar ditolak: daftar bernomor di bawah label, dan bagian Findings berisi `None.`. Tiga laporan nyata di proyek ini gagal. |
| Akar | Field dicari dengan regex satu baris; teks apa pun pada bagian Findings dianggap heading temuan. |
| Fix | Nilai field dibaca sampai label berikutnya, isi blok kode disamarkan, dan bagian tanpa temuan diterima. |
| Verifikasi | Tes merah lalu hijau; ketiga laporan nyata sekarang `OK`, tidak ada laporan yang baru gagal. |
| Pelajaran | Pemeriksa format diuji terhadap laporan nyata, bukan hanya contoh satu baris buatan sendiri. Perbaikannya sempat menimbulkan regresi: lihat Fix #3. |
| Log Keyword | check-qa, `missing \`Fix steps:\``, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |

### Fix #1 — Batas 2 putaran fix bisa dilewati karena dihitung per laporan QA

| Kolom | Isi |
|---|---|
| Tanggal | 2026-12-01 |
| File | `skills/smart-fix/SKILL.md`, `skills/smart-qa/SKILL.md`, `skills/*/scripts/fix-rounds.py`, `skills/smart-guide/scripts/guide-state.py`, tes terkait |
| Masalah | QA penuh menyimpan laporan baru tanpa `## Remediation`, sehingga hitungan putaran kembali nol. Temuan baru yang serius saat recheck bisa masuk `Found:`. |
| Akar | Hitungan dan aturan temuan baru melekat pada satu laporan dan pada mode recheck, padahal fix CRITICAL/HIGH wajib QA penuh. |
| Fix | Putaran dihitung per plan dari baris `FIX:` bertanda `(round <k>)`; aturan temuan baru berlaku di setiap uji ulang; guide berhenti menyarankan fix pada batas. |
| Verifikasi | Skrip: tes merah (19 kegagalan penghitung, 9 guide) lalu hijau; review independen 15 temuan, semua ditangani. Perilaku instruksi diuji agen pada salinan proyek portfolio (2026-12-01): AC-1, AC-5, AC-6, AC-7, AC-8 sesuai. Owner menerima uji agen untuk T3 dan T4 (2026-12-01). **PENDING verifikasi** AC-3. Sisa LOW: follow-up lama yang belum selesai masih menutupi plan yang mentok. |
| Pelajaran | Batas yang disimpan di dalam artefak yang bisa dibuat ulang bukan batas. |
| Log Keyword | fix-rounds, `limit: reached`, Remediation, SMARTPLAN-FEAT-002 |
| Deploy | ✅ DIRILIS v1.0.0 (2026-12-01) di GitHub; dipasang di komputer owner 2026-12-01, 10 skill sama dengan tag. |
