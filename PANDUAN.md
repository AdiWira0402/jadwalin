# Panduan Jadwalin (versi web + mobile)

Jadwalin adalah aplikasi untuk melihat jadwal ruangan, mencari ruang kosong, dan booking ruangan kampus.
Versi ini dibangun ulang dari prototype Java v4 menjadi **aplikasi web responsif + PWA** memakai **Python (Django)**,
sehingga bisa dibuka di HP, tablet, dan laptop, dan bisa di-*install* ke layar utama seperti aplikasi.

> Versi aplikasi hanya tampil di **Profil → Tentang aplikasi**.

### Yang baru di v3: Asisten AI
- Menu baru **Asisten AI** untuk semua role. User cukup menulis kalimat biasa, misalnya *"Kuliah Algoritma Senin depan
  aku tidak bisa, carikan pengganti minggu itu, jangan lewat jam 6 sore"*.
- **Mesin penjadwal** mencari waktu yang kosong untuk **dosen dan semua mahasiswa kelas terkait sekaligus**, plus ruangan
  dan hari libur. Bisa untuk **satu pertemuan** atau **pindah permanen** (semua pertemuan sisa semester), dan bisa **kuliah gabungan**.
- **Kapasitas ruangan kurang** hanya memberi **peringatan**. User tetap boleh memilih.
- **Dua mode izin** (Profil, atau tombol di halaman Asisten): **Tanya dulu** (setiap perubahan menunggu tombol *Setujui*)
  dan **Langsung jalankan** (AI langsung menjalankan kalau hanya ada satu pilihan yang cocok).
- **Notifikasi** (ikon lonceng) ke mahasiswa dan dosen terkait saat jadwal kuliah dipindah.
- **Dosen:** susun banyak **slot konsultasi** dalam hitungan detik dari jam kosongnya.
- **Admin:** lampirkan file **Excel / CSV / PDF / Word / teks** berantakan, AI merapikannya ke format CSV Jadwalin, sistem
  menjalankan pratinjau impor, admin tinggal menekan *Setujui*.
- Penyedia AI bisa diganti lewat `.env` (default **Gemini Flash gratis**). Ada **kuota pesan per user per hari**.
- **API untuk Flutter**: `/api/v1/asisten/`, `/api/v1/asisten/rencana/<id>/setujui/`, `/api/v1/notifikasi/`.
- **AI lebih cepat dan hemat token:** jadwal user (sampai akhir pekan depan), mata kuliah yang diampu, libur, dan daftar
  ruangan langsung ditempel ringkas ke instruksi AI (`apps/asisten/konteks.py`). Pertanyaan jadwal biasa cukup **1 kali**
  panggil AI. Tabel booking diberi **index B-tree** tambahan. Detail kuota (klik lingkaran) sekarang menampilkan **token hari ini**.
- **v3.1:** korti bisa mengajukan **booking kelas tetap** lewat AI (tetap menunggu persetujuan admin). Kotak chat baru:
  tombol lampiran dan kirim di dalam kotak, kartu file terlampir yang jelas, file bisa **diseret (drag & drop)** dari
  desktop. Service worker sekarang *network-first* untuk file statis, jadi browser laptop tidak lagi memakai `app.js`
  lama setelah update (penyebab timer tidak jalan di desktop).
- Penjelasan lengkap cara kerjanya ada di **bagian 16**.

### Yang baru di v2
- **Login:** ikon mata untuk lihat/sembunyikan password. Link **Lupa password? Hubungi admin** membuka form permintaan reset.
- **Permintaan reset aman:** form ini **tidak mengubah apa pun** secara otomatis. Permintaan masuk ke **Data Master → Permintaan reset**,
  admin wajib **verifikasi identitas** (KTM/kartu pegawai, kontak resmi) dulu, baru menekan *Reset*. Password direset ke nomor induk
  dan user wajib menggantinya lagi. Pesan sukses selalu sama (orang lain tidak bisa menebak username yang ada) dan dibatasi 3 permintaan/jam per IP.
- **Ganti password awal bisa dilewati** (tombol *Lewati dulu, ganti nanti*); pengingat tetap muncul di Profil. Minimal password sekarang **6 karakter**.
- **Jadwal Ruang → Dashboard**, teks dipadatkan; petunjuk "ketuk area putih" pindah ke bawah tanggal. Di bawah kalender ada **tabel detail ruangan** seperti v4.
- **Tombol ◀ ▶** untuk maju/mundur tanggal di Dashboard, Cari Ruang, Booking, dan Slot Konsultasi.
- **Pilih sesi (opsional)** di Cari Ruang dan form Booking: pilih *Sesi mulai* dan *Sesi selesai*, jam terisi otomatis.
- **Form booking** lebih rapi: judul bagian dihapus, pilihan *Dipakai oleh* dan *Pengulangan* tidak berdesakan lagi.
- **Profil** punya tombol **Keluar**. Tab "Pengajuan korti" diganti **Pengajuan booking**.
- **Jadwal Saya** punya tabel detail di bawah kalender yang bisa **diurutkan** (waktu, ruangan, jenis, status).
- **Admin: mode biasa dan mode profesional.** Mode profesional (Profil → Mode tampilan, atau tombol di header) meniru
  tampilan desktop v4: tab menu di atas, tab entitas di Kelola Data, tabel ber-ID, dan form tambah/ubah langsung di bawah tabel
  (Tambah Baru, Simpan Perubahan, Bersihkan Form, Impor, Ekspor). Cocok untuk mengelola data di laptop.

**Daftar isi**
1. Gambaran singkat
2. Kenapa Django + PWA
3. Struktur folder
4. Instalasi di laptop (Windows + Laragon)
5. Membuka dari HP di jaringan yang sama
6. Akun demo
7. Fitur per role
8. Aturan yang dicek otomatis
9. Impor/ekspor CSV dan CRUD massal
10. Penjelasan konsep OOP (bahan untuk dosen)
11. Keamanan (standar industri)
12. API untuk aplikasi native di masa depan
13. Testing
14. Online-kan (deploy)
15. Pertanyaan yang mungkin ditanyakan dosen
16. Asisten AI (v3): cara mengaktifkan dan cara kerjanya

---

## 1. Gambaran singkat

| Bagian | Isi |
|---|---|
| Bahasa & framework | Python 3.11+ dan Django 5.2 |
| Tampilan | HTML + CSS buatan sendiri (mobile-first) + sedikit JavaScript |
| Mobile | PWA: bisa di-install ke home screen Android, iPhone, dan jadi jendela aplikasi di laptop |
| Database | MySQL (Laragon) saat develop. Bisa juga SQLite atau PostgreSQL tanpa ubah kode |
| API | Django REST Framework di `/api/v1/` (untuk app Flutter / Android nanti) |
| Kapasitas | Dirancang untuk 1 fakultas (2.000–3.000 user). Satu server kecil sudah cukup |

Semua aturan bisnis dari prototype Java v4 dipindah ke class Python (antrean, jadwal tetap, persetujuan korti,
tanggal libur, kode akses konsultasi, CSV massal). Lihat bagian 8.

## 2. Kenapa Django + PWA

- Apapun bentuk aplikasinya (web, Flutter, Android), semua HP tetap harus terhubung ke **satu server + database**
  supaya booking dan antrean sinkron. Django menjadi server itu sekaligus tampilannya, jadi cukup satu proyek.
- PWA bisa di-install di Android dan iPhone, dan juga di laptop (Chrome/Edge → ikon install di address bar).
- Python mudah dibaca teman-teman yang terbiasa Python.
- Kalau nanti ingin aplikasi native (Flutter / Android Studio), aplikasinya tinggal memakai API di `/api/v1/`.
  Aturan bisnis tidak perlu ditulis ulang.

## 3. Struktur folder

