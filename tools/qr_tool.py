import io
from PIL import Image

# Standard ISO/IEC 18004 Byte-mode QR Code generator (Versions 1..9, EC Level L)
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen_poly(degree):
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        root = _EXP[i]
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, root)
        poly = nxt
    return poly


def _rs_encode(data_cw, ec_len):
    gen = _rs_gen_poly(ec_len)
    res = list(data_cw) + [0] * ec_len
    for i in range(len(data_cw)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data_cw):]


# Version table (EC Level L): version -> (size, data_cw, ec_cw_per_block, num_blocks, align_coords)
_VERSIONS = {
    1: (21, 19, 7, 1, []),
    2: (25, 34, 10, 1, [6, 18]),
    3: (29, 55, 15, 1, [6, 22]),
    4: (33, 80, 20, 1, [6, 26]),
    5: (37, 108, 26, 1, [6, 30]),
    6: (41, 136, 18, 2, [6, 34]),
    7: (45, 156, 20, 2, [6, 22, 38]),
    8: (49, 194, 24, 2, [6, 24, 42]),
    9: (53, 232, 30, 2, [6, 26, 46]),
}


def _choose_version(byte_len):
    for ver, (_, cap, _, _, _) in sorted(_VERSIONS.items()):
        header_bits = 4 + (8 if ver <= 9 else 16)
        if header_bits + byte_len * 8 <= cap * 8:
            return ver
    return 9


def _encode_codewords(payload_bytes, ver):
    _, total_data_cw, ec_per_block, num_blocks, _ = _VERSIONS[ver]
    max_bytes = (total_data_cw * 8 - 12) // 8
    data = payload_bytes[:max_bytes]

    bits = []
    # Mode 0100 (Byte)
    bits.extend([0, 1, 0, 0])
    # 8-bit character count (versions 1..9)
    for b in range(7, -1, -1):
        bits.append((len(data) >> b) & 1)
    for byte in data:
        for b in range(7, -1, -1):
            bits.append((byte >> b) & 1)

    max_bits = total_data_cw * 8
    for _ in range(min(4, max_bits - len(bits))):
        bits.append(0)
    while len(bits) % 8 != 0:
        bits.append(0)

    cw = []
    for i in range(0, len(bits), 8):
        val = 0
        for j in range(8):
            val = (val << 1) | bits[i + j]
        cw.append(val)

    pad_bytes = [0xEC, 0x11]
    idx = 0
    while len(cw) < total_data_cw:
        cw.append(pad_bytes[idx % 2])
        idx += 1

    block_size = total_data_cw // num_blocks
    rem = total_data_cw % num_blocks
    data_blocks = []
    ec_blocks = []
    pos = 0
    for b in range(num_blocks):
        sz = block_size + (1 if b >= num_blocks - rem else 0)
        blk = cw[pos:pos + sz]
        pos += sz
        data_blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, ec_per_block))

    final_cw = []
    max_d = max(len(b) for b in data_blocks)
    for i in range(max_d):
        for blk in data_blocks:
            if i < len(blk):
                final_cw.append(blk[i])
    for i in range(ec_per_block):
        for blk in ec_blocks:
            final_cw.append(blk[i])

    out_bits = []
    for byte in final_cw:
        for b in range(7, -1, -1):
            out_bits.append((byte >> b) & 1)
    return out_bits


def _build_matrix(ver, out_bits):
    size, _, _, _, align = _VERSIONS[ver]
    grid = [[None] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_mod(r, c, val, res=True):
        grid[r][c] = 1 if val else 0
        if res:
            reserved[r][c] = True

    def add_finder(r0, c0):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < size and 0 <= c < size:
                    if 0 <= dr <= 6 and 0 <= dc <= 6:
                        dark = (
                            dr in (0, 6)
                            or dc in (0, 6)
                            or (2 <= dr <= 4 and 2 <= dc <= 4)
                        )
                        set_mod(r, c, dark)
                    else:
                        set_mod(r, c, False)

    add_finder(0, 0)
    add_finder(0, size - 7)
    add_finder(size - 7, 0)

    # Alignment patterns
    for ar in align:
        for ac in align:
            if reserved[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    set_mod(ar + dr, ac + dc, dark)

    # Timing patterns
    for i in range(8, size - 8):
        dark = (i % 2) == 0
        if not reserved[6][i]:
            set_mod(6, i, dark)
        if not reserved[i][6]:
            set_mod(i, 6, dark)

    # Dark module & reserve format info areas
    set_mod(size - 8, 8, True)
    for i in range(9):
        if not reserved[8][i]:
            reserved[8][i] = True
            grid[8][i] = 0
        if not reserved[i][8]:
            reserved[i][8] = True
            grid[i][8] = 0
    for i in range(8):
        reserved[8][size - 1 - i] = True
        grid[8][size - 1 - i] = 0
        reserved[size - 1 - i][8] = True
        grid[size - 1 - i][8] = 0

    # Reserve version info for ver >= 7
    if ver >= 7:
        for i in range(6):
            for j in range(3):
                reserved[i][size - 11 + j] = True
                grid[i][size - 11 + j] = 0
                reserved[size - 11 + j][i] = True
                grid[size - 11 + j][i] = 0

    # Place data bits (zigzag)
    bit_idx = 0
    up = True
    c = size - 1
    while c > 0:
        if c == 6:
            c -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for dc in (0, -1):
                col = c + dc
                if not reserved[r][col]:
                    val = out_bits[bit_idx] if bit_idx < len(out_bits) else 0
                    grid[r][col] = val
                    bit_idx += 1
        up = not up
        c -= 2

    # Apply mask 0 ((r + c) % 2 == 0) + format info for EC L (01), mask 0 (000) -> 0x77C4
    mask_bits = [int(b) for b in format(0x77C4, "015b")]
    for r in range(size):
        for c in range(size):
            if not reserved[r][c] and ((r + c) % 2 == 0):
                grid[r][c] ^= 1

    # Write format information
    coords1 = [(8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8), (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8)]
    coords2 = [(size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8), (size - 5, 8), (size - 6, 8), (size - 7, 8), (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5), (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1)]
    for i, (r, c) in enumerate(coords1):
        grid[r][c] = mask_bits[i]
    for i, (r, c) in enumerate(coords2):
        grid[r][c] = mask_bits[i]

    if ver >= 7:
        v_bits = ver << 12
        g = 0x1F25
        for i in range(17, 11, -1):
            if v_bits & (1 << i):
                v_bits ^= g << (i - 12)
        ver_info = (ver << 12) | v_bits
        for i in range(18):
            bit = (ver_info >> i) & 1
            r = i // 3
            c = size - 11 + (i % 3)
            grid[r][c] = bit
            grid[c][r] = bit

    return grid


def generate_qr_png_bytes(payload_text, box_size=6, border=4):
    """Generate a real QR code PNG byte string for the given payload text."""
    raw_bytes = str(payload_text or "TATHVA").encode("utf-8")
    ver = _choose_version(len(raw_bytes))
    bits = _encode_codewords(raw_bytes, ver)
    matrix = _build_matrix(ver, bits)

    n = len(matrix)
    img_px = (n + border * 2) * box_size
    img = Image.new("RGB", (img_px, img_px), (255, 253, 249))  # Warm Ivory background
    pixels = img.load()
    wine = (109, 23, 72)  # Royal Wine modules (high contrast against ivory)

    for r in range(n):
        for c in range(n):
            if matrix[r][c]:
                y0 = (r + border) * box_size
                x0 = (c + border) * box_size
                for dy in range(box_size):
                    for dx in range(box_size):
                        pixels[x0 + dx, y0 + dy] = wine

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
