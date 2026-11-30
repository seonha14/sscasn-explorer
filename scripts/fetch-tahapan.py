#!/usr/bin/env python3
"""Fetch jadwal/tahapan rekrutmen CASN dari API publik BKN, simpan jadi tahapan.json.
Jalan di GitHub Actions tiap jam, bareng fetch-formasi.py. Tanpa login / API key.
Sumber: https://api-rekrutmen.bkn.go.id/portal/api/tahapan
Format output mengikuti /api/tahapan Januy (rekrutmen + tahapan ringkas).
"""
import json, urllib.request, datetime, pathlib

API = "https://api-rekrutmen.bkn.go.id/portal/api/tahapan"
OUT = pathlib.Path(__file__).resolve().parent.parent / "tahapan.json"
FLAG = pathlib.Path(__file__).resolve().parent.parent / "tahapan_changed.txt"

def main():
    print("Fetch", API)
    req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) SSCASN-Explorer/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = json.load(r)
    data = raw["data"]
    print(f"Dapat {len(data)} rekrutmen, error={raw.get('error')}")

    rekrutmen = []
    for row in data:
        tahapan = []
        for t in row.get("rekrutmen_tahapan") or []:
            # BKN punya tahapan tanpa nama (null) — Januy membuangnya
            nama = (t.get("nama") or "").strip()
            if not nama:
                continue
            nama = " ".join(nama.split())
            mulai = t.get("tanggal_mulai") or t.get("mulai")
            akhir = t.get("tanggal_akhir") or t.get("tanggal_selesai") or t.get("akhir")
            link = t.get("link") or None
            tahapan.append({
                "nama": nama,
                "mulai": mulai,
                "akhir": akhir,
                "link": link if link else None,
            })
        tahapan.sort(key=lambda x: x["mulai"] or "")
        rekrutmen.append({
            "rekrutmenId": row.get("rekrutmen_id"),
            "eventId": row.get("event_id"),
            "event": (row.get("event_nama") or "").strip(),
            "tahun": str(row.get("event_tahun") or ""),
            "pengadaan": row.get("jenis_pengadaan_nama"),
            "instansi": row.get("rekrutmen_instansi_nama"),
            "tahapan": tahapan,
        })

    out = {
        "version": 1,
        "fetchedAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"),
        "source": "https://sscasn.bkn.go.id/",
        "rekrutmen": rekrutmen,
    }
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
    changed = True
    if OUT.exists():
        try:
            old_text = OUT.read_text(encoding="utf-8")
            # Bandingkan tanpa fetchedAt (jamnya selalu beda)
            old_obj = json.loads(old_text)
            old_obj.pop("fetchedAt", None)
            new_obj = dict(out)
            new_obj.pop("fetchedAt", None)
            changed = json.dumps(old_obj, ensure_ascii=False, sort_keys=True) != json.dumps(new_obj, ensure_ascii=False, sort_keys=True)
        except Exception:
            changed = True
    OUT.write_text(text, encoding="utf-8")
    FLAG.write_text("true" if changed else "false", encoding="utf-8")
    total_tahapan = sum(len(r["tahapan"]) for r in rekrutmen)
    print(f"Tulis {OUT} : {len(rekrutmen)} rekrutmen, {total_tahapan} tahapan, {OUT.stat().st_size/1024:.1f} KB, berubah={changed}")

if __name__ == "__main__":
    main()
