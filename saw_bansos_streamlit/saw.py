"""
Pemetaan skor di bawah hanya CONTOH akademik.
Validasi semua skala dan bobot dengan kebijakan program bantuan yang sah.
Jangan gunakan skor sebagai keputusan otomatis penerimaan/penolakan.
"""
CRITERIA = {
    "umur": {"label":"Umur", "type":"benefit", "description":"Skor umur berbasis kelompok; bukan semakin tua semakin otomatis lebih layak."},
    "pendapatan": {"label":"Pendapatan", "type":"cost", "description":"Pendapatan lebih rendah memperoleh skor prioritas lebih tinggi."},
    "pekerjaan": {"label":"Pekerjaan", "type":"benefit", "description":"Contoh skor kondisi pekerjaan; perlu disesuaikan aturan."},
    "perkawinan": {"label":"Status perkawinan", "type":"benefit", "description":"Contoh skor kerentanan rumah tangga; jangan jadikan status sebagai diskriminasi."},
    "desil": {"label":"Desil", "type":"cost", "description":"Desil 1 diasumsikan paling membutuhkan; verifikasi sumber desil."},
    "tempat_tinggal": {"label":"Kondisi tempat tinggal", "type":"benefit", "description":"Kondisi hunian lebih tidak layak mendapat skor lebih tinggi."},
    "tanggungan": {"label":"Jumlah tanggungan", "type":"benefit", "description":"Jumlah tanggungan lebih banyak mendapat skor lebih tinggi, dengan batas skala."},
    "pendidikan": {"label":"Pendidikan", "type":"benefit", "description":"Contoh indikator kerentanan; harus ditinjau relevansinya."},
    "disabilitas": {"label":"Disabilitas", "type":"benefit", "description":"Perlu pendekatan aksesibilitas dan verifikasi, bukan mengurangi hak."},
    "aset": {"label":"Aset", "type":"cost", "description":"Aset lebih besar diasumsikan mengurangi prioritas; definisi aset harus jelas."}
}
DEFAULT_WEIGHTS = {
    "umur":0.08, "pendapatan":0.18, "pekerjaan":0.10, "perkawinan":0.06,
    "desil":0.18, "tempat_tinggal":0.12, "tanggungan":0.08,
    "pendidikan":0.04, "disabilitas":0.08, "aset":0.08
}
OPTIONS = {
    "pekerjaan":["Tidak bekerja","Pekerja informal","Buruh harian","Petani/nelayan kecil","Wiraswasta kecil","Pekerja tetap"],
    "perkawinan":["Belum menikah","Menikah","Cerai hidup","Cerai mati"],
    "tempat_tinggal":["Tidak layak","Kurang layak","Sederhana","Layak"],
    "pendidikan":["Tidak sekolah","SD","SMP","SMA/SMK","Diploma","Sarjana atau lebih"],
    "disabilitas":["Tidak","Ya - ringan","Ya - sedang","Ya - berat"],
    "aset":["Sangat sedikit","Sedikit","Sedang","Banyak"]
}
def criteria_options(key):
    return OPTIONS[key]

def score_applicant(a):
    # Skala 1-5. Ubah berdasarkan dasar kebijakan yang dapat dipertanggungjawabkan.
    age = int(a["umur"])
    umur = 5 if age >= 60 else 4 if age >= 45 else 3 if age >= 25 else 2 if age >= 18 else 1
    income = float(a["pendapatan"])
    pendapatan = 5 if income <= 500000 else 4 if income <= 1000000 else 3 if income <= 2000000 else 2 if income <= 4000000 else 1
    pekerjaan_map = {"Tidak bekerja":5,"Pekerja informal":4,"Buruh harian":4,"Petani/nelayan kecil":4,"Wiraswasta kecil":3,"Pekerja tetap":1}
    perkawinan_map = {"Belum menikah":2,"Menikah":3,"Cerai hidup":4,"Cerai mati":5}
    desil = max(1,min(10,int(a["desil"])))
    desil_score = 11-desil
    rumah_map = {"Tidak layak":5,"Kurang layak":4,"Sederhana":3,"Layak":1}
    tanggungan = min(5, max(1, int(a["tanggungan"])+1))
    pendidikan_map = {"Tidak sekolah":5,"SD":4,"SMP":3,"SMA/SMK":2,"Diploma":1,"Sarjana atau lebih":1}
    disabilitas_map = {"Tidak":1,"Ya - ringan":3,"Ya - sedang":4,"Ya - berat":5}
    aset_map = {"Sangat sedikit":5,"Sedikit":4,"Sedang":2,"Banyak":1}
    return {
        "umur":umur, "pendapatan":pendapatan, "pekerjaan":pekerjaan_map[a["pekerjaan"]],
        "perkawinan":perkawinan_map[a["perkawinan"]], "desil":desil_score,
        "tempat_tinggal":rumah_map[a["tempat_tinggal"]], "tanggungan":tanggungan,
        "pendidikan":pendidikan_map[a["pendidikan"]], "disabilitas":disabilitas_map[a["disabilitas"]],
        "aset":aset_map[a["aset"]]
    }

def calculate_saw(applicants, weights):
    keys = list(CRITERIA.keys())
    total_w = sum(float(weights.get(k,0)) for k in keys)
    if total_w <= 0:
        raise ValueError("Total bobot harus lebih besar dari 0.")
    normalized_weights = {k:float(weights.get(k,0))/total_w for k in keys}
    raw = [score_applicant(a) for a in applicants]
    maxima = {k:max(row[k] for row in raw) for k in keys}
    minima = {k:min(row[k] for row in raw) for k in keys}
    norm = []
    for row in raw:
        nrow = {}
        for k in keys:
            if CRITERIA[k]["type"] == "benefit":
                nrow[k] = row[k] / maxima[k] if maxima[k] else 0
            else:
                nrow[k] = minima[k] / row[k] if row[k] else 0
        norm.append(nrow)
    results = []
    for i, a in enumerate(applicants):
        score = sum(norm[i][k]*normalized_weights[k] for k in keys)
        results.append({
            "peringkat":0, "id":a["id"], "nama":a["nama"],
            "kode_keluarga":a.get("kode_keluarga",""), "skor":round(score,6),
            "status_tinjauan":"Perlu verifikasi petugas"
        })
    results.sort(key=lambda x:x["skor"], reverse=True)
    for i, r in enumerate(results,1):
        r["peringkat"] = i
    matrix = []
    normalized = []
    for i,a in enumerate(applicants):
        row = {"Nama":a["nama"]}
        row.update({CRITERIA[k]["label"]:raw[i][k] for k in keys})
        matrix.append(row)
        nrow = {"Nama":a["nama"]}
        nrow.update({CRITERIA[k]["label"]:round(norm[i][k],4) for k in keys})
        normalized.append(nrow)
    return results, matrix, normalized
