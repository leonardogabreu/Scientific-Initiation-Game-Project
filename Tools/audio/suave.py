# -*- coding: utf-8 -*-
"""Põe um estímulo auditivo na convenção medida das oito gravações humanas.

Serve para os dois bancos: `banco.py` gera sílabas sintéticas, `letras.py` normaliza
gravação humana. O pipeline é o MESMO de propósito — se divergir, os dois bancos deixam
de ser comparáveis dentro de si.

A convenção não foi escolhida, foi medida nas oito gravações que já existiam:
1,872 s totais, ~0,18 s de silêncio na frente, RMS da fala em 5600, pico abaixo de 23192.

VOZ (só para o sintético): Luciana. É a única das dez vozes pt_BR do macOS que reproduz a
ordem de F2 do português (i > e > a > o > u). As outras põem /i/ cerca de 1000 Hz ABAIXO
de /e/, o que faz BI soar como BO — a voz criaria a confusão que o item mede.
"""
import subprocess, wave, audioop, array, math, os, tempfile

SR, TOTAL, LEAD = 24000, 1.872, 0.180
RMS_ALVO = 5600                      # média da fala das oito humanas
PICO_MAX, RMS_MIN = 23192, 4940      # extremos das oito humanas
FADE_IN, FADE_OUT = 0.008, 0.025     # o corte seco deixava a última amostra em -950: clique
VOZ, VEL = 'Luciana', 120

# Só para o sintético: sem isto, as sílabas que são palavras do português (de, do, te, me,
# no, lo) levam a elevação da vogal final átona -- "de" sai [di] -- e saem byte a byte
# IDÊNTICAS a di/du. O `banco.py` detecta a colisão por hash e só então liga isto.
TONICA = {'a': 'a', 'e': 'ê', 'i': 'i', 'o': 'ô', 'u': 'u'}


def texto_falado(silaba, forcar=False):
    """O que vai para o sintetizador, não o que vai para a caixa."""
    if not forcar:
        return silaba.lower()
    return ''.join(TONICA.get(ch, ch) for ch in silaba.lower())


def para_wav24(origem, destino):
    """Qualquer formato que o CoreAudio leia -> wav mono 24 kHz."""
    subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16@%d' % SR, '-c', '1', origem, destino],
                   check=True, capture_output=True)


def _limitador(b, teto):
    """Compressão suave no joelho: cortar no teto por ganho derrubaria o RMS da fala
    abaixo do piso das humanas em estímulos de pico alto."""
    a = array.array('h'); a.frombytes(b)
    joelho = teto * 0.7
    for i, v in enumerate(a):
        if abs(v) > joelho:
            s = 1 if v > 0 else -1
            exc = (abs(v) - joelho) / (teto - joelho)
            a[i] = int(s * (joelho + (teto - joelho) * math.tanh(exc)))
    return a.tobytes()


def pipeline(d, limiar=0.04):
    """Recorta, tira DC, põe rampas, iguala nível e posiciona na janela de 1,872 s.

    `limiar` é a fração do pico que conta como fala. 0.04 é baixo de propósito: com 0.08 a
    soltura da oclusiva (o /p/ de "pê") ficava de fora do recorte.
    """
    win = int(SR * 0.01); n = len(d) // 2
    lvl = [audioop.rms(d[i*2:(i+win)*2], 2) for i in range(0, n - win, win)]
    if not lvl or max(lvl) == 0:
        raise ValueError('áudio silencioso')
    thr = max(lvl) * limiar
    on = next(i for i, v in enumerate(lvl) if v > thr)
    off = len(lvl) - 1 - next(i for i, v in enumerate(reversed(lvl)) if v > thr)
    a = array.array('h'); a.frombytes(d[on*win*2:(off+1)*win*2])

    dc = sum(a) / len(a)                                   # DC vira baque na entrada
    a = array.array('h', [max(-32768, min(32767, int(v - dc))) for v in a])

    for ponta, dur in ((0, FADE_IN), (1, FADE_OUT)):       # rampas de meio-cosseno
        m = int(SR * dur)
        for i in range(min(m, len(a))):
            g = 0.5 - 0.5 * math.cos(math.pi * i / m)
            j = i if ponta == 0 else len(a) - 1 - i
            a[j] = int(a[j] * g)

    b = audioop.mul(a.tobytes(), 2, RMS_ALVO / max(audioop.rms(a.tobytes(), 2), 1))
    if audioop.max(b, 2) > PICO_MAX:
        b = _limitador(b, PICO_MAX)
        b = audioop.mul(b, 2, RMS_ALVO / max(audioop.rms(b, 2), 1))
        if audioop.max(b, 2) > PICO_MAX:
            b = audioop.mul(b, 2, PICO_MAX / audioop.max(b, 2))

    saida = b'\x00\x00' * int(SR * LEAD) + b
    saida = saida[:int(SR*TOTAL)*2].ljust(int(SR*TOTAL)*2, b'\x00')
    return saida, dict(fala=len(b)/2/SR, pico=audioop.max(saida, 2), rms=audioop.rms(b, 2))


def escrever(saida, destino):
    o = wave.open(destino, 'wb'); o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR)
    o.writeframes(saida); o.close()


def normalizar(origem, destino, limiar=0.04):
    """Gravação humana (qualquer formato) -> estímulo na convenção."""
    tmp = tempfile.mktemp(suffix='.wav')
    try:
        para_wav24(origem, tmp)
        w = wave.open(tmp); d = w.readframes(w.getnframes()); w.close()
    finally:
        if os.path.exists(tmp): os.remove(tmp)
    saida, info = pipeline(d, limiar)
    escrever(saida, destino)
    return info


def gerar(silaba, destino, voz=VOZ, vel=VEL, texto=None, forcar=False):
    """Sintetiza e normaliza no mesmo pipeline."""
    fala = texto if texto is not None else texto_falado(silaba, forcar)
    aiff = tempfile.mktemp(suffix='.aiff')
    try:
        subprocess.run(['say', '-v', voz, '-r', str(vel), '-o', aiff, fala],
                       check=True, capture_output=True)
        info = normalizar(aiff, destino)
    finally:
        if os.path.exists(aiff): os.remove(aiff)
    info['falado'] = fala
    return info