```
jadwalin/
├── manage.py                 perintah Django (jalankan server, migrate, test, ...)
├── requirements.txt          daftar library Python
├── .env.example              contoh pengaturan (salin jadi .env)
├── config/                   pengaturan proyek (settings.py, urls.py)
├── apps/
│   ├── akun/                 User + 5 role (Admin, Dosen, Mahasiswa, Korti, Organisasi), login, profil, Jadwal Saya
│   ├── akademik/             Fakultas, Jurusan, Prodi, Kelas, Mata Kuliah, Pengampu, Jam Kuliah, Semester, Libur
│   ├── booking/              Ruangan, Slot Konsultasi, Booking, Jadwal Tetap, BookingService (aturan bisnis), tes
│   ├── master/               Kelola data master: cari, filter, CRUD, aksi massal, impor/ekspor CSV
│   ├── api/                  REST API untuk aplikasi native (termasuk chat AI untuk Flutter)
│   ├── asisten/              Asisten AI: alat untuk AI, alur percakapan, konteks ringkas per user, rencana Setujui, baca file
│   └── core/                 dashboard kalender, komponen grid jam, menu, keamanan, data awal
├── templates/                halaman HTML
├── static/                   CSS, JavaScript, ikon, logo, service worker PWA
└── data/contoh/              paket data dummy FTK (CSV, semua nama/NIM/NIP fiktif)
```

Pola di setiap app: **models.py** (class data) → **services.py** (aturan bisnis) → **views.py** (penghubung ke halaman) → **templates** (tampilan).

## 4. Instalasi di laptop (Windows + Laragon)

### Langkah 1: Install Python
1. Download Python 3.12 atau lebih baru dari python.org.
2. Saat install, **centang "Add python.exe to PATH"**.
3. Cek di Command Prompt: `python --version`.

### Langkah 2: Buat database di Laragon
1. Buka Laragon → **Start All**.
2. Klik **Database** (HeidiSQL) → klik kanan koneksi → **Create new → Database** → nama `jadwalin`, collation `utf8mb4_general_ci`.

### Langkah 3: Siapkan proyek
Ekstrak zip, buka Command Prompt di folder `jadwalin`, lalu:
```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
Buka `.env` dengan Notepad. Untuk belajar di laptop cukup:
```
DEBUG=true
DATABASE_URL=mysql://root:@127.0.0.1:3306/jadwalin
```
(`root:` tanpa password adalah bawaan Laragon. Kalau MySQL-mu pakai password: `mysql://root:PASSWORD@127.0.0.1:3306/jadwalin`.)

### Langkah 4: Buat tabel dan isi data
```bat
python manage.py migrate
python manage.py siapkan_data --demo
```
`migrate` membuat semua tabel dari class model. `siapkan_data` membuat akun admin, semester aktif, dan mengimpor
paket data dummy FTK (30 kelas, 60 MK, 23 ruangan, 330 user, 120 jadwal tetap). Butuh sekitar 30 detik.
Opsi `--demo` menambah contoh booking, antrean, pengajuan korti, dan slot konsultasi, serta mematikan kewajiban
ganti password supaya demo lancar. **Untuk dipakai sungguhan, jalankan tanpa `--demo`.**

### Langkah 5: Jalankan
```bat
python manage.py runserver
```
Buka http://127.0.0.1:8000 di browser.

Setiap kali membuka lagi: buka folder, `venv\Scripts\activate`, lalu `python manage.py runserver`.

## 5. Membuka dari HP di jaringan yang sama

1. Cari IP laptop: `ipconfig` → misalnya `192.168.1.10`.
2. Di `.env` tambahkan IP itu: `ALLOWED_HOSTS=localhost,127.0.0.1,192.168.1.10`
3. Jalankan `python manage.py runserver 0.0.0.0:8000`.
4. Di HP (WiFi yang sama) buka `http://192.168.1.10:8000`.

Catatan: tombol **Install app** PWA hanya muncul kalau aplikasi dibuka lewat **HTTPS** (atau `localhost`).
Di jaringan lokal tampilannya tetap sama, hanya belum bisa di-install. Setelah di-online-kan (bagian 14) PWA bisa di-install.

## 6. Akun demo

