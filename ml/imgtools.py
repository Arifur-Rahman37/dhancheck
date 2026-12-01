"""Small image helpers used by the data audit (numpy + Pillow only)."""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

HASH_SIZE = 16  # 16x16 difference hash = 256 bits
_POPCOUNT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def analyse_image(path: Path) -> dict:
    """Open one image. Returns size, blur, brightness and a 256-bit dHash.

    Raises on corrupt/unreadable files (caller marks them as corrupt).
    """
    with Image.open(path) as im:
        im.load()
        return analyse_image_pil(im)


def analyse_image_pil(im: Image.Image) -> dict:
    width, height = im.size
    gray = im.convert("L")
    small = np.asarray(gray.resize((HASH_SIZE + 1, HASH_SIZE), Image.BILINEAR), dtype=np.int16)
    bits = (small[:, 1:] > small[:, :-1]).astype(np.uint8).ravel()
    work = gray.copy()
    work.thumbnail((256, 256))
    arr = np.asarray(work, dtype=np.float32)
    lap = (
        -4 * arr[1:-1, 1:-1]
        + arr[:-2, 1:-1] + arr[2:, 1:-1] + arr[1:-1, :-2] + arr[1:-1, 2:]
    )
    return {
        "width": width,
        "height": height,
        "blur_score": float(lap.var()),
        "brightness": float(arr.mean()),
        "dhash": np.packbits(bits),  # 32 bytes
    }


def near_duplicate_pairs(hashes: np.ndarray, threshold: int, block: int = 256):
    """hashes: (N, 32) uint8. Yields (i, j, distance) with i<j and distance<=threshold."""
    n = len(hashes)
    out = []
    for start in range(0, n, block):
        chunk = hashes[start:start + block]
        xor = np.bitwise_xor(chunk[:, None, :], hashes[None, :, :])
        dist = _POPCOUNT[xor].sum(axis=2, dtype=np.int32)
        rows, cols = np.nonzero(dist <= threshold)
        for r, c in zip(rows, cols):
            i = start + int(r)
            j = int(c)
            if i < j:
                out.append((i, j, int(dist[r, c])))
    return out


class UnionFind:
    def __init__(self, n: int):
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra
