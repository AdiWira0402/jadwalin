/* Jadwalin - interaksi kecil di sisi browser. Semua aturan penting tetap dicek di server. */
(function () {
  "use strict";
  var HARI = ["Minggu", "Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu"];

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function pad(n) { return (n < 10 ? "0" : "") + n; }

  // 1. Hari otomatis mengikuti tanggal
  function hariDari(nilai) {
    if (!nilai) return "";
    var p = nilai.split("-");
    var d = new Date(+p[0], +p[1] - 1, +p[2]);
    return isNaN(d) ? "" : HARI[d.getDay()];
  }
  $$("input[type=date][data-hari]").forEach(function (inp) {
    var target = document.getElementById(inp.id + "-hari");
    if (!target) return;
    var isi = function () { target.textContent = hariDari(inp.value) || "-"; };
    inp.addEventListener("input", isi); inp.addEventListener("change", isi); isi();
  });

  // 2. Pilih sesi kuliah -> jam mulai & selesai terisi
  var dataSesi = $("#data-sesi");
  if (dataSesi) {
    var sesi = JSON.parse(dataSesi.textContent);
    var pilih = $("#id_sesi"), pilihAkhir = $("#id_sesi_selesai"), mulai = $("#id_jam_mulai"), selesai = $("#id_jam_selesai");
    if (pilih && mulai && selesai) {
      pilih.addEventListener("change", function () {
        var s = sesi[pilih.value];
        if (!s) return;
        mulai.value = s[0];
        var akhir = pilihAkhir && sesi[pilihAkhir.value];
        if (!akhir || akhir[1] <= s[0]) { selesai.value = s[1]; if (pilihAkhir) pilihAkhir.value = pilih.value; }
      });
    }
    if (pilihAkhir && selesai) {
      pilihAkhir.addEventListener("change", function () {
        var s = sesi[pilihAkhir.value];
        if (s) selesai.value = s[1];
      });
    }
  }

  // 2b. Cari Ruang: sesi (opsional) -> jam mulai & durasi ikut menyesuaikan
  var durasi = $("#id_durasi");
  if (dataSesi && durasi && !$("#id_jam_selesai")) {
    var sesiC = JSON.parse(dataSesi.textContent);
    var sMulai = $("#id_sesi"), sAkhir = $("#id_sesi_selesai"), jMulai = $("#id_jam_mulai");
    var menit = function (j) { var p = j.split(":"); return parseInt(p[0], 10) * 60 + parseInt(p[1], 10); };
    var aturDurasi = function () {
      var a = sesiC[sMulai.value];
      if (!a) return;
      jMulai.value = a[0];
      var b = sesiC[sAkhir.value] || a;
      if (menit(b[1]) <= menit(a[0])) { b = a; sAkhir.value = ""; }
      var m = menit(b[1]) - menit(a[0]);
      var opsi = durasi.querySelector('option[value="' + m + '"]');
      if (!opsi) {
        opsi = document.createElement("option");
        opsi.value = m;
        durasi.appendChild(opsi);
      }
      opsi.textContent = "Sesi " + sMulai.value + (sAkhir.value && sAkhir.value !== sMulai.value ? "-" + sAkhir.value : "") +
        " (" + (m >= 60 ? Math.floor(m / 60) + " jam " : "") + (m % 60 ? (m % 60) + " menit" : "") + ")";
      durasi.value = m;
    };
    if (sMulai && sAkhir && jMulai) {
      sMulai.addEventListener("change", aturDurasi);
      sAkhir.addEventListener("change", aturDurasi);
      aturDurasi();
    }
  }

  // 3. Tampilkan bagian form sesuai pilihan (data-tampil-jika="nama=nilai|nilai2")
  function aturTampil() {
    $$("[data-tampil-jika]").forEach(function (el) {
      var aturan = el.getAttribute("data-tampil-jika").split("=");
      var nilai = aturan[1].split("|");
      var terpilih = $("[name='" + aturan[0] + "']:checked") || $("select[name='" + aturan[0] + "']");
      el.hidden = !terpilih || nilai.indexOf(terpilih.value) < 0;
    });
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches("input[type=radio], select")) aturTampil();
  });
  aturTampil();

  // 4. Klik area kosong kalender -> form booking dengan ruangan, tanggal, jam terisi
  $$(".kal-kolom.bisa-klik").forEach(function (kol) {
    var ppm = parseFloat(kol.closest(".kalender").getAttribute("data-ppm")) || 1;
    var buka = (kol.closest(".kalender").getAttribute("data-buka") || "07:00").split(":");
    var bukaMenit = (+buka[0]) * 60 + (+buka[1]);
    var petunjuk = $(".petunjuk-klik", kol);
    function menitDari(e) {
      var y = e.clientY - kol.getBoundingClientRect().top;
      return Math.floor(y / ppm / 30) * 30 + bukaMenit;
    }
    function teks(m) { return pad(Math.floor(m / 60)) + ":" + pad(m % 60); }
    kol.addEventListener("mousemove", function (e) {
      if (!petunjuk || e.target !== kol) return;
      var m = menitDari(e);
      petunjuk.style.top = ((m - bukaMenit) * ppm) + "px";
      petunjuk.textContent = "+ Booking " + teks(m).replace(":", ".");
    });
    kol.addEventListener("click", function (e) {
      if (e.target !== kol && e.target !== petunjuk) return;
      var m = menitDari(e);
      window.location = kol.getAttribute("data-url") + "&jam_mulai=" + teks(m) + "&jam_selesai=" + teks(Math.min(m + 100, 23 * 60 + 20));
    });
  });

  // Scroll kalender ke jam sekarang (atau jam 7) saat dibuka
  var kal = $(".kalender");
  if (kal) {
    var garis = $(".garis-now", kal);
    if (garis) kal.scrollTop = Math.max(garis.offsetTop - 120, 0);
    else {
      var tops = $$(".blok", kal).map(function (b) { return b.offsetTop; });
      if (tops.length) kal.scrollTop = Math.max(Math.min.apply(null, tops) - 40, 0);
    }
  }

  // 5. Pilih semua (tabel master)
  var semua = $("#pilih-semua");
  if (semua) {
    semua.addEventListener("change", function () {
      $$("input[name=id]").forEach(function (c) { c.checked = semua.checked; });
      hitungPilih();
    });
  }
  function hitungPilih() {
    var n = $$("input[name=id]:checked").length, el = $("#jumlah-pilih");
    if (el) el.textContent = n ? n + " dipilih" : "";
  }
  $$("input[name=id]").forEach(function (c) { c.addEventListener("change", hitungPilih); });

  // 6. Konfirmasi sebelum aksi berbahaya
  document.addEventListener("submit", function (e) {
    var f = e.target, tombol = e.submitter;
    var pesan = (tombol && tombol.getAttribute("data-konfirmasi")) || f.getAttribute("data-konfirmasi");
    if (f.id === "form-massal") {
      var aksi = $("select[name=aksi]", f);
      if (aksi && /hapus|reset/.test(aksi.value)) pesan = "Yakin menjalankan '" + aksi.options[aksi.selectedIndex].text + "' untuk baris terpilih?";
    }
    if (pesan && !window.confirm(pesan)) e.preventDefault();
  });

  // 7. Laci menu di HP
  var tombolLaci = $("#tombol-laci"), laci = $("#laci");
  if (tombolLaci && laci) {
    tombolLaci.addEventListener("click", function () { laci.classList.add("buka"); });
    laci.addEventListener("click", function (e) { if (e.target === laci) laci.classList.remove("buka"); });
  }

  // 8. Kirim form filter otomatis saat pilihan berubah
  $$("form[data-otomatis] select, form[data-otomatis] input[type=date]").forEach(function (el) {
    el.addEventListener("change", function () { el.form.submit(); });
  });

  // Filter terbuka otomatis di layar lebar, terlipat di HP supaya tidak makan tempat
  if (window.matchMedia("(min-width: 900px)").matches) {
    $$("details[data-buka-desktop]").forEach(function (d) { d.open = true; });
  }

  // 10. Tombol mata: tampilkan / sembunyikan password
  $$("input[type=password]").forEach(function (inp) {
    var wadah = document.createElement("div");
    wadah.className = "sandi";
    inp.parentNode.insertBefore(wadah, inp);
    wadah.appendChild(inp);
    var b = document.createElement("button");
    b.type = "button"; b.className = "mata"; b.setAttribute("aria-label", "Tampilkan password");
    b.innerHTML = '<svg class="ikon"><use href="/static/img/ikon.svg#mata"></use></svg>';
    b.addEventListener("click", function () {
      var lihat = inp.type === "password";
      inp.type = lihat ? "text" : "password";
      b.innerHTML = '<svg class="ikon"><use href="/static/img/ikon.svg#' + (lihat ? "mata-tutup" : "mata") + '"></use></svg>';
      b.setAttribute("aria-label", lihat ? "Sembunyikan password" : "Tampilkan password");
    });
    wadah.appendChild(b);
  });

  // 11. Tombol geser tanggal (sebelum / sesudah) di form
  $$("[data-geser]").forEach(function (b) {
    b.addEventListener("click", function () {
      var inp = document.getElementById(b.getAttribute("data-target"));
      if (!inp || !inp.value) return;
      var p = inp.value.split("-"), d = new Date(+p[0], +p[1] - 1, +p[2]);
      d.setDate(d.getDate() + parseInt(b.getAttribute("data-geser"), 10));
      inp.value = d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
      inp.dispatchEvent(new Event("change", { bubbles: true }));
    });
  });

  // 9. PWA: daftarkan service worker
  if ("serviceWorker" in navigator && window.isSecureContext) {
    window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js").catch(function () {}); });
  }

  // ---------- Asisten AI ----------
  var chat = document.getElementById("bawah-chat");
  if (chat) chat.scrollIntoView();
  var kotak = document.getElementById("pesan-chat");
  document.querySelectorAll("[data-isi-chat]").forEach(function (b) {
    b.addEventListener("click", function () { if (kotak) { kotak.value = b.getAttribute("data-isi-chat"); kotak.focus(); } });
  });
  if (kotak) {
    // Enter = kirim, Shift+Enter = baris baru
    kotak.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); kotak.form.requestSubmit(); }
    });
  }
  var formChat = document.getElementById("form-chat");
  if (formChat) {
    formChat.addEventListener("submit", function (e) {
      var isi = kotak ? kotak.value.trim() : "";
      var file = formChat.querySelector("input[type=file]");
      if (!isi && !(file && file.files.length)) { e.preventDefault(); if (kotak) kotak.focus(); return; }
      var t = formChat.querySelector("button[type=submit]");
      // ditunda sedikit supaya isi form tetap ikut terkirim
      setTimeout(function () { t.disabled = true; }, 0);
    });
    // Tombol Kembali di HP memulihkan halaman lama dari cache: aktifkan lagi tombol kirim.
    window.addEventListener("pageshow", function (e) {
      if (e.persisted) window.location.reload();
    });
  }
  // "Asisten sedang bekerja... N detik" + cek status tiap 2 detik
  var berpikir = document.getElementById("berpikir");
  if (berpikir) {
    var mulai = parseInt(berpikir.getAttribute("data-mulai"), 10) * 1000;
    var elDetik = document.getElementById("detik");
    var urlStatus = berpikir.getAttribute("data-status");
    var hitung = function () { elDetik.textContent = Math.max(0, Math.round((Date.now() - mulai) / 1000)); };
    hitung();
    setInterval(hitung, 1000);
    var cek = function () {
      fetch(urlStatus, { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (d) {
        if (!d.proses) window.location.reload(); else setTimeout(cek, 2000);
      }).catch(function () { setTimeout(cek, 4000); });
    };
    setTimeout(cek, 2000);
  }
  // Lampiran: kartu file di dalam kotak chat + seret (drag & drop) file ke halaman
  var inputBerkas = document.getElementById("input-berkas");
  if (inputBerkas) {
    var kartuFile = document.getElementById("file-terlampir");
    var BOLEH = /\.(txt|csv|xlsx|pdf|docx|zip|jpe?g|png|webp)$/i;
    var ukuran = function (b) { return b < 1024 * 1024 ? Math.max(1, Math.round(b / 1024)) + " KB" : (b / 1048576).toFixed(1) + " MB"; };
    var tampilkan = function () {
      var fs = Array.prototype.slice.call(inputBerkas.files || []);
      kartuFile.hidden = !fs.length;
      if (!fs.length) return;
      var total = fs.reduce(function (n, f) { return n + f.size; }, 0);
      var besar = fs.some(function (f) { return f.size > 5 * 1048576; });
      document.getElementById("nama-file").textContent = fs.length === 1 ? fs[0].name : fs.length + " file: " + fs.map(function (f) { return f.name; }).join(", ");
      document.getElementById("ukuran-file").textContent = (fs.length === 1 ? fs[0].name.split(".").pop().toUpperCase() + " · " : "") +
        ukuran(total) + (besar ? " · ada file terlalu besar (maks 5 MB per file)" : "") + (fs.length > 5 ? " · maks 5 file" : "");
    };
    // Memilih file lagi lewat tombol klip MENAMBAH ke daftar (tidak mengganti file yang sudah dipilih).
    var sebelumnya = [];
    inputBerkas.addEventListener("change", function () {
      var dt = new DataTransfer(), nama = {};
      sebelumnya.concat(Array.prototype.slice.call(inputBerkas.files || [])).forEach(function (f) {
        var k = f.name + f.size;
        if (!nama[k]) { nama[k] = 1; dt.items.add(f); }
      });
      inputBerkas.files = dt.files;
      sebelumnya = Array.prototype.slice.call(dt.files);
      tampilkan();
    });
    document.getElementById("hapus-file").addEventListener("click", function () {
      inputBerkas.value = ""; sebelumnya = []; tampilkan(); if (kotak) kotak.focus();
    });
    // Kotak ketik ikut membesar sesuai isi (maks 160px, lihat CSS)
    if (kotak) {
      var tinggi = function () { kotak.style.height = "auto"; kotak.style.height = kotak.scrollHeight + "px"; };
      kotak.addEventListener("input", tinggi);
      document.querySelectorAll("[data-isi-chat]").forEach(function (b) { b.addEventListener("click", tinggi); });
    }
    var seret = document.getElementById("seret-sini"), hitungSeret = 0;
    var adaFile = function (e) { return e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types, "Files") >= 0; };
    var bolehKirim = function () { return !(kotak && kotak.disabled); };
    window.addEventListener("dragenter", function (e) {
      if (!adaFile(e) || !bolehKirim()) return;
      e.preventDefault(); hitungSeret++; seret.hidden = false;
    });
    window.addEventListener("dragleave", function (e) {
      if (!adaFile(e)) return;
      hitungSeret = Math.max(0, hitungSeret - 1); if (!hitungSeret) seret.hidden = true;
    });
    window.addEventListener("dragover", function (e) { if (adaFile(e)) e.preventDefault(); });
    window.addEventListener("drop", function (e) {
      if (!adaFile(e)) return;
      e.preventDefault(); hitungSeret = 0; seret.hidden = true;
      if (!bolehKirim()) return;
      var dt = new DataTransfer(), ditolak = [];
      Array.prototype.forEach.call(inputBerkas.files || [], function (f) { dt.items.add(f); });   // file sebelumnya tetap
      Array.prototype.forEach.call(e.dataTransfer.files, function (f) {
        if (BOLEH.test(f.name)) dt.items.add(f); else ditolak.push(f.name);
      });
      if (ditolak.length) alert("Format belum didukung: " + ditolak.join(", ") + ". Pakai Excel, CSV, ZIP, PDF, Word, teks, atau foto.");
      if (!dt.files.length) return;
      inputBerkas.files = dt.files;
      sebelumnya = Array.prototype.slice.call(dt.files);
      tampilkan();
      if (kotak) kotak.focus();
    });
  }
})();