Semua password di bawah adalah data dummy.

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin12345` |
| Dosen | `ayu.anggreni` | `197910202007032001` (NIP) |
| Korti (5 PTI - A) | `24511101` | `24511101` |
| Mahasiswa | `24511102` | `24511102` |
| Organisasi | `hmj.ti` | `hmj.ti12345` |

User hasil impor CSV dengan password kosong memakai **nomor induk** sebagai password awal, dan **wajib menggantinya**
saat login pertama (kecuali dibuat dengan `--demo`).

## 7. Fitur per role

| Menu | Admin | Dosen | Korti | Mahasiswa | Organisasi |
|---|:-:|:-:|:-:|:-:|:-:|
| **Asisten AI**: tanya jadwal, cari waktu kosong untuk dosen + mahasiswa, booking/pindah kuliah/slot konsultasi/impor lewat chat | semua + impor data | pindah kuliah + slot konsultasi | booking kelas | tanya + ambil konsultasi | booking |
| **Notifikasi** (lonceng): pemberitahuan saat jadwal kuliah dipindah | ✔ | ✔ | ✔ | ✔ | ✔ |
| **Dashboard** (dulu Jadwal Ruang): kalender ruangan × jam per hari, hari otomatis dari tanggal, filter gedung, ketuk area kosong untuk booking | ✔ | ✔ | ✔ | lihat | ✔ |
| **Cari Ruang**: tanggal + hari, jam, kapasitas, gedung | ✔ | ✔ | ✔ | | ✔ |
| **Booking** sekali (insidental), MK opsional, "Dipakai oleh" (kelas/organisasi/umum), antre kalau penuh | ✔ | ✔ | ✔ | | ✔ |
| **Booking** berulang tiap minggu (N minggu / ikuti semester) | langsung aktif | langsung aktif | perlu persetujuan | | |
| **Jadwal Saya**: kalender 1 minggu hari × jam, minggu lalu/depan | | kelas + MK + ruangan | MK + ruangan | MK + ruangan | booking-nya |
| **Konsultasi**: ambil slot dosen, kode akses untuk kelas lain, antre | | | ✔ | ✔ | |
| **Slot Konsultasi**: buka slot, lihat peserta & urutan antre, batalkan peserta | | ✔ | | | |
| **Jadwal Tetap**: filter jurusan/prodi/angkatan/kelas/hari/gedung/ruangan/dosen/status/semester, tab Pengajuan booking (setujui/tolak), impor/ekspor `jadwal.csv` | ✔ | | | | |
| **Data Master**: 11 jenis data, cari + filter, tambah/ubah/hapus, aksi massal, impor/ekspor CSV, log aktivitas | ✔ | | | | |
| **Riwayat**: periode (akan datang, minggu ini, bulan ini, 30 hari, rentang tanggal, semua), status, jenis, ruangan | semua booking | milik sendiri | milik sendiri | ringkas | milik sendiri |
| **Profil**: kartu identitas, MK terkait, ganti password (dibuka dengan tombol), tentang aplikasi | ✔ | ✔ | ✔ | ✔ | ✔ |

Di HP menu ada di **bawah layar** (4 menu utama + "Lainnya"). Di laptop/tablet lebar menu pindah ke **samping kiri**.

**Warna kalender:** biru = kuliah tetap, oranye = booking insidental, kuning bergaris = menunggu persetujuan,
ungu = konsultasi, abu-abu bergaris = antre, abu-abu = selesai. **Area putih polos = kosong.**
Garis jam tegas, garis setengah jam tipis, dan garis merah = jam sekarang.

## 8. Aturan yang dicek otomatis

Semua aturan ada di `apps/booking/services.py` (class `BookingService`) dan dicek **di server**, jadi tidak bisa diakali dari browser.

**Ruangan**
- Tidak boleh bentrok dengan booking yang AKTIF atau MENUNGGU.
- Kalau bentrok, user boleh **masuk antrean**. Urutan = siapa yang booking duluan. Saat booking di depannya batal,
  ditolak, atau dihapus, antrean paling awal otomatis naik menjadi AKTIF.
- Booking insidental yang bentrok dengan **jadwal tetap yang aktif** ditolak tanpa antrean. Pertemuan jadwal tetap
  tanggal itu harus dibatalkan dulu. (Kalau jadwal tetapnya masih *menunggu persetujuan*, boleh antre.)
- Jam operasional 07.00–23.20 (bisa diubah di `.env`: `JAM_BUKA`, `JAM_TUTUP`). Insidental maksimal 4 jam.
- Jadwal tetap: N minggu atau ikuti semester aktif, tanggal libur dilewati, **semua pertemuan disimpan atau tidak sama sekali**.
- Jadwal tetap korti berstatus MENUNGGU (slot ditahan) sampai admin setujui/tolak. Yang belum diproses sampai **H-1** otomatis ditolak.
- Menambah tanggal libur otomatis membatalkan pertemuan jadwal tetap di tanggal itu.

**Konsultasi**
- Kelas yang diampu dosen (sesuai MK slot) langsung bisa ambil. Kelas lain wajib **kode akses** (huruf besar/kecil bebas).
- Kuota penuh → antre, naik otomatis kalau ada yang batal.

**Umum**
- Waktu yang sudah lewat tidak bisa dibooking. Booking lewat tampil **Selesai** (abu-abu) dan tidak bisa dibatalkan.
- Satu user tidak bisa membooking tempat dan jam yang sama dua kali.
- Pembatalan: pemilik, dosen pemilik slot (untuk pesertanya), atau admin.
- **Dua orang menekan Booking bersamaan → hanya satu yang dapat**, yang lain otomatis antre (baris ruangan dikunci
  `SELECT ... FOR UPDATE`). Sudah diuji dengan 8 permintaan serentak di MySQL: 1 AKTIF, 7 ANTRE.

## 9. Impor/ekspor CSV dan CRUD massal

Menu **Data Master** punya tombol impor (↑), ekspor (↓), dan ikon **?** berisi format tiap file.
Tombol **Impor paket** menerima banyak CSV sekaligus atau satu file `.zip`.

**Cara pencocokan (jawaban soal id otomatis):** baris CSV dicocokkan lewat **kunci alami**, bukan id database.

| File | Kunci | Contoh |
|---|---|---|
| `users.csv` | username | `26511101,,Kadek Ayu,26511101,KORTI,PTI-2026-A,,,,ya` |
| `ruangan.csv` | nama | `A102,Gedung FTK A,45,"Proyektor, AC",ya` |
| `kelas.csv` | prodi + angkatan + label | `SI-2025-IKI,SI,2025,IKI` |
| `mata_kuliah.csv` | kode | `PTI101,Algoritma dan Pemrograman,3,PTI` |
| `pengampu.csv` | dosen + MK + kelas | `ayu.anggreni,PTI101,PTI-2026-A` |
| `fakultas.csv`, `jurusan.csv`, `prodi.csv` | kode / nama / kode | `SI,Sistem Informasi,Teknik Informatika` |
| `jam_kuliah.csv`, `semester.csv`, `tanggal_libur.csv` | kode / nama / tanggal | `A,07:30,08:20` |
| `jadwal.csv` | ruangan + hari + jam (semester aktif) | `SIFS124307,SI-2025-IKI,Selasa,A-C,Lab Komputer SI,` |

- Kunci sudah ada → data **diperbarui** (kalau isinya berbeda; kalau sama dilewati).
- Kunci belum ada → data **baru**.
- Kolom `aksi` diisi `HAPUS` → data **dihapus**. User/ruangan yang punya riwayat **dinonaktifkan**, bukan dihapus.
- Karena memakai kunci alami, file dari laptop/database lain tetap cocok walaupun id otomatisnya berbeda.

**Alur aman:** unggah → **pratinjau** (berapa baru/diubah/dihapus, plus daftar error per baris) → tekan **Simpan**.
Semua file diproses dalam **1 transaksi** dan selalu dengan urutan aman (kelas dulu, baru users, dst.).
Sejak v1.1 (lihat bagian 18): nama file bebas, boleh Excel, baris yang valid bisa disimpan walau ada yang salah,
dan setiap impor bisa dibatalkan.
Pemisah boleh koma atau titik koma (Excel Indonesia). Ekspor diberi perlindungan *CSV injection* untuk Excel.

**Aksi massal di tabel:** centang beberapa baris → pilih aksi → Jalankan. Users: hapus, aktifkan, nonaktifkan,
pindah kelas, reset password ke nomor induk. Ruangan: hapus, aktifkan, nonaktifkan.

**Filter Data Master:** Users (role, jurusan, prodi, angkatan, kelas, status), Ruangan (gedung, status),
Kelas (jurusan, prodi, angkatan), Mata kuliah (jurusan, prodi, SKS), Pengampu (dosen, prodi, angkatan, kelas),
Tanggal libur (tahun, bulan, rentang tanggal), dan lainnya.

**Kelas:** kelas = prodi + angkatan + label. Nama tampil dihitung otomatis: Agustus–Desember semester ganjil,
Januari–Juli genap. Angkatan 2025 di Maret 2026 tampil "2 SI - IKI". Label IKI unik per angkatan per prodi.

## 10. Penjelasan konsep OOP (bahan untuk dosen)

| Konsep | Di mana | Penjelasan singkat |
|---|---|---|
| **Class & object** | semua `models.py` | Setiap tabel adalah class (`Ruangan`, `Booking`, `Kelas`, ...). Setiap baris data adalah object. |
| **Encapsulation** | `Booking.selesai`, `Booking.status_tampil`, `Kelas.nama_tampil`, `Kelas.clean()`, `MataKuliah.clean()` | Data dan aturannya disimpan di dalam class. Contoh: status "Selesai" dihitung sendiri oleh object Booking. |
| **Inheritance** | `apps/akun/models.py`: `Admin`, `Dosen`, `Mahasiswa`, `Organisasi` turunan `User` | Semua role mewarisi field dan method `User`. |
| **Multilevel inheritance** | `Korti(Mahasiswa)` | Korti adalah mahasiswa dengan hak tambahan. |
| **Inheritance (database)** | `apps/booking/models.py`: `Ruangan(Resource)`, `SlotKonsultasi(Resource)` | Pola *multi-table inheritance*: 1 tabel induk + 1 tabel per turunan, sama seperti `Resource` di Java v4. |
| **Polymorphism (override)** | `boleh_buat_jadwal_tetap()`, `butuh_persetujuan_jadwal_tetap()`, `boleh_membatalkan()`, `daftar_menu()`, `info_profil()`, `pemakai_default()`, `label_nomor_induk()` | Method sama, perilaku beda per role. Contoh: `BookingService` cukup memanggil `user.butuh_persetujuan_jadwal_tetap()` tanpa `if role == ...`. |
| **Polymorphism (resource)** | `validasi_waktu()`, `pesan_bentrok()`, `kapasitas_bersamaan()`, `boleh_dibooking_oleh()` di `Ruangan` vs `SlotKonsultasi` | Ruangan: jam operasional + maks 4 jam, kapasitas 1. Slot: harus sesuai jadwal slot, kapasitas = kuota. |
| **`super()`** | `Korti.info_profil()` → `Mahasiswa.info_profil()` → `User.info_profil()`; `Dosen.boleh_membatalkan()`; `Ruangan.validasi_waktu()` | Turunan menambah perilaku induk, bukan menulis ulang. |
| **Abstract class** | `GridKalender(ABC)` di `apps/core/kalender.py`, `FormatCsv(ABC)` di `apps/master/csv_formats.py`, `Entitas(ABC)` di `apps/master/entitas.py` | Induk yang tidak dipakai langsung. Turunan wajib mengisi method abstrak (`kolom()`, `cari()`, `isi()`, `ke_baris()`). |
| **Template Method** | `GridKalender` (`GridRuangan`, `GridMingguan`), `FormatCsv` (12 turunan), `Entitas` (11 turunan) | Alur ditulis sekali di induk, bagian yang beda diisi turunan. |
| **Factory** | `User.kelas_peran(role)` dan `User.sebagai_peran()` | Memilih class turunan yang tepat dari isi kolom role. Dipakai `PeranMiddleware` di setiap request. |
| **Komposisi** | Dashboard dan Jadwal Saya sama-sama memakai `GridKalender` | "Punya" komponen grid, bukan mewarisinya. |
| **Service layer** | `BookingService` | Semua aturan bisnis di satu class, dipakai web dan API. |
| **Parameter object** | `DetailBooking` (dataclass) | Supaya `buat_booking()` tidak punya belasan parameter. |
| **Custom exception** | `BookingError(pesan, bisa_antre)` | Error aturan bisnis, dengan info apakah boleh antre. |
| **Enum** | `Role`, `StatusBooking` (punya method `menempati_slot()`), `JenisBooking`, `PemakaiTipe`, `Menu` | Nilai tetap yang punya nama dan method. |
| **Transaksi** | `@transaction.atomic`, `select_for_update()` | Semua atau tidak sama sekali; kunci baris saat booking bersamaan. |

**Contoh "tanpa if-else role" (tunjukkan ke dosen):**
```python
# apps/booking/services.py
status = StatusBooking.MENUNGGU if user.butuh_persetujuan_jadwal_tetap() else StatusBooking.AKTIF
error = resource.validasi_waktu(tanggal, mulai, selesai, jenis)   # Ruangan vs SlotKonsultasi
if not user.boleh_membatalkan(booking): ...                         # User / Dosen / Admin beda aturan
```
```python
# apps/akun/models.py
class Korti(Mahasiswa):
    def butuh_persetujuan_jadwal_tetap(self):
        return True          # korti hanya mahasiswa, jadwal tetapnya perlu disetujui admin
    def info_profil(self):
        return super().info_profil() + [("Jabatan", "Koordinator tingkat (korti)")]
