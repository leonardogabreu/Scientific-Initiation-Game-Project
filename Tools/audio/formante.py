# -*- coding: utf-8 -*-
"""F1/F2 por LPC, em Python puro (sem numpy).

Centroide espectral nao serve para julgar /i/ contra /e/: na janela 800-3000 Hz
cabem F2 e F3, e a media dos dois mistura as duas vogais. Aqui: decima para 8 kHz
(audioop.ratecv ja filtra), Levinson-Durbin de ordem 10, raizes do polinomio por
Durand-Kerner, e cada raiz perto do circulo unitario vira um formante.
"""
import wave, audioop, array, math, cmath

def _lpc(x, ordem):
    n = len(x)
    r = [sum(x[i]*x[i+k] for i in range(n-k)) for k in range(ordem+1)]
    if r[0] == 0: return None
    a = [0.0]*(ordem+1); a[0] = 1.0; e = r[0]
    for i in range(1, ordem+1):
        acc = r[i] + sum(a[j]*r[i-j] for j in range(1, i))
        k = -acc/e
        novo = a[:]
        for j in range(1, i): novo[j] = a[j] + k*a[i-j]
        novo[i] = k; a = novo
        e *= (1 - k*k)
        if e <= 0: return None
    return a

def _raizes(a):
    """Durand-Kerner no polinomio 1 + a1 z^-1 + ... -> coeficientes em z."""
    c = [complex(v) for v in a]
    n = len(c)-1
    z = [(0.4+0.9j)**k for k in range(n)]
    for _ in range(300):
        novo = []
        for i in range(n):
            num = sum(c[k]*z[i]**(n-k) for k in range(n+1))
            den = 1.0+0j
            for j in range(n):
                if j != i: den *= (z[i]-z[j])
            novo.append(z[i] - num/(c[0]*den) if den != 0 else z[i])
        if max(abs(a-b) for a, b in zip(novo, z)) < 1e-12: z = novo; break
        z = novo
    return z

def formantes(path, sr_alvo=8000, ordem=10):
    w = wave.open(path); sr = w.getframerate(); d = w.readframes(w.getnframes()); w.close()
    win = int(sr*0.01); n = len(d)//2
    lvl = [audioop.rms(d[i*2:(i+win)*2], 2) for i in range(0, n-win, win)]
    thr = max(lvl)*0.08
    on = next(i for i, v in enumerate(lvl) if v > thr)
    off = len(lvl)-1-next(i for i, v in enumerate(reversed(lvl)) if v > thr)
    ini, fim = on*win, (off+1)*win
    nuc = d[int(ini+(fim-ini)*0.40)*2:int(ini+(fim-ini)*0.85)*2]   # vogal estavel

    nuc, _ = audioop.ratecv(nuc, 2, 1, sr, sr_alvo, None)
    a = array.array('h'); a.frombytes(nuc)
    x = [float(v) for v in a]
    if len(x) < ordem*3: return None
    x = [x[i] - 0.97*x[i-1] for i in range(1, len(x))]             # pre-enfase
    x = [x[i]*(0.54-0.46*math.cos(2*math.pi*i/(len(x)-1))) for i in range(len(x))]

    coef = _lpc(x, ordem)
    if coef is None: return None
    fs = []
    for z in _raizes(coef):
        if z.imag <= 0: continue
        f = abs(cmath.phase(z))*sr_alvo/(2*math.pi)
        bw = -math.log(abs(z))*sr_alvo/math.pi if abs(z) < 1 else 0
        if 180 < f < 3600 and bw < 700: fs.append(f)
    fs.sort()
    return fs[:3] if fs else None
