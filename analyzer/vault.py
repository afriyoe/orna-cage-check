"""Kunci data dashboard dengan PIN, tanpa menyimpan PIN di GitHub.

- Kunci publik (dipakai GitHub Actions untuk mengenkripsi hasil) disimpan terbuka di site/data/lock.json.
- Kunci privat ikut disimpan di lock.json tapi terenkripsi AES-GCM dengan kunci turunan PIN (PBKDF2, 600rb iterasi).
- Browser: PIN -> buka kunci privat -> dekripsi tiap file .enc.

Buat / ganti PIN (di komputer sendiri):
    python analyzer/vault.py set-pin
"""
import base64
import getpass
import json
import os
import struct
import sys

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"ORNA1"
ITER = 600_000
b64 = lambda b: base64.b64encode(b).decode()
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def make_lock(pin: str) -> dict:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    pk8 = priv.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    spki = priv.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(hashes.SHA256(), 32, salt, ITER).derive(pin.encode())
    return {"v": 1, "salt": b64(salt), "iter": ITER, "iv": b64(iv),
            "priv": b64(AESGCM(key).encrypt(iv, pk8, None)), "pub": b64(spki)}


def load_pub(lock: dict):
    return serialization.load_der_public_key(base64.b64decode(lock["pub"]))


def encrypt(data: bytes, pub) -> bytes:
    k, iv = os.urandom(32), os.urandom(12)
    wrapped = pub.encrypt(k, OAEP)
    return MAGIC + struct.pack(">H", len(wrapped)) + wrapped + iv + AESGCM(k).encrypt(iv, data, None)


def decrypt(blob: bytes, lock: dict, pin: str) -> bytes:  # untuk tes
    key = PBKDF2HMAC(hashes.SHA256(), 32, base64.b64decode(lock["salt"]), lock["iter"]).derive(pin.encode())
    pk8 = AESGCM(key).decrypt(base64.b64decode(lock["iv"]), base64.b64decode(lock["priv"]), None)
    priv = serialization.load_der_private_key(pk8, None)
    n = struct.unpack(">H", blob[5:7])[0]
    k = priv.decrypt(blob[7:7 + n], OAEP)
    return AESGCM(k).decrypt(blob[7 + n:19 + n], blob[19 + n:], None)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "set-pin":
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pin = getpass.getpass("PIN baru: ")
        if pin != getpass.getpass("Ulangi PIN: "):
            sys.exit("PIN tidak sama.")
        path = os.path.join(root, "site", "data", "lock.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(make_lock(pin), open(path, "w"), indent=1)
        print("lock.json dibuat. Jalankan ulang penilaian semua baju (Actions > Run workflow > ulang semua).")
    else:
        print(__doc__)