```

**Perbandingan dengan Java v4:** `User/Admin/Dosen/Mahasiswa/Korti/Organisasi`, `Resource/Ruangan/SlotDosen`,
`BookingService`, `FormatCsv<T>`, `CrudTab` (sekarang `Entitas`), dan `GridJadwal` (sekarang `GridKalender`) tetap ada
dengan peran yang sama. Bedanya: DAO + SQL manual diganti ORM Django, dan GUI Swing diganti halaman web responsif.

## 11. Keamanan (standar industri)

Mengacu ke OWASP Top 10:
- **Password** di-hash dengan **Argon2** (rekomendasi OWASP). Minimal 6 karakter.
- **Password awal** (nomor induk) diminta diganti saat login pertama (boleh dilewati, pengingat tetap tampil).
- **Lupa password:** lewat permintaan ke admin; tidak ada reset otomatis, admin verifikasi identitas dulu. Dibatasi 3 permintaan/jam per IP.
- **Brute force:** login dikunci 15 menit setelah 5× salah untuk username + IP yang sama (django-axes).
- **Hak akses dicek di server** untuk setiap halaman dan aksi, bukan hanya menyembunyikan menu.
- **CSRF, XSS, SQL injection:** proteksi bawaan Django (token CSRF, auto-escape template, ORM dengan parameter).
- **Header keamanan:** Content-Security-Policy, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy.
- **Produksi (`DEBUG=false`):** HTTPS wajib, cookie Secure + HttpOnly, HSTS 1 tahun. `python manage.py check --deploy` bersih.
- **Rahasia** (SECRET_KEY, password database) di file `.env`, tidak masuk kode/GitHub.
- **Log aktivitas** (login, booking, batal, setujui/tolak, impor, hapus) bisa dilihat admin di Data Master.
- **Batas upload** 3–5 MB, hanya `.csv`/`.zip`. Ekspor CSV dilindungi dari *CSV injection*.
- **API** memakai token dan dibatasi 120 request/menit per user.

## 12. API untuk aplikasi native di masa depan

| Method | URL | Fungsi |
|---|---|---|
| POST | `/api/v1/token/` | Login: `username`, `password` → `token` |
| GET | `/api/v1/saya/` | Data user + hak akses |
| GET | `/api/v1/ruangan/` | Daftar ruangan |
| GET | `/api/v1/jadwal-harian/?tanggal=2026-12-11&gedung=` | Jadwal semua ruangan di 1 hari |
| GET | `/api/v1/ruang-kosong/?tanggal=&mulai=08:00&selesai=10:00` | Ruang kosong |
| GET/POST | `/api/v1/booking/` | Booking saya / buat booking (`antre: true` untuk masuk antrean) |
| POST | `/api/v1/booking/<id>/batal/` | Batalkan |
| GET | `/api/v1/konsultasi/` | Slot konsultasi |
| POST | `/api/v1/konsultasi/<id>/ambil/` | Ambil slot (`kode_akses`, `antre`) |
| GET/POST | `/api/v1/asisten/` | Riwayat chat AI / kirim `pesan` (+ file `berkas`, multipart) |
| POST | `/api/v1/asisten/rencana/<id>/setujui/` atau `.../batal/` | Setujui atau batalkan rencana dari AI |
| GET/POST | `/api/v1/notifikasi/` | Daftar notifikasi / tandai semua sudah dibaca |

Kirim header `Authorization: Token <token>`. Error bentrok dibalas 409 dengan `bisa_antre: true`.

## 13. Testing

```bat
python manage.py test apps
```
65 tes otomatis Django (+5 tes tampilan Flutter). `apps/booking/tests.py` (31 tes): polymorphism role, bentrok & antrean, batas 4 jam, jadwal tetap
(libur, all-or-nothing, persetujuan, H-1), libur membatalkan pertemuan, konsultasi (kode akses, kuota),
impor CSV (tambah/ubah/hapus, rollback, pratinjau, password awal), hak akses halaman, wajib ganti password,
header keamanan, form web, API, serta fitur v2 (lupa password, lewati ganti password, minimal 6 karakter, mode profesional khusus admin).
`apps/asisten/tests.py` (28 tes): mesin penjadwal (jadwal dosen, kelas, dan pribadi mahasiswa ikut dicek, hari dilarang,
peringatan kapasitas, susun slot konsultasi), pindah satu pertemuan / permanen / kuliah gabungan, notifikasi, hak akses
pindah jadwal, alur AI memakai **KlienPalsu** (tanpa internet): tanya jadwal, rencana baru jalan setelah disetujui,
mode langsung, rencana bentrok ditolak, AI tidak bisa melebihi hak user, kuota harian, impor data oleh admin,
API asisten & notifikasi, membaca file Excel, dan format permintaan ke Gemini (key `AQ.`, thought signature), proses di latar (gagal tidak memotong kuota, satu pesan satu waktu, pesan macet), token formulir kedaluwarsa, konteks ringkas di instruksi AI, serta pencatatan token.

## 14. Online-kan (deploy)

Pengaturan produksi di `.env`:
```
DEBUG=false
SECRET_KEY=<hasil: python -c "from django.core.management.utils import get_random_secret_key as k; print(k())">
ALLOWED_HOSTS=jadwalin.domainmu.id
CSRF_TRUSTED_ORIGINS=https://jadwalin.domainmu.id
DATABASE_URL=mysql://user:password@host:3306/jadwalin
```
Lalu: `pip install -r requirements.txt`, `python manage.py migrate`, `python manage.py collectstatic --noinput`,
dan jalankan `gunicorn config.wsgi --bind 0.0.0.0:8000` di belakang Nginx/HTTPS.

**Pilihan tempat (dicek Desember 2026):**
| Pilihan | Cocok untuk | Catatan |
|---|---|---|
| **Server kampus / VPS** | Dipakai prodi sungguhan | Paling stabil. Minta unit TIK kampus menyediakan VM Linux kecil + domain HTTPS. |
| **Render (gratis)** | Demo ke dosen/teman | Tidur setelah 15 menit sepi (bangun ±1 menit). PostgreSQL gratisnya hangus setelah 30 hari. |
| **PythonAnywhere (gratis)** | Demo | 1 web app, harus diperpanjang tiap bulan. Akun baru tidak dapat MySQL, pakai SQLite. |

Untuk demo dengan SQLite: `DATABASE_URL=sqlite:///db.sqlite3`.

