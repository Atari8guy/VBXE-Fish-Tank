"""Tiny LZ for the loader. Stream of tokens:
  0nnnnnnn            literal run: n+1 bytes follow (1..128)
  1nnnnnnn lo hi      copy n+3 bytes (3..130) from 'distance' bytes back (lo/hi, 1..4096)
Each 4K chunk is packed on its own and ends when 4096 bytes are out."""
def pack(data):
    n = len(data); i = 0; out = bytearray(); lit = bytearray()
    heads = {}
    def flush():
        while lit:
            k = min(128, len(lit)); out.append(k - 1); out.extend(lit[:k]); del lit[:k]
    while i < n:
        best_l, best_d = 0, 0
        if i + 3 <= n:
            key = bytes(data[i:i + 3])
            for p in reversed(heads.get(key, [])[-64:]):
                d = i - p
                if d > 4096: break
                l = 3
                while l < 130 and i + l < n and data[p + l] == data[i + l]: l += 1
                if l > best_l: best_l, best_d = l, d
                if l == 130: break
        # run of one byte value: also a copy (distance 1) once a literal exists
        if best_l >= 3:
            flush(); out.append(0x80 | (best_l - 3)); out += bytes([best_d & 255, best_d >> 8])
            for k in range(best_l):
                if i + k + 3 <= n: heads.setdefault(bytes(data[i + k:i + k + 3]), []).append(i + k)
            i += best_l
        else:
            if i + 3 <= n: heads.setdefault(bytes(data[i:i + 3]), []).append(i)
            lit.append(data[i]); i += 1
    flush()
    return bytes(out)

def unpack(src, n=4096):
    out = bytearray(); i = 0
    while len(out) < n:
        t = src[i]; i += 1
        if t < 128:
            out += src[i:i + t + 1]; i += t + 1
        else:
            d = src[i] | src[i + 1] << 8; i += 2
            for _ in range((t & 127) + 3): out.append(out[-d])
    return bytes(out)
