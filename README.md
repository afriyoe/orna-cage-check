# ORNA Cage Check

Dashboard penilaian otomatis **caging & rigging Roblox Layered Clothing** dari file FBX.
Upload FBX → GitHub Actions menilai pakai Blender (headless) → hasil + viewer 3D muncul di GitHub Pages.

## Yang dinilai (skor 0–100)

| Kategori | Bobot | Isi cek |
|---|---|---|
| Struktur file | 15% | mesh / armature / InnerCage / OuterCage ada, nama cage, 15 bone R15, bone `_end`, 19 attachment `_Att`, jumlah segitiga (maks 4000), transform di-apply, UV, jumlah material |
| Caging | 30% | jumlah vertex & topologi cage = template, UV cage tidak diubah, InnerCage dekat template, OuterCage tidak masuk ke InnerCage, mesh baju di antara kedua cage, lubang cage baru, face cage rusak |
| Rigging / skin weight | 25% | vertex tanpa weight, maks 4 bone per vertex, normalisasi, weight ke Root/HumanoidRootNode/`_end`, weight sesuai bagian badan, kehalusan weight di sendi |
| Tes gerak | 30% | 22 pose (jalan, lari, jongkok, duduk, tendang, buka kaki, putar badan, goyang pinggul, bungkuk, kepala, tangan ke atas, peluk, lompat…): badan tembus keluar baju, baju masuk ke badan, baju ketarik/kempes, tarikan maksimum, face kolaps |

Kegagalan yang pasti ditolak Roblox (vertex/topologi/UV cage beda, > 4000 segitiga) membuat skor maksimal 49.

**Badan uji** = InnerCage template Roblox (bentuk badan standar layered clothing) yang di-rig otomatis ke armature baju.
`RthroMannequin` hanya dipakai untuk memberi label bagian badan, karena bentuknya tidak pas dengan cage template.
Hasilnya indikasi, bukan simulasi persis WrapLayer Roblox. Cek akhir tetap di Roblox Studio.

## Viewer 3D di dashboard

- **Animasi tes otomatis**: 22 pose berurutan; klik baris pose untuk melompat ke pose itu.
- **🦴 Gerakkan rig sendiri**: semua 15 bone R15 bisa digerakkan dengan slider (ayun, buka samping, putar, plus naik/turun pinggul) atau gizmo putar. Bisa juga klik bagian badan/baju untuk memilih bone. Ada pose cepat sebagai titik awal.
- **🔴 Kedalaman tembus**: dihitung langsung di browser pada pose apa pun (animasi maupun manual). Makin dalam badan menembus baju, makin merah. Vertex baju yang masuk ke badan juga diwarnai.
- **👁 Tembus pandang (X-ray)**: baju dibuat transparan supaya bagian dalam dan badan yang tembus kelihatan.
- **⚖️ Cek weight**: weight per bone ala Blender (biru 0 → merah 1), mode warna bone dominan, vertex tanpa weight berwarna ungu, plus cek weight ke Root/HumanoidRootNode.
- **🧩 Cek cage**: di pose template. Hijau = baju rapi di antara cage, oranye-merah = kena kulit / masuk InnerCage, ungu = keluar OuterCage, merah = OuterCage terbalik, garis merah = lubang cage baru.
- **🔥 Heatmap tes otomatis**: gabungan area terparah dari semua pose.

## Setup di GitHub (sekali saja)

1. Buat repo baru (misal `orna-cage-check`) lalu upload semua isi folder ini.
2. **Settings → Pages → Build and deployment → Source: GitHub Actions**.
3. **Settings → Actions → General → Workflow permissions: Read and write**.
4. Tab **Actions → "Nilai baju & update dashboard" → Run workflow** untuk penilaian pertama.
5. Dashboard ada di `https://<username>.github.io/orna-cage-check/`.

> ⚠️ GitHub Pages gratis hanya untuk repo **publik**. Artinya file FBX di `input/` dan model GLB di `site/data/` bisa diunduh siapa pun.
> Kalau mau aman, pakai repo private + GitHub Pro (Pages untuk repo private), atau jalankan lokal saja (lihat bawah).

## PIN dashboard

Data dashboard (`site/data/*/*.enc`: laporan + model 3D) dienkripsi. Browser hanya bisa membukanya setelah PIN benar dimasukkan.
PIN **tidak** disimpan di GitHub: Actions hanya memegang kunci publik (`site/data/lock.json`) untuk mengunci hasil,
sedangkan kunci pembukanya ada di file yang sama tapi terenkripsi dengan PIN (PBKDF2 600.000 iterasi + AES-GCM).

Ganti PIN (di komputer sendiri, lalu push):
```bash
pip install cryptography
python analyzer/vault.py set-pin
```
Setelah itu jalankan Actions → Run workflow → centang "Nilai ulang semua baju", karena hasil lama terkunci dengan PIN lama.

> Catatan: file FBX di `input/` tetap terbuka di repo publik. PIN hanya melindungi isi dashboard.

## Pemakaian harian

- Upload FBX baru ke folder `input/` (tombol **＋ Upload FBX** di dashboard langsung membuka halaman upload GitHub). Hanya file baru atau yang berubah yang dinilai ulang.
- Hapus FBX dari `input/` → hasilnya ikut hilang dari dashboard.
- Nilai ulang semua: Actions → Run workflow → centang "Nilai ulang semua baju".

Format FBX yang diharapkan sama seperti template Roblox: `NamaBaju` (mesh ber-skin), `NamaBaju_InnerCage`, `NamaBaju_OuterCage`, Armature R15, dan attachment `*_Att`.

## Jalankan lokal (tanpa GitHub)

```bash
pip install bpy==5.3.1 numpy          # Python 3.13
python analyzer/analyze.py            # nilai semua FBX di input/
cd site && python -m http.server 8000 # buka http://localhost:8000
```

## Struktur folder

```
analyzer/analyze.py   mesin penilaian (Blender bpy)
analyzer/poses.py     daftar 22 pose tes gerak (bisa ditambah/diubah)
templates/            Clothing_Cage_Template.fbx & Rig_and_Attachments_Template.fbx (Roblox)
bodies/               RthroMannequin.fbx (label bagian badan)
input/                taruh FBX baju di sini
site/                 dashboard (GitHub Pages); site/data = hasil penilaian
```