## 15. Pertanyaan yang mungkin ditanyakan dosen

**Kenapa tidak Java lagi?** Dosen mengizinkan bahasa lain asal konsep OOP jelas. Python + Django memungkinkan satu
aplikasi berjalan di HP, tablet, dan laptop, dan konsep OOP-nya tetap sama (lihat tabel bagian 10).

**Apakah ini aplikasi mobile?** Ya, dalam bentuk PWA: bisa di-install di layar utama, buka layar penuh, punya ikon
sendiri. Untuk versi Play Store, PWA bisa dibungkus (TWA) atau dibuat app Flutter yang memakai API yang sama.

**Kalau dua orang booking bersamaan?** Baris ruangan dikunci dalam transaksi, jadi hanya satu yang dapat. Yang lain antre otomatis.

**Bagaimana kalau ada data salah saat impor?** Ada pratinjau dulu. Satu baris salah, seluruh impor dibatalkan dan
error ditampilkan per file + nomor baris.

**Bagaimana menambah role baru?** Buat class turunan `User` (proxy model), override method yang berbeda, daftarkan di
`User.kelas_peran()`. Kode lain tidak perlu diubah (prinsip open/closed).


## 16. Asisten AI (v3): cara mengaktifkan dan cara kerjanya

### 16.1 Mengaktifkan (Gemini gratis)
1. Buka **https://aistudio.google.com/apikey**, login dengan akun Google, klik **Create API key**, lalu salin key-nya
   (key baru Google berawalan `AQ.`, ini normal). **Jangan bagikan key ke siapa pun.** Kalau terlanjur terlihat orang lain,
   hapus (Delete key) lalu buat yang baru.
2. Buka file `.env`, isi (tanpa spasi dan tanpa tanda kutip):
   ```
   AI_PENYEDIA=gemini
   AI_MODEL=gemini-3.5-flash-lite
   AI_MODEL_CADANGAN=gemini-3.5-flash,gemini-3.6-flash
   AI_API_KEY=isi-key-dari-ai-studio
   AI_KUOTA_HARIAN=30
   ```
3. Install library baru lalu jalankan migrasi (sekali saja):
   ```bat
   pip install -r requirements.txt
   python manage.py migrate
   ```
4. Jalankan ulang server. Menu **Asisten AI** sekarang bisa dipakai.

Catatan:
- Nama model bisa berubah. Kalau muncul error model tidak ditemukan, lihat nama model Flash yang tersedia di AI Studio.
- Model gratis kadang **"high demand"** (error 503). Aplikasi otomatis mencoba ulang 2 kali, lalu pindah ke model di
  `AI_MODEL_CADANGAN`. Kalau semuanya sibuk, muncul pesan "Server AI sedang sibuk", tunggu sebentar lalu kirim ulang.
  Pesan yang gagal tidak disimpan dan tidak memotong kuota.
- Model **Flash-Lite** dipilih sebagai utama karena paling cepat (uji coba: 2–3 detik, sedangkan Flash biasa bisa lebih dari 1 menit saat ramai).
  Kuota gratis dihitung per model, jadi kalau kuota satu model habis (error 429), aplikasi juga pindah ke model cadangan.
- Batas gratis Gemini dihitung **per project** dan bisa dilihat di AI Studio. Cukup untuk demo dan uji coba, belum tentu
  cukup untuk ribuan user.
- Data yang dikirim lewat versi gratis boleh dipakai Google untuk meningkatkan produknya. Untuk data dummy, ini aman.
- Ganti penyedia cukup ubah `.env`, tanpa ubah kode. Contoh DeepSeek: `AI_PENYEDIA=openai`, `AI_BASE_URL=https://api.deepseek.com`,
  `AI_MODEL=deepseek-flash`. Qwen: `AI_PENYEDIA=openai`, `AI_BASE_URL=https://dashscope-intl.aliyuncs.com/compatible-mode/v1`, `AI_MODEL=qwen-plus`.
- `AI_PENYEDIA=gemini` memakai jalur resmi Gemini (`KlienGemini` di `apps/asisten/llm.py`), yang menerima key `AQ.`.
  Jalur "kompatibel OpenAI" milik Gemini sering menolak key `AQ.`, jadi tidak dipakai.
- `AI_API_KEY` kosong = fitur AI mati, fitur lain tetap jalan normal.

### 16.2 Prinsip desain: AI = penerjemah, kode = pengambil keputusan
AI **tidak pernah** menulis ke database. Pembagian tugasnya:

| Tugas | Dikerjakan oleh | File |
|---|---|---|
| Memahami kalimat user ("jangan lewat jam 6", "minggu depan") dan mengubahnya ke parameter | AI | (penyedia AI) |
| Mencari waktu kosong untuk dosen + semua mahasiswa + ruangan + libur | **Kode Python** | `apps/booking/penjadwal.py` |
| Mengecek aturan (bentrok, batas jam, hak akses, kuota konsultasi) | **Kode Python** | `apps/booking/services.py` |
| Menjelaskan hasil ke user dengan bahasa biasa | AI | (penyedia AI) |

Alasannya: AI bisa salah hitung atau "mengarang". Pencarian jadwal yang ditulis sebagai kode biasa **pasti benar**,
**bisa dites otomatis**, dan **bisa dijelaskan baris per baris**.

### 16.3a Proses di latar (supaya boleh pindah menu)
Saat user menekan kirim, `AsistenService.kirim_latar()` menyimpan pesan dengan status **PROSES**, menjalankan AI di
**thread terpisah**, lalu halaman langsung kembali. Halaman menampilkan "Asisten sedang bekerja... N detik" dan setiap
2 detik bertanya ke `/asisten/status/`. Begitu selesai, halaman memuat ulang dan jawabannya tampil. User boleh pindah
menu atau menutup HP; jawabannya tetap tersimpan. Pesan yang gagal ditandai **GAGAL** (ada tombol *Kirim ulang*) dan
tidak memotong kuota. Pesan yang macet lebih dari 5 menit (misalnya server dimatikan) otomatis ditandai gagal.
Lingkaran di kanan atas menunjukkan sisa kuota; klik untuk detail.

### 16.3b Konteks ringkas dan index B-tree (hemat token)
Setiap kali AI memanggil alat, seluruh percakapan dikirim ulang ke server AI. Jadi yang mahal bukan "mencari data"
(database sudah cepat), tapi **jumlah bolak-balik**. Karena itu `konteks.ringkas(user)` menempelkan data yang paling sering
ditanya langsung ke instruksi, satu baris per data:
```
Mata kuliah yang diampu:
Algoritma dan Pemrograman (mk=1, 3 sks) | 1 PTI - A (kelas=PTI-2026-A, 10 mhs)
Jadwal Ayu Anggreni 11/12-20/12:
Sen 14/12 07:30-10:20 Algoritma dan Pemrograman | 1 PTI - A | A201 | id=1077 jt=e224...
Libur 30 hari ke depan: 25/12 Hari Raya Natal; 01/01 Tahun Baru 2027
Ruangan aktif (nama[id] kapasitas): A101[1] 35, A102[2] 45, ...
```
AI langsung tahu id pertemuan (`id=`) dan id jadwal tetap (`jt=`) tanpa memanggil `jadwal_saya`. Hasil alat juga dipadatkan
(`_padat()` membuang kolom kosong, JSON tanpa spasi).

