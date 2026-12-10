# ORNA Cage Check

Dashboard penilaian otomatis **caging & rigging Roblox Layered Clothing** dari file FBX.
Upload FBX → GitHub Actions menilai pakai Blender (headless) → hasil + viewer 3D muncul di GitHub Pages.

## Yang dinilai (skor 0–100)

| Kategori | Bobot | Isi cek |
|---|---|---|
| Struktur file | 10% | mesh / armature / InnerCage / OuterCage ada, nama cage, 15 bone R15, bone `_end`, 19 attachment `_Att`, jumlah segitiga (maks 4000), transform di-apply, UV, jumlah material |
| Caging | 25% | jumlah vertex & topologi cage = template, UV cage tidak diubah, InnerCage dekat template, OuterCage tidak masuk ke InnerCage, mesh baju di antara kedua cage, lubang cage baru, face cage rusak |
| Rigging / skin weight | 20% | vertex tanpa weight, maks 4 bone per vertex, normalisasi, weight ke Root/HumanoidRootNode/`_end`, weight sesuai bagian badan, kehalusan weight di sendi |
| Tes gerak | 20% | 22 pose (jalan, lari, jongkok, duduk, tendang, buka kaki, putar badan, goyang pinggul, bungkuk, kepala, tangan ke atas, peluk, lompat…): badan tembus keluar baju, baju masuk ke badan, baju ketarik/kempes, tarikan maksimum, face kolaps |

| Multi-badan | 25% | skor tiap badan: tembus saat diam & saat bergerak, baju masuk badan, ketarik |

Kegagalan yang pasti ditolak Roblox (vertex/topologi/UV cage beda, > 4000 segitiga) membuat skor maksimal 49.

**Badan uji** = InnerCage template Roblox (bentuk badan standar layered clothing) yang di-rig otomatis ke armature baju.
`RthroMannequin` hanya dipakai untuk memberi label bagian badan, karena bentuknya tidak pas dengan cage template.
Hasilnya indikasi, bukan simulasi persis WrapLayer Roblox. Cek akhir tetap di Roblox Studio.

## Tes di banyak badan Roblox

Selain badan uji (cage template), tiap baju otomatis dipasang ke 9 badan resmi Roblox (file referensi Creator Hub), lalu digerakkan dengan 13 pose:

| Grup | Badan | Catatan |
|---|---|---|
| Default Studio | Blocky | badan default Roblox Studio |
| Default Studio | Mannequin AA | mannequin resmi Roblox |
| Patung Studio | Patung Classic, Patung Rthro, Patung Rthro Slender | mannequin statis; rig R15 dibuat otomatis (sendi = titik temu antar bagian badan), tiap bagian bergerak kaku seperti R15 |
| Badan referensi | Pria (Semi Realistic/Anime) | Anime Male bentuknya sama |
| Badan referensi | Wanita kompak (Round/Square) | Square Female bentuknya sama |
| Badan referensi | Square Male, Robuta (anime chibi) | |

Patung Rthro Slender bentuknya hampir sama dengan Roxie, Anime Female, dan Semi Realistic Female.
Badan yang bentuknya kembar sengaja tidak dites dua kali (sudah dicek: selisih cage < 0,2 stud).

Cara memasangnya meniru WrapLayer Roblox: InnerCage baju dipasangkan ke OuterCage badan lewat UV cage,
mesh baju mengikuti cage (Surface Deform), lalu di-skin ke rig badan itu. Skornya masuk kategori **Multi-badan** (bobot 25%).
Di viewer, pilih badan lewat tombol di atas model; semua mode (kedalaman tembus, X-ray, weight, gerak manual) ikut jalan di badan itu.

Tambah badan lain (misalnya badan dari marketplace), asal punya 15 cage `*_OuterCage` dan rig R15 — atau, kalau berupa patung statis, 15 bagian `*_Geo` (rig dibuat otomatis):
```bash
python analyzer/prep_body.py path/ke/Badan.fbx id_badan "Nama Badan" "Marketplace"
```
Ini membuat `bodies/prepared/id_badan.blend` dan menambah entri di `bodies/bodies.json`. Commit keduanya,
lalu jalankan workflow dengan "Nilai ulang semua baju".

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
analyzer/multibody.py tes baju di banyak badan (wrap lewat cage)
analyzer/prep_body.py siapkan badan baru
analyzer/vault.py     PIN & enkripsi data dashboard
templates/            Clothing_Cage_Template.fbx & Rig_and_Attachments_Template.fbx (Roblox)
bodies/               RthroMannequin.fbx (label bagian badan), prepared/*.blend + bodies.json (badan tes)
input/                taruh FBX baju di sini
site/                 dashboard (GitHub Pages); site/data = hasil penilaian
```
