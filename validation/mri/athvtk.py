"""Minimal reader for Athena++ (rectilinear) and AthenaK (structured points) legacy VTK.

Big-endian float32 cell data.  Returns (time, [x_edges, y_edges, z_edges], fields)
with fields shaped (nz, ny, nx).  AthenaK 'dens'/'eint' are aliased to 'rho' and
'press' (press = (gamma-1) eint, gamma = 5/3) so both codes share the flux tools.
"""
import numpy as np, re
GAMMA = 5.0 / 3.0
def read(path):
    raw = open(path, 'rb').read()
    pos = 0
    def line():
        nonlocal pos
        e = raw.index(b'\n', pos); s = raw[pos:e].decode('latin1'); pos = e + 1; return s
    hdr = [line() for _ in range(4)]
    t = float(re.search(r'time=\s*([0-9.eE+-]+)', hdr[1]).group(1))
    dims = list(map(int, line().split()[1:]))
    coords = []
    if 'STRUCTURED_POINTS' in hdr[3]:
        origin = list(map(float, line().split()[1:])); spacing = list(map(float, line().split()[1:]))
        coords = [origin[a] + spacing[a] * np.arange(dims[a]) for a in range(3)]
    else:
        for _ in range(3):
            n = int(line().split()[1]); coords.append(np.frombuffer(raw, '>f4', n, pos).astype(float)); pos += 4*n
            while raw[pos:pos+1] == b'\n': pos += 1
    nx, ny, nz = [d-1 for d in dims]; ncell = nx*ny*nz
    fields = {}
    while pos < len(raw):
        s = line().strip()
        if not s: continue
        tok = s.split()
        if tok[0] == 'CELL_DATA': continue
        if tok[0] == 'SCALARS':
            line()
            a = np.frombuffer(raw, '>f4', ncell, pos).reshape(nz, ny, nx); pos += 4*ncell
            fields[tok[1]] = a.astype(np.float64)
        elif tok[0] == 'VECTORS':
            a = np.frombuffer(raw, '>f4', 3*ncell, pos).reshape(nz, ny, nx, 3); pos += 12*ncell
            fields[tok[1]] = a.astype(np.float64)
    if 'dens' in fields and 'rho' not in fields: fields['rho'] = fields['dens']
    if 'eint' in fields and 'press' not in fields: fields['press'] = (GAMMA - 1.0) * fields['eint']
    return t, coords, fields