Data itu diambil dengan query yang memakai **index** database. Index adalah struktur **B-tree**: data disimpan terurut
seperti daftar isi buku, jadi query "booking tanggal 14/12" atau "booking kelas PTI-2026-A" langsung melompat ke barisnya
tanpa membaca seluruh tabel. Index ada di `Booking.Meta.indexes` (`idx_cek_bentrok`, `idx_booking_tanggal`,
`idx_booking_pemakai`, `idx_booking_mk`).

Hasil pengukuran dengan Gemini 3.5 Flash-Lite (sebelum → sesudah):

| Pertanyaan | Panggilan AI | Token |
|---|---|---|
| Dosen: "jadwalku minggu depan" | 2 → 1 | 5.164 → 3.164 (−39%) |
| Dosen: cari pengganti kuliah, jangan lewat jam 6 sore | 3 → 2 | 8.549 → 7.764 (−9%) |
| Mahasiswa: "libur bulan ini dan jadwal kelasku lusa" | 2 → 1 | 3.562 → 2.718 (−24%) |

Token setiap jawaban disimpan di `PesanAI.token`, totalnya tampil di detail kuota.

### 16.3 Alur satu pesan
```
User menulis pesan
  └─ AsistenService.kirim()                     apps/asisten/layanan.py
       ├─ cek kuota harian
       ├─ kirim ke AI: instruksi + riwayat + daftar ALAT sesuai role
       └─ ulangi (maks 8x):
            AI memanggil alat?
              ├─ alat baca  (jadwal_saya, cari_waktu_kosong, ...) → jalankan, hasil dikirim balik ke AI
              └─ alat ubah  (ajukan_booking, ajukan_pindah_pertemuan, ...)
                   ├─ siapkan()   → cek argumen, buat ringkasan rencana
                   ├─ uji coba    → eksekusi lalu ROLLBACK (seperti pratinjau impor CSV)
                   ├─ simpan RencanaAI (status Menunggu)
                   └─ mode Langsung? → jalankan sekarang
            AI menjawab teks → simpan, tampilkan + kartu rencana [Setujui] [Batal]
```

### 16.4 Daftar alat (`apps/asisten/alat.py`)

| Alat | Jenis | Siapa |
|---|---|---|
| `jadwal_saya`, `hari_libur`, `daftar_ruangan`, `jadwal_ruangan`, `ruang_kosong`, `daftar_kelas` | baca | semua |
| `cari_waktu_kosong` (mesin penjadwal) | baca | yang boleh booking ruangan |
| `daftar_slot_konsultasi` | baca | mahasiswa, korti |
| `format_csv` | baca | admin |
| `ajukan_booking`, `ajukan_batal_booking` | ubah | yang boleh booking ruangan / pemilik booking |
| `ajukan_jadwal_tetap` (booking kelas tetap/mingguan baru) | ubah | admin, dosen, korti (untuk kelasnya, lalu disetujui admin) |
| `ajukan_pindah_pertemuan`, `ajukan_pindah_jadwal_tetap` | ubah | dosen pengampu, admin |
| `susun_slot_konsultasi` | ubah | dosen |
| `ajukan_ambil_konsultasi` | ubah | mahasiswa, korti |
| `ajukan_impor` | ubah | admin |

Hak akses memakai method role yang sudah ada (`boleh_booking_ruangan()`, `adalah_admin()`, ...). Mahasiswa yang
menyuruh AI membooking ruangan akan ditolak, karena alat itu memang tidak diberikan ke akunnya.

### 16.5 Konsep OOP di fitur AI
- **Abstract class:** `Alat` (dan turunannya `AlatBaca`, `AlatUbah`), `KlienAI` di `llm.py`.
- **Polymorphism:** setiap alat meng-override `boleh()`, `jalankan()` / `siapkan()` / `eksekusi()`. `AsistenService`
  memanggilnya tanpa tahu alat apa itu.
- **Inheritance:** `KlienGemini`, `KlienOpenAI` (internet) dan `KlienPalsu` (untuk tes) sama-sama turunan `KlienAI`.
  `KlienGemini` menerjemahkan percakapan format OpenAI ke format Gemini dan sebaliknya (pola *adapter*).
- **Dataclass / parameter object:** `Batasan` dan `Kandidat` di `penjadwal.py`.
- **Encapsulation:** `MesinPenjadwal` menyembunyikan cara menghitung jadwal sibuk; pemanggil cukup `cari(batasan)`.

### 16.6 Mesin penjadwal (`apps/booking/penjadwal.py`)
Untuk setiap tanggal dalam rentang (kecuali libur, hari/tanggal yang dilarang) dan setiap jam mulai sesi kuliah:
1. Lewati kalau waktunya sudah lewat atau bertabrakan dengan jadwal **dosen** (booking, slot konsultasi, kuliah yang
   diampu) atau **kelas** (jadwal tetap, booking kelas, kuliah gabungan, booking pribadi mahasiswa di kelas itu).
2. Untuk pindah permanen (`mingguan`), cek hal yang sama untuk **setiap minggu** sampai akhir semester.
3. Pilih **ruangan terkecil yang muat**. Kalau tidak ada yang muat, pilih yang terbesar dan beri **peringatan**.
4. Maksimal 2 pilihan per hari supaya pilihannya bervariasi.

### 16.7 Keamanan fitur AI
- AI hanya bisa memanggil alat sesuai role, dan setiap alat mengecek ulang semua argumen.
- Setiap aksi tetap lewat `BookingService` (aturan sama persis dengan tombol biasa) dan tercatat di **Log aktivitas**
  dengan aksi `ai_rencana`.
- Mode bawaan **Tanya dulu**: tidak ada data yang berubah tanpa user menekan Setujui.
- Isi file unggahan diperlakukan sebagai **data**, bukan perintah (instruksi ke AI menyebut ini).
- Kuota pesan per user per hari (`AI_KUOTA_HARIAN`) mencegah biaya membengkak.
- File dibatasi 5 MB, jenis `.txt .csv .xlsx .pdf .docx`. PDF hasil scan (gambar) belum didukung.

## 17. Online + aplikasi Android (v3.2)

Tujuan: siapa saja bisa membuka web atau mengunduh APK lalu langsung login, **tanpa Tailscale** dan tanpa laptop menyala.

```
HP (APK Flutter) ──HTTPS──┐
Browser (web/PWA) ─HTTPS──┼──> Render (Django, gratis) ──> Neon (PostgreSQL, gratis)
                          │                         └──> Gemini (AI), Firebase (push)
GitHub Actions ──membuat APK──> GitHub Releases (link unduh tetap)
```

### 17.1 Akun yang dibutuhkan (semua gratis, tanpa kartu kredit)
GitHub, Render atau Railway (login pakai GitHub), Neon (database), Firebase (push notification), UptimeRobot (ping supaya server tidak tidur).

### 17.2 Database Neon
1. neon.com → New project → nama `jadwalin`, region **Singapore**.
2. Salin *connection string* (`postgresql://...?sslmode=require`). Ini nilai `DATABASE_URL`.

### 17.3 Server di Render
1. Push folder proyek ke GitHub (repository ini).
2. Render → **New → Blueprint** → pilih repository → Render membaca `render.yaml`.
3. Isi nilai rahasia yang diminta: `DATABASE_URL` (Neon), `ADMIN_PASSWORD`, `AI_API_KEY` (Gemini),
   `APK_REPO` (`namakamu/jadwalin`), `FCM_KREDENSIAL` (lihat 17.5, boleh dikosongkan dulu).
4. Deploy. `build.sh` otomatis: install library → collectstatic → migrate → isi data awal (hanya saat database kosong).
5. Alamat jadi: `https://jadwalin.onrender.com` (atau nama lain yang diberikan Render).
6. UptimeRobot → New monitor HTTP(s) → `https://<alamat>/sehat/` setiap 10 menit. Server gratis Render tidur
   setelah 15 menit tanpa pengunjung; ping ini menjaganya tetap bangun. `/sehat/` tidak menyentuh database,
   jadi kuota Neon tetap hemat.

