#!/usr/bin/env python3
"""Fetch formasi CASN dari API publik BKN, kompres ala Januy, simpan jadi formasi.json.
Jalan di GitHub Actions tiap hari. Tanpa login / API key.
Sumber: https://api-rekrutmen.bkn.go.id/portal/api/spf
"""
import json, urllib.request, datetime, pathlib, sys

API = "https://api-rekrutmen.bkn.go.id/portal/api/spf"
OUT = pathlib.Path(__file__).resolve().parent.parent / "formasi.json"
UPDATES = pathlib.Path(__file__).resolve().parent.parent / "updates.json"
TAHAPAN_FLAG = pathlib.Path(__file__).resolve().parent.parent / "tahapan_changed.txt"

# Peta nama instansi (persis seperti di API BKN) -> file logo lokal.
# File-file ini juga ada di sscasn.bkn.go.id dengan path yang sama, jadi
# situs bisa fallback ke BKN kalau file lokal tidak ada. Nama yang tidak
# ada di peta ini -> "" (situs pakai logo Garuda bawaan).
# Catatan: nama di data BKN kadang beda dari nama file (mis. data bilang
# "Kejaksaan Republik Indonesia" tapi file-nya logo_kejaksaan_agung_...).
INSTANSI_LOGO = {
    "Kementerian Sosial": "assets/logo/logo_kemensos.webp",
    "Badan Gizi Nasional": "assets/logo/casn_phtc_2026/logo_badan_gizi_nasional_bgn.webp",
    "Badan Intelijen Negara": "assets/logo/casn_phtc_2026/logo_badan_intelijen_negara_bin.webp",
    "Badan Pemeriksa Keuangan": "assets/logo/casn_phtc_2026/logo_badan_pemeriksa_keuangan_bpk.webp",
    "Badan Pengawasan Keuangan dan Pembangunan": "assets/logo/casn_phtc_2026/logo_badan_pengawasan_keuangan_dan_pembangunan_bpkp.webp",
    "Badan Pusat Statistik": "assets/logo/casn_phtc_2026/logo_badan_pusat_statistik_bps.webp",
    "Badan Siber dan Sandi Negara": "assets/logo/casn_phtc_2026/logo_badan_siber_dan_sandi_negara_bssn.webp",
    "Kejaksaan Republik Indonesia": "assets/logo/casn_phtc_2026/logo_kejaksaan_agung_kejagung.webp",
    "Kementerian Agama": "assets/logo/casn_phtc_2026/logo_kementerian_agama_kemenag.webp",
    "Kementerian Hak Asasi Manusia": "assets/logo/casn_phtc_2026/logo_kementerian_hak_asasi_manusia_kemenham.webp",
    "Kementerian Hukum": "assets/logo/casn_phtc_2026/logo_kementerian_hukum_kemenkum.webp",
    "Kementerian Imigrasi dan Pemasyarakatan": "assets/logo/casn_phtc_2026/logo_kementerian_imigrasi_dan_pemasyarakatan_kemenimipas.webp",
    "Kementerian Kehutanan": "assets/logo/casn_phtc_2026/logo_kementerian_kehutanan_kemenhut.webp",
    "Kementerian Kelautan dan Perikanan": "assets/logo/casn_phtc_2026/logo_kementerian_kelautan_dan_perikanan_kkp.webp",
    "Kementerian Kependudukan Dan Pembangunan Keluarga/Badan Kependudukan Dan Keluarga Berencana Nasional": "assets/logo/casn_phtc_2026/logo_kementerian_kependudukan_dan_pembangunan_keluarga_kemendukbangga.webp",
    "Kementerian Kesehatan": "assets/logo/casn_phtc_2026/logo_kementerian_kesehatan_kemenkes.webp",
    "Kementerian Keuangan": "assets/logo/casn_phtc_2026/logo_kementerian_keuangan_kemenkeu.webp",
    "Kementerian Koperasi": "assets/logo/casn_phtc_2026/logo_kementerian_koperasi_kemenkop.webp",
    "Kementerian Luar Negeri": "assets/logo/casn_phtc_2026/logo_kementerian_luar_negeri_kemlu.webp",
    "Kementerian Pertanian": "assets/logo/casn_phtc_2026/logo_kementerian_pertanian_kementan.webp",
    "Kepolisian Negara": "assets/logo/casn_phtc_2026/logo_kepolisian_negara_republik_indonesia_polri.webp",
    "Mahkamah Agung RI": "assets/logo/casn_phtc_2026/logo_mahkamah_agung_ma.webp",
}

