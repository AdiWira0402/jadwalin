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
      var info = document.getElementById("nama-file");
      if (info) info.textContent = "Mengirim...";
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
  document.querySelectorAll("input[data-nama-file]").forEach(function (inp) {
    inp.addEventListener("change", function () {
      var el = document.getElementById(inp.getAttribute("data-nama-file"));
      if (el) el.textContent = inp.files.length ? "📎 " + inp.files[0].name + " ·" : "";
    });
  });
})();