### 17.3b Alternatif: server di Railway (kalau Render minta kartu kredit)
Render kadang meminta kartu kredit untuk verifikasi. Railway paket Free tidak meminta kartu
(kredit $5 per bulan, RAM 0,5 GB, cukup untuk Jadwalin).
1. railway.com → login pakai GitHub → **New Project → Deploy from GitHub repo** → pilih repository.
2. Railway membaca `railway.json`: build = collectstatic, start = gunicorn. File `gunicorn.conf.py` dibaca
   otomatis oleh gunicorn: sebelum menerima pengunjung ia menjalankan migrate, lalu mengisi data awal di latar
   belakang kalau database kosong. Jadi tetap jalan walau perintah start di dashboard hosting berbeda, cek kesehatan = `/sehat/`. Versi Python dari `.python-version`.
   Pilih region **Southeast Asia** (Settings → Deploy → Regions) supaya dekat dengan Neon di Singapura;
   dari US, setiap query bolak-balik ±200 ms dan isi data awal (±9.000 query) bisa makan puluhan menit.
3. Tab **Variables** → isi variabel yang sama seperti `render.yaml` (SECRET_KEY, DATABASE_URL, ADMIN_PASSWORD,
   AI_API_KEY, AI_PENYEDIA, AI_MODEL, AI_MODEL_CADANGAN, AI_KUOTA_HARIAN, TIME_ZONE, DEBUG=false, APK_REPO).
4. Tab **Settings → Networking → Generate Domain** → alamat jadi `https://<nama>.up.railway.app`.
   `settings.py` otomatis mengizinkan alamat ini (variabel `RAILWAY_PUBLIC_DOMAIN`).
5. Server tidur kalau lama tidak dipakai dan bangun lagi saat ada pengunjung (beberapa detik).

### 17.4 APK otomatis (GitHub Actions)
File `.github/workflows/apk.yml`. Setiap ada tag versi, GitHub membuat APK dan menaruhnya di **Releases**:
```
git tag v1.0.0
git push origin v1.0.0
```
Secrets yang perlu diisi di GitHub (Settings → Secrets and variables → Actions):
`KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD` (kunci tanda tangan APK, wajib sama setiap rilis
supaya HP bisa update), `GOOGLE_SERVICES_JSON` (push). Variable: `SERVER_URL` = alamat Render.
Link unduh tetap: `https://github.com/<akun>/<repo>/releases/latest/download/jadwalin.apk`.
Halaman `/unduh/` di web dan dialog "Versi baru tersedia" di aplikasi membaca rilis terbaru otomatis (`apps/core/rilis.py`).
Repository harus **public** supaya file APK di Releases bisa diunduh orang lain (`.env` dan kunci tidak ikut ter-upload).

### 17.5 Push notification (Firebase)
1. console.firebase.google.com → project `jadwalin` → tambah aplikasi **Android**, package `id.jadwalin.jadwalin`.
2. Unduh `google-services.json` → isi seluruh teksnya ke secret GitHub `GOOGLE_SERVICES_JSON`.
3. Project settings → Service accounts → **Generate new private key** → isi seluruh teks JSON-nya ke `FCM_KREDENSIAL` di Render.
4. Alur: HP mengirim token ke `POST /api/v1/perangkat/`. Setiap `Notifikasi.kirim()` (jadwal dipindah, pengajuan
   disetujui/ditolak, antrean naik, booking dibatalkan orang lain) juga mengirim push lewat `apps/akun/push.py`.
   Push dikirim setelah transaksi tersimpan (`transaction.on_commit`), jadi uji coba rencana AI tidak memicu push.

### 17.6 Struktur aplikasi Flutter (`mobile/`)
| Folder | Isi |
|---|---|
| `lib/models/` | class data: `Pengguna`, `Booking`, `Ruangan`, `PesanAI`, `RencanaAI`, `KuotaAI`, `Pengajuan`, ... (masing-masing `fromJson`) |
| `lib/models/peran.dart` | **polymorphism**: `Peran` abstrak, turunan `PeranAdmin`, `PeranDosen`, `PeranMahasiswa`, `PeranKorti extends PeranMahasiswa`, `PeranOrganisasi` menentukan menu bawah |
| `lib/services/api_client.dart` | **encapsulation**: satu-satunya class yang memanggil server; error diubah jadi `ApiException` |
| `lib/services/sesi.dart` | status login (token tersimpan di HP), `ChangeNotifier` + Provider |
| `lib/services/push.dart` | Firebase Messaging + notifikasi lokal |
| `lib/screens/` | satu file per layar: login, jadwal, cari ruang + form booking, asisten AI, konsultasi, riwayat, notifikasi, profil, admin |
| `lib/widgets/` | komponen yang dipakai ulang: kartu booking, cincin kuota, teks AI, keadaan kosong |
| `test/tampilan_test.dart` | tes tampilan dengan data asli dari API, hasil screenshot di `test/screenshot/` |

Menu per role: Admin (Ringkasan, Pengajuan, Asisten, Cari Ruang, Profil), Dosen (Jadwal, Cari Ruang, Asisten, Riwayat, Profil),
Korti (Jadwal, Cari Ruang, Asisten, Konsultasi, Profil), Mahasiswa (Jadwal, Konsultasi, Asisten, Riwayat, Profil),
Organisasi (Jadwal, Cari Ruang, Asisten, Riwayat, Profil).

Uji coba aplikasi dengan server lokal (Laragon/Tailscale): di layar login **ketuk logo 5 kali**, isi alamat server, simpan.

### 17.7 API baru untuk mobile
`GET versi/` (tanpa login), `POST keluar/`, `POST password/`, `POST|DELETE perangkat/`, `GET jadwal/?dari=&sampai=`,
`GET riwayat/?halaman=`, `POST jadwal-tetap/`, `POST asisten/kirim/` (AI di latar), `GET asisten/status/`,
`POST asisten/mode/`, `POST asisten/hapus/`, admin: `GET admin/ringkasan/`, `GET admin/pengajuan/`,
`POST admin/pengajuan/<id>/setujui|tolak/`. Semua di `apps/api/views.py`, dites di `apps/api/tests.py`.

## 18. Versi 1.1 (impor lebih mudah, Cari Ruang dua tab, kalender HP)

### 18.1 Impor data
- **Nama file bebas.** Jenis data ditebak dari judul kolom (`apps/master/importer.py`, fungsi `kenali_format`):
  nama persis (`users.csv`) → judul kolom (minimal 2 kolom cocok, `nim`/`nip` dikenal sebagai nomor induk) → potongan nama file.
- **Excel (.xlsx)**: setiap sheet dibaca sebagai satu tabel. Boleh pilih banyak file sekaligus atau satu `.zip`.
- **Urutan otomatis**: file diproses mengikuti `SEMUA_FORMAT` (fakultas → prodi → kelas → users → ...), jadi
  `users.csv` yang memakai kelas baru boleh diunggah bersama `kelas.csv` dalam urutan apa pun.
- **Kolom wajib users minimal**: `nama` + `nomor_induk` (atau `nim`/`nip`) + `role`. Username kosong = nomor induk;
  role kosong tetapi kelas terisi = MAHASISWA.
- **Impor longgar**: pratinjau menampilkan baris valid dan baris error, masing-masing dengan **alasan + saran**
  (`saran_perbaikan` di `csv_formats.py`). Tombol **"Simpan N perubahan yang valid saja"** menyimpan yang benar;
  `baris_gagal.csv` bisa diunduh, diperbaiki di Excel, lalu diunggah lagi.
- **Contoh file** per jenis data: tombol "Contoh file" di halaman impor (`/master/template/<nama>.csv`).
- **Riwayat impor + batalkan** (`RiwayatImpor` di `apps/master/models.py`): setiap impor mencatat data yang
  ditambah/diubah. "Batalkan impor" menghapus data baru (atau menonaktifkan kalau sudah dipakai) dan
  mengembalikan nilai lama. Data yang dihapus lewat `aksi=HAPUS` tidak bisa dikembalikan.