def signature(d, r):
    """Tanda tangan satu formasi yang sudah di-decode (bukan indeks dict),
    supaya perubahan teks (mis. nama lokasi) ikut terdeteksi sebagai diubah."""
    jur = tuple(d["jurusan"][i] for i in r.get("jur", []))
    req = tuple((d["persyaratan"][p[0]], bool(p[1])) for p in r.get("req", []))
    jd = d["jobdesc"][r["jd"]] if r.get("jd", -1) >= 0 else None
    g = tuple(r["g"]) if r.get("g") else None
    return (
        r["n"], d["instansi"][r["i"]], d["pengadaan"][r["p"]], r["jf"],
        d["jabatan"][r["j"]], d["lokasi"][r["l"]], tuple(r["u"]), g,
        bool(r["str"]), jur, req, jd, r.get("gp"),
    )

def load_updates():
    if UPDATES.exists():
        try:
            return json.loads(UPDATES.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"version": 1, "refreshCron": "0 * * * *", "lastChecked": None, "total": 0, "updates": []}

def dedup(values):
    idx, out = {}, []
    for v in values:
        if v not in idx:
            idx[v] = len(out)
            out.append(v)
    return idx, out

def main():
    print("Fetch", API)
    # Simpan data lama dulu — dipakai untuk menghitung diff (baru/dihapus/diubah)
    old = None
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception as e:
            print("Gagal baca formasi.json lama:", e)
    req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SSCASN-Explorer/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = json.load(r)
    data = raw["data"]
    print(f"Dapat {len(data)} formasi, error={raw.get('error')}")

    # Kumpulkan nilai unik dulu
    events_idx, events = dedup([(r["event_id"], r["nama_event"]) for r in data])
    instansi_idx, instansi = dedup([r["instansi"] for r in data])
    pengadaan_idx, pengadaan = dedup([r["jenis_pengadaan"] for r in data])
    # Januy: jenis = [Umum, Penyandang Disabilitas, Lulusan Terbaik, Putra/Putri Papua]
    # urutan dari BKN: UMUM, PENYANDANG DISABILITAS, LULUSAN TERBAIK, PUTRA/PUTRI PAPUA
    jenis_list = ["Umum", "Penyandang Disabilitas", "Lulusan Terbaik", "Putra/Putri Papua"]
    jenis_map = {"UMUM":0, "PENYANDANG DISABILITAS":1, "LULUSAN TERBAIK":2, "PUTRA/PUTRI PAPUA":3}
    jabatan_idx, jabatan = dedup([r["nama_jabatan"] for r in data])
    lokasi_idx, lokasi = dedup([r["lokasi_formasi"] for r in data])
    # jurusan: split nama_pendidikan pakai " | "
    all_jurusan = []
    for r in data:
        if r.get("nama_pendidikan"):
            all_jurusan.extend([x.strip() for x in r["nama_pendidikan"].split("|")])
    jurusan_idx, jurusan = dedup(all_jurusan)
    jobdesc_idx, jobdesc = dedup([r["jobdesc"] for r in data if r.get("jobdesc")])
    # persyaratan: teks unik
    all_req = []
    for r in data:
        for p in r.get("persyaratan") or []:
            all_req.append(p["nama"])
    req_idx, persyaratan = dedup(all_req)

    rows = []
    for r in data:
        jur = []
        if r.get("nama_pendidikan"):
            jur = [jurusan_idx[x.strip()] for x in r["nama_pendidikan"].split("|")]
        req = []
        for p in r.get("persyaratan") or []:
            req.append([req_idx[p["nama"]], bool(p.get("mandatory"))])
        g = None
        if r.get("penghasilan_min") is not None:
            g = [r["penghasilan_min"], r["penghasilan_max"]]
        rows.append({
            "id": r["id"],
            "e": events_idx[(r["event_id"], r["nama_event"])],
            "r": r["rekrutmen_id"],
            "i": instansi_idx[r["instansi"]],
            "p": pengadaan_idx[r["jenis_pengadaan"]],
            "jf": jenis_map.get(r["jenis_formasi"], 0),
            "j": jabatan_idx[r["nama_jabatan"]],
            "l": lokasi_idx[r["lokasi_formasi"]],
            "n": r["jumlah"],
            "u": [r["usia_min"], r["usia_max"]],
            "g": g,
            "str": bool(r.get("is_butuh_str")),
            "jur": jur,
            "gp": r.get("group_pendidikan"),
            "req": req,
            "jd": jobdesc_idx[r["jobdesc"]] if r.get("jobdesc") else -1,
        })

    out = {
        "version": 1,
        "fetchedAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": "https://sscasn.bkn.go.id/daftar-formasi/",
        "dict": {
            "events": [{"id": k[0], "nama": k[1]} for k in events],
            "instansi": instansi,
            "instansiLogo": [INSTANSI_LOGO.get(n, "") for n in instansi],
            "pengadaan": pengadaan,
            "jenis": jenis_list,
            "jabatan": jabatan,
            "lokasi": lokasi,
            "jurusan": jurusan,
            "jobdesc": jobdesc,
            "persyaratan": persyaratan,
        },
        "rows": rows,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Tulis {OUT} : {len(rows)} rows, {OUT.stat().st_size/1024/1024:.2f} MB")
    print(f"Total kebutuhan: {sum(r['jumlah'] for r in data)}")
    print(f"Dict: instansi {len(instansi)}, jabatan {len(jabatan)}, jurusan {len(jurusan)}, lokasi {len(lokasi)}")

    # --- Riwayat pembaruan (ala Januy /api/updates): hanya sinkron yang mengubah data ---
    now = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    total_kebutuhan = sum(r["jumlah"] for r in data)
    tahapan_changed = False
    try:
        tahapan_changed = TAHAPAN_FLAG.read_text(encoding="utf-8").strip() == "true"
    except Exception:
        pass
    new_sigs = {r["id"]: signature(out["dict"], r) for r in rows}
    if old is None:
        entry = {"at": now, "status": "initial", "rows": len(rows), "kebutuhan": total_kebutuhan,
                 "instansi": len(instansi), "tahapanChanged": tahapan_changed,
                 "added": len(rows), "removed": 0, "modified": 0,
                 "rowsDelta": len(rows), "kebutuhanDelta": total_kebutuhan, "instansiChanges": []}
        changed = True
    else:
        old_sigs = {r["id"]: signature(old["dict"], r) for r in old["rows"]}
        added_ids = set(new_sigs) - set(old_sigs)
        removed_ids = set(old_sigs) - set(new_sigs)
        modified_ids = {i for i in set(new_sigs) & set(old_sigs) if new_sigs[i] != old_sigs[i]}
        old_kebutuhan = sum(r["n"] for r in old["rows"])
        # Perubahan per instansi
        def per_instansi(rows_, d):
            agg = {}
            for r in rows_:
                name = d["instansi"][r["i"]]
                a = agg.setdefault(name, [0, 0])
                a[0] += 1
                a[1] += r["n"]
            return agg
        new_agg = per_instansi(rows, out["dict"])
        old_agg = per_instansi(old["rows"], old["dict"])
        inst_changes = []
        for name in sorted(set(new_agg) - set(old_agg)):
            inst_changes.append({"instansi": name, "formasi": new_agg[name][0], "kebutuhan": new_agg[name][1], "baru": True})
        for name in sorted(set(old_agg) - set(new_agg)):
            inst_changes.append({"instansi": name, "formasi": old_agg[name][0], "kebutuhan": old_agg[name][1], "dihapus": True})
        changed = bool(added_ids or removed_ids or modified_ids or tahapan_changed)
        entry = {"at": now, "status": "changed" if changed else "unchanged",
                 "rows": len(rows), "kebutuhan": total_kebutuhan,
                 "instansi": len(instansi), "tahapanChanged": tahapan_changed,
                 "added": len(added_ids), "removed": len(removed_ids), "modified": len(modified_ids),
                 "rowsDelta": len(rows) - len(old["rows"]), "kebutuhanDelta": total_kebutuhan - old_kebutuhan,
                 "instansiChanges": inst_changes}
        print(f"Diff: +{len(added_ids)} baru, -{len(removed_ids)} dihapus, ~{len(modified_ids)} diubah, kebutuhan {total_kebutuhan - old_kebutuhan:+d}")
    if changed:
        log = load_updates()
        log["updates"].append(entry)
        log["updates"] = log["updates"][-200:]
        log["lastChecked"] = now
        log["total"] = len(log["updates"])
        UPDATES.write_text(json.dumps(log, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"Riwayat ditambah: {entry['at']} status={entry['status']} rows={entry['rows']}")
    else:
        print("Tidak ada perubahan data — riwayat tidak ditambah.")

if __name__ == "__main__":
    main()
