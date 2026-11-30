#!/usr/bin/env python3
"""Fetch formasi CASN dari API publik BKN, kompres ala Januy, simpan jadi formasi.json.
Jalan di GitHub Actions tiap hari. Tanpa login / API key.
Sumber: https://api-rekrutmen.bkn.go.id/portal/api/spf
"""
import json, urllib.request, datetime, pathlib, sys

API = "https://api-rekrutmen.bkn.go.id/portal/api/spf"
OUT = pathlib.Path(__file__).resolve().parent.parent / "formasi.json"

def dedup(values):
    idx, out = {}, []
    for v in values:
        if v not in idx:
            idx[v] = len(out)
            out.append(v)
    return idx, out

def main():
    print("Fetch", API)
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

if __name__ == "__main__":
    main()