- **Data mentah** (PDF, foto, teks bebas) → Asisten AI. AI merapikan jadi CSV, sistem membuat pratinjau, admin menyetujui.

### 18.2 Asisten AI
- Boleh **beberapa file sekaligus** (maks 5, masing-masing 5 MB): Excel, CSV, PDF, Word, teks.
- **Foto/screenshot** (.jpg/.png/.webp) dan **PDF hasil scan** khusus admin: disalin jadi teks oleh Gemini
  (`llm.transkripsi_file`), lalu diproses seperti file biasa. Ini satu panggilan AI tambahan per foto.
- `ajukan_impor` menerima beberapa file dalam satu rencana; kalau ada baris error, AI menjelaskan dan bertanya
  "perbaiki dulu atau simpan yang valid saja?".
- **Tanya balik**: kalau ruangan/tanggal/kelas kurang jelas ("aula" padahal ada 3 aula), AI bertanya dan memberi pilihan bernomor.

### 18.3 Login
Kolom login menerima **username atau NIM/NIP** (`apps/akun/backends.py`). Username tetap unik dan diatur admin
(mahasiswa = NIM, dosen = alias pendek). NIM/NIP hanya dipakai kalau tepat satu akun yang memilikinya.
User tidak bisa mengganti username sendiri.

### 18.4 Cari Ruang (web + Android)
- **Pilih Waktu**: sudah tahu jamnya → daftar ruangan kosong (seperti sebelumnya).
- **Pilih Ruangan**: sudah tahu ruangan/gedungnya → daftar **kapan kosong** dalam rentang tanggal (maks 31 hari),
  minimal durasi tertentu, bisa diurutkan: paling cepat, kosong paling lama, per ruangan.
  Logikanya di `BookingService.waktu_kosong_ruangan` (celah di antara booking, dalam jam operasional, melewati hari libur).
  API: `GET /api/v1/waktu-kosong/?ruangan=|gedung=&dari=&sampai=&durasi=&urut=`.

### 18.5 Booking untuk kelas
Pilihan kelas bertingkat: **Kelasku** (kelas sendiri / kelas yang diampu) → **Kelas gabungan** (kelas utama +
centang kelas lain yang ikut) → **Kelas lain...** (daftar semua kelas baru muncul setelah opsi ini dipilih).
Hak booking tidak berubah. Kelas gabungan juga berlaku untuk jadwal tetap mingguan. API: `GET /api/v1/kelas/`,
field `kelas_tambahan` di `POST booking/` dan `POST jadwal-tetap/`.

### 18.6 Aplikasi Android
- **Jadwal**: ikon 📅 membuka kalender satu bulan; tanggal yang ada jadwalnya diberi titik berwarna,
  ketuk tanggal untuk melihat jadwalnya, "Buka minggu ini" memindahkan daftar mingguan.
- **Admin → Data master**: ringkasan jumlah per jenis data → lihat detail (cari, gulir), tambah, ubah, hapus.
  Form-nya dikirim server dari form Django yang sama dengan web (`apps/api/master.py`), jadi tidak ada field yang
  hilang. Impor dari HP lewat Asisten AI (kirim Excel/PDF/foto). API: `GET admin/master/`, `GET admin/master/<jenis>/?q=&halaman=`,
  `GET|POST admin/master/<jenis>/baru/`, `GET|POST|DELETE admin/master/<jenis>/<id>/`.
- Asisten di HP bisa melampirkan beberapa file (admin juga foto).

### 18.7 Tes
`apps/master/tests.py` menguji: pengenalan jenis file, urutan otomatis, simpan yang valid + batalkan impor,
halaman impor + unduh baris gagal, Excel, alat AI banyak file, login NIM/NIP, Cari Ruang tab Pilih Ruangan,
booking kelas gabungan/kelas lain, dan API data master.


## 19. Versi 1.2

- **Cari Ruang satu form** (web `booking/cari.html`, HP `cari_ruang.dart`): tanggal, jam mulai (opsional), durasi,
  lalu "Filter lainnya" (sampai tanggal, gedung, ruangan, kapasitas, urutan). Jam mulai diisi = ruangan yang kosong
  mulai jam itu selama durasi; kosong = semua waktu kosong. Satu mesin: `BookingService.waktu_kosong_ruangan(..., jam_mulai=)`.
  Setiap hasil punya ikon kalender: di HP membuka kalender bulanan ruangan itu (`GET /api/v1/ruangan/<id>/jadwal/`),
  di web membuka kalender beranda untuk gedung dan tanggal itu.
- **Asisten (HP)**: menu titik tiga dirapikan (ikon, teks, centang sejajar).
- **Data master**: daftar bisa difilter (role, kelas, angkatan, prodi, gedung, ...) dan diurutkan
  (`Entitas.pilihan_urut`). Web: dropdown "Urut" di bagian Cari & filter. HP: ikon filter di daftar.
- **Konsultasi dosen di HP**: menu Riwayat dosen diganti Konsultasi (Riwayat tetap ada di Profil). Dosen bisa membuka
  slot, melihat peserta, dan menghapus slot. API: `GET|POST konsultasi/saya/`, `GET|DELETE konsultasi/<id>/`.
- **Booking oleh dosen**: pilihan mata kuliah hanya yang diampu. "Kelasku" berisi kelas yang diampu dan ikut tersaring
  sesuai mata kuliah. Kalau mata kuliah itu hanya diampu di satu kelas, kelas langsung terisi otomatis.
- **Profil**: mata kuliah ditampilkan satu baris per mata kuliah, kelas (atau dosen) ditampilkan di bawahnya.

## 20. AI membaca data publik (v1.2.2)

- Alat baca baru di `apps/asisten/alat.py`: `jadwal_dosen`, `jadwal_kelas`, `info_mata_kuliah` (bisa singkatan, mis. "PBO"),
  `cari_orang` (bisa nama panggilan, mis. "Trian"), `waktu_kosong_ruangan`, dan `jadwal_ruangan` dengan rentang tanggal.
  Semua user boleh memakainya, karena jadwal, ruangan, kelas, dosen pengampu, dan pemesan adalah data publik.
- Data pribadi (NIM/NIP, email, no HP) hanya ikut di hasil `cari_orang` kalau user-nya admin. Alat ubah (`ajukan_*`)
  tetap mengikuti hak role, jadi AI tidak bisa melebihi hak user.
- Instruksi sistem (`layanan.py`) mewajibkan AI memanggil alat untuk setiap pertanyaan jadwal, menolak permintaan data
  pribadi dari non-admin, dan tidak pernah mengaku sudah mengubah data tanpa hasil sukses dari alat.
- Durasi Cari Ruang mengikuti blok jam kuliah: 1 sesi = 50 menit + jeda 10 menit, 2 sesi = 110 menit (07.30-09.20),
  3 sesi = 170 menit (07.30-10.20). AI memakai rumus yang sama untuk durasi dari SKS.

## 21. Ringkasan admin bisa diklik, web di Profil, sesi di Cari Ruang (v1.2.4)

- Setiap kartu Ringkasan admin di HP bisa diketuk. Pengajuan membuka layar Pengajuan, kartu lain membuka
  `DetailRingkasanScreen` dari API `GET admin/ringkasan/<jenis>/` (booking, ruangan, antrean, reset, pengguna).
  Batang grafik 7 hari membuka booking di tanggal itu (`?tanggal=`).
- "Buka versi web" pindah dari Ringkasan admin ke Profil, untuk semua role.
- Cari Ruang: pilihan durasi hanya jam (30 menit sampai 4 jam). Di bawahnya ada Sesi mulai dan Sesi selesai yang
  opsional: sesi mulai mengisi jam mulai, sesi selesai menentukan durasi (A-C = 170 menit). Di web diatur
  `CariRuangForm.clean()` + `app.js`, di HP memakai API `GET jam-kuliah/`.
