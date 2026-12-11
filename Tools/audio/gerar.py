# -*- coding: utf-8 -*-
"""Gera os estímulos de áudio das fases de escuta, em qualquer sistema operacional.

Voz neural (edge-tts) e a mesma convenção de duração e volume das gravações antigas, para os
bancos continuarem comparáveis. Substituiu os scripts do macOS (`banco.py`, `letras.py`,
`suave.py`, `formante.py`), que dependiam do `say`, do `afconvert` e do `audioop`.

    pip install -r requirements.txt          (edge-tts; imageio-ffmpeg se não tiver ffmpeg)

    python gerar.py silabas ba bo            # refaz essas, com a voz escolhida para cada uma
    python gerar.py silabas --todos          # refaz o banco inteiro
    python gerar.py letras t --voz pt-BR-AntonioNeural --vel -15%
    python gerar.py silabas ba --candidatos  # todas as VOZES em Alternativas~/ + ouvir.html
    python gerar.py silabas --todos --medir  # não gera nada: confere o que está no jogo
    python gerar.py letras t --de t.m4a      # gravação humana em vez de síntese
    python gerar.py letras k --ligar         # e põe a letra como alvo na cena da fase

O arquivo é sempre reescrito com o MESMO nome e a mesma extensão do que já existe, e o `.meta`
não é tocado: o guid fica igual, então cena e `AudioWord` continuam apontando para ele. Item
novo ganha `.meta` e `AudioWord` com guid determinístico, então rodar de novo não duplica.
"""
import argparse, array, asyncio, cmath, glob, hashlib, html, io, math, os, re, shutil, subprocess, sys, tempfile, wave

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, '..', '..'))
SONS = os.path.join(RAIZ, 'Assets', 'Prefabs', 'SFX', 'WordSounds')
ASSETS = os.path.join(RAIZ, 'Assets', 'Resources', 'AudioWords')
CENAS = os.path.join(RAIZ, 'Assets', 'Scenes')
GUID_AUDIOWORD = '46de5936a7209e4b882f9195e78c9756'   # script AudioWord

# Convenção medida nas oito gravações antigas (ver README): não mexer sem refazer o banco todo.
SR, TOTAL, LEAD = 24000, 1.872, 0.180
RMS_ALVO, PICO_MAX = 5600, 23192
FADE_IN, FADE_OUT = 0.008, 0.025      # o corte seco deixava a última amostra em -950: clique
# A soltura de /p/ e /t/ da voz neural tem só 4-10% da energia da vogal. Recortando colado
# nela, a rampa de entrada caía em cima e o "Pú" virava "Ú". A margem põe a rampa no silêncio.
MARGEM = 0.030

FRANCISCA, ANTONIO = 'pt-BR-FranciscaNeural', 'pt-BR-AntonioNeural'
VEL = '-25%'
VOZES = [FRANCISCA, 'pt-BR-ThalitaMultilingualNeural', ANTONIO]   # as do --candidatos

# Cada banco: pasta do som, pasta do AudioWord, cena onde vira alvo, semente do guid.
BANCOS = {
    'silabas': dict(som='Syllables', asset='Syllables', cena='6-Audio_Syllables.unity',
                    semente='silaba:'),
    'letras': dict(som='Letters', asset='', cena='3-Audio_Words.unity', semente='letra:'),
}

# Sílaba com a vogal ABERTA e acentuada, como a fase de letras já fala o E ("É.") e o O
# ("Ó."). O acento faz duas coisas: força a tônica (sem ele, "de" e "te" saíam [di] e [ti])
# e escolhe o timbre (sem ele, "bo" podia sair [bu], "me" sair [mi]). O ponto final dá a
# entonação de palavra isolada, em vez de leitura de lista.
CONSOANTES = 'bdptmnflv'   # som estável; fora C G S X R H, que mudam com a vogal
FALA_VOGAL = {'a': 'á', 'e': 'é', 'i': 'í', 'o': 'ó', 'u': 'ú'}

# O que está no jogo, escolhido de ouvido em 2026-12-11. Antonio por padrão, por ser o mais
# claro; Francisca onde a dele não ficou boa. Voz masculina e feminina misturadas de
# propósito: a criança ouve as duas. Formato de cada exceção: (texto, voz, velocidade).
VOZ_SILABA = ANTONIO
EXCECOES_SILABA = {s: (None, FRANCISCA, None) for s in 'be bu du te mu ni fo ve'.split()}
EXCECOES_SILABA['pu'] = ('Pú!', FRANCISCA, None)   # com ponto, as três vozes comiam o P

# Nome da letra como a professora fala. A família "efe" leva o E aberto escrito, senão a voz
# lê "esse" como o demonstrativo (/ˈesi/). Voz/velocidade só onde foi escolhido de ouvido.
# A letra A do jogo é uma voz antiga do ChatGPT, e f g h j k l m n p q r s v w x y z ainda são
# da Luciana (macOS): gerar qualquer uma delas troca a voz que a criança ouvia.
VOZ_LETRA = FRANCISCA
FALA_LETRA = {
    'a': 'Á.', 'b': 'Bê.', 'c': 'Cê.', 'd': 'Dê.', 'e': 'É.', 'f': 'Éfe.', 'g': 'Gê.',
    'h': 'Agá.', 'i': 'Í!', 'j': 'Jóta.', 'k': 'Cá.', 'l': 'Éle.', 'm': 'Éme.', 'n': 'Éne.',
    'o': 'Ó.', 'p': 'Pê.', 'q': 'Quê.', 'r': 'Érre.', 's': 'Ésse.', 't': 'Tê.', 'u': 'Ú.',
    'v': 'Vê.', 'w': 'Dáblio.', 'x': 'Xís.', 'y': 'Ípsilon.', 'z': 'Zê.',
}
EXCECOES_LETRA = {'u': (None, ANTONIO, None), 't': (None, None, '-40%')}

# Para a conferência automática de vogal: ordem de F2 do português e faixas largas de uma voz
# adulta (E e O abertos; voz feminina chega a F1 ~850 neles). Não substitui ouvir; serve para
# apontar ONDE ouvir primeiro. Calibrado em 2026-12-11: a Luciana do banco antigo falhava aqui
# em quase todo E e O (E com F1 ~315, colado no I), e é o que se ouvia na escola.
ORDEM_F2 = 'ieaou'
FAIXA = {'a': ((600, 1250), (1100, 1900)), 'e': ((450, 950), (1700, 2700)),
         'i': ((200, 500), (2000, 3300)), 'o': ((450, 950), (700, 1400)),
         'u': ((200, 550), (500, 1300))}

META_AUDIO = """fileFormatVersion: 2
guid: %s
AudioImporter:
  externalObjects: {}
  serializedVersion: 8
  defaultSettings:
    serializedVersion: 2
    loadType: 0
    sampleRateSetting: 0
    sampleRateOverride: 44100
    compressionFormat: 1
    quality: 1
    conversionMode: 0
    preloadAudioData: 0
  platformSettingOverrides: {}
  forceToMono: 0
  normalize: 1
  loadInBackground: 0
  ambisonic: 0
  3D: 1
  userData:
  assetBundleName:
  assetBundleVariant:
"""

META_ASSET = """fileFormatVersion: 2
guid: %s
NativeFormatImporter:
  externalObjects: {}
  mainObjectFileID: 11400000
  userData:
  assetBundleName:
  assetBundleVariant:
"""

ASSET = """%%YAML 1.1
%%TAG !u! tag:unity3d.com,2011:
--- !u!114 &11400000
MonoBehaviour:
  m_ObjectHideFlags: 0
  m_CorrespondingSourceObject: {fileID: 0}
  m_PrefabInstance: {fileID: 0}
  m_PrefabAsset: {fileID: 0}
  m_GameObject: {fileID: 0}
  m_Enabled: 1
  m_EditorHideFlags: 0
  m_Script: {fileID: 11500000, guid: %s, type: 3}
  m_Name: %s
  m_EditorClassIdentifier: Assembly-CSharp::AudioWord
  targetWord: %s
  audioClip: {fileID: 8300000, guid: %s, type: 3}
"""


# ---------------------------------------------------------------- itens

def itens(banco, pedidos, voz=None, vel=None):
    """[(nome, pasta, texto, voz, vel)] na ordem do banco. --voz/--vel valem sobre a tabela."""
    if banco == 'silabas':
        todos = [c + v for c in CONSOANTES for v in 'aeiou']
        fala = {s: s[0].upper() + FALA_VOGAL[s[1]] + '.' for s in todos}
        padrao, excecoes = VOZ_SILABA, EXCECOES_SILABA
    else:
        todos, fala = sorted(FALA_LETRA), FALA_LETRA
        padrao, excecoes = VOZ_LETRA, EXCECOES_LETRA
    pedidos = [p.lower() for p in pedidos] or todos
    desconhecidos = [p for p in pedidos if p not in fala]
    if desconhecidos:
        sys.exit('não conheço: %s (banco %s)' % (' '.join(desconhecidos), banco))
    pasta = os.path.join(SONS, BANCOS[banco]['som'])
    fila = []
    for p in pedidos:
        t, v, r = excecoes.get(p, (None, None, None))
        fila.append((p, pasta, t or fala[p], voz or v or padrao, vel or r or VEL))
    return fila


def destino_no_jogo(nome, pasta):
    """O arquivo que já existe (qualquer extensão), para manter nome e guid."""
    for ext in ('.wav', '.mp3', '.ogg'):
        p = os.path.join(pasta, nome + ext)
        if os.path.exists(p):
            return p
    return os.path.join(pasta, nome + '.wav')


def _guid_do_meta(caminho):
    with io.open(caminho + '.meta', encoding='utf-8') as f:
        return re.search(r'^guid: ([0-9a-f]{32})', f.read(), re.M).group(1)


def garantir_assets(caminho, banco, nome):
    """Item novo: `.meta` do som e `AudioWord` com guid no esquema do banco antigo
    (md5 de 'silaba:audio:ba', 'letra:asset:t'...), para não duplicar se rodar de novo.
    Devolve o guid do AudioWord."""
    semente = BANCOS[banco]['semente']
    if not os.path.exists(caminho + '.meta'):
        with open(caminho + '.meta', 'w') as f:
            f.write(META_AUDIO % hashlib.md5((semente + 'audio:' + nome).encode()).hexdigest())
    asset = os.path.join(ASSETS, BANCOS[banco]['asset'], nome + '.asset')
    if not os.path.exists(asset):
        with open(asset, 'w') as f:
            f.write(ASSET % (GUID_AUDIOWORD, nome, nome, _guid_do_meta(caminho)))
        with open(asset + '.meta', 'w') as f:
            f.write(META_ASSET % hashlib.md5((semente + 'asset:' + nome).encode()).hexdigest())
        print('  AudioWord novo: %s' % os.path.relpath(asset, RAIZ))
    return _guid_do_meta(asset)


def ligar_na_cena(banco, guids):
    """Põe os AudioWord em `sessionWords` da cena da fase (vira alvo). Na fase de letras
    também tira a letra de `distractorLetters`: estar nos dois a faria alvo e competidor da
    mesma rodada. Na de sílabas não: ali o distrator é letra solta, não sílaba."""
    cena = os.path.join(CENAS, BANCOS[banco]['cena'])
    s = io.open(cena, encoding='utf-8').read()
    blocos = re.findall(r'  sessionWords:\n(?:  - \{fileID: 11400000, guid: [0-9a-f]{32}, type: 2\}\n)*', s)
    if len(blocos) != 1:
        sys.exit('esperava 1 sessionWords em %s, achei %d' % (cena, len(blocos)))
    bloco = blocos[0]
    novos = [n for n, g in guids.items() if 'guid: %s,' % g not in bloco]
    s = s.replace(bloco, bloco + ''.join('  - {fileID: 11400000, guid: %s, type: 2}\n' % guids[n]
                                         for n in novos))
    if banco == 'letras':
        dl = re.search(r'  distractorLetters: (.*)\n', s)
        if dl:
            resto = ''.join(c for c in dl.group(1).strip().upper() if c.lower() not in guids)
            s = s.replace(dl.group(0), '  distractorLetters: %s\n' % resto)
    io.open(cena, 'w', encoding='utf-8', newline='\n').write(s)
    print('\n%s: %s' % (BANCOS[banco]['cena'],
                        ('agora alvo: ' + ' '.join(n.upper() for n in novos)) if novos
                        else 'todos já eram alvo'))


# ---------------------------------------------------------------- ffmpeg

def ffmpeg():
    exe = shutil.which('ffmpeg')
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit('preciso do ffmpeg: instale no sistema ou `pip install imageio-ffmpeg`')


def ler_pcm(caminho, sr=SR):
    """Qualquer formato -> amostras int16 mono."""
    r = subprocess.run([ffmpeg(), '-v', 'error', '-i', caminho, '-ac', '1', '-ar', str(sr),
                        '-f', 's16le', '-'], check=True, capture_output=True)
    a = array.array('h'); a.frombytes(r.stdout)
    if sys.byteorder == 'big':
        a.byteswap()
    return a


def escrever(a, caminho):
    """Wav direto; outra extensão (o .mp3 das letras antigas) passa pelo ffmpeg."""
    tmp = caminho if caminho.endswith('.wav') else tempfile.mktemp(suffix='.wav')
    w = wave.open(tmp, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(a.tobytes() if sys.byteorder == 'little' else _swap(a)); w.close()
    if tmp != caminho:
        try:
            subprocess.run([ffmpeg(), '-v', 'error', '-y', '-i', tmp, '-ac', '1', '-ar', str(SR),
                            '-b:a', '48k', caminho], check=True, capture_output=True)
        finally:
            os.remove(tmp)


def _swap(a):
    b = array.array('h', a); b.byteswap(); return b.tobytes()


# ---------------------------------------------------------------- normalização

def _rms(a):
    return math.sqrt(sum(v * v for v in a) / len(a)) if a else 0.0


def _ganho(a, g):
    return array.array('h', [max(-32768, min(32767, int(v * g))) for v in a])


def _limitador(a, teto):
    """Compressão suave no joelho: cortar no teto por ganho derrubaria o RMS da fala."""
    joelho = teto * 0.7
    b = array.array('h', a)
    for i, v in enumerate(b):
        if abs(v) > joelho:
            exc = (abs(v) - joelho) / (teto - joelho)
            b[i] = int((1 if v > 0 else -1) * (joelho + (teto - joelho) * math.tanh(exc)))
    return b


def normalizar(a, limiar=0.04):
    """Recorta, tira DC, põe rampas, iguala nível e posiciona na janela de 1,872 s.

    `limiar` é a fração do pico que conta como fala; baixo de propósito, senão a soltura da
    oclusiva (o /p/ de "pê") fica de fora do recorte.
    """
    win = int(SR * 0.01)
    lvl = [_rms(a[i:i + win]) for i in range(0, len(a) - win, win)]
    if not lvl or max(lvl) == 0:
        raise ValueError('áudio silencioso')
    thr = max(lvl) * limiar
    on = next(i for i, v in enumerate(lvl) if v > thr)
    off = len(lvl) - 1 - next(i for i, v in enumerate(reversed(lvl)) if v > thr)
    m = int(SR * MARGEM)
    a = a[max(0, on * win - m):(off + 1) * win + m]

    dc = sum(a) / len(a)                                     # DC vira baque na entrada
    a = array.array('h', [max(-32768, min(32767, int(v - dc))) for v in a])

    for ponta, dur in ((0, FADE_IN), (1, FADE_OUT)):         # rampas de meio-cosseno
        m = int(SR * dur)
        for i in range(min(m, len(a))):
            j = i if ponta == 0 else len(a) - 1 - i
            a[j] = int(a[j] * (0.5 - 0.5 * math.cos(math.pi * i / m)))

    b = _ganho(a, RMS_ALVO / max(_rms(a), 1))
    if max(map(abs, b)) > PICO_MAX:
        b = _limitador(b, PICO_MAX)
        b = _ganho(b, RMS_ALVO / max(_rms(b), 1))
        if max(map(abs, b)) > PICO_MAX:
            b = _ganho(b, PICO_MAX / max(map(abs, b)))

    fala = len(b) / SR
    n = int(SR * TOTAL)
    saida = (array.array('h', [0]) * int(SR * LEAD) + b)[:n]
    saida.extend([0] * (n - len(saida)))
    return saida, dict(fala=fala, pico=max(map(abs, saida)), rms=_rms(b),
                       cortada=fala > TOTAL - LEAD)


# ---------------------------------------------------------------- vogal (F1/F2 por LPC)

def _lpc(x, ordem):
    n = len(x)
    r = [sum(x[i] * x[i + k] for i in range(n - k)) for k in range(ordem + 1)]
    if r[0] == 0:
        return None
    a = [0.0] * (ordem + 1); a[0] = 1.0; e = r[0]
    for i in range(1, ordem + 1):
        k = -(r[i] + sum(a[j] * r[i - j] for j in range(1, i))) / e
        novo = a[:]
        for j in range(1, i):
            novo[j] = a[j] + k * a[i - j]
        novo[i] = k; a = novo
        e *= (1 - k * k)
        if e <= 0:
            return None
    return a


def _raizes(a):
    """Durand-Kerner no polinômio 1 + a1 z^-1 + ... (coeficientes em z)."""
    c = [complex(v) for v in a]
    n = len(c) - 1
    z = [(0.4 + 0.9j) ** k for k in range(n)]
    for _ in range(300):
        novo = []
        for i in range(n):
            num = sum(c[k] * z[i] ** (n - k) for k in range(n + 1))
            den = 1.0 + 0j
            for j in range(n):
                if j != i:
                    den *= (z[i] - z[j])
            novo.append(z[i] - num / (c[0] * den) if den != 0 else z[i])
        if max(abs(p - q) for p, q in zip(novo, z)) < 1e-12:
            return novo
        z = novo
    return z


def formantes(caminho, sr=8000, ordem=10):
    """F1 e F2 do núcleo da vogal (40% a 85% da fala): LPC de ordem 10 a 8 kHz."""
    a = ler_pcm(caminho, sr)
    win = int(sr * 0.01)
    lvl = [_rms(a[i:i + win]) for i in range(0, len(a) - win, win)]
    thr = max(lvl) * 0.08
    on = next(i for i, v in enumerate(lvl) if v > thr)
    off = len(lvl) - 1 - next(i for i, v in enumerate(reversed(lvl)) if v > thr)
    ini, fim = on * win, (off + 1) * win
    x = [float(v) for v in a[int(ini + (fim - ini) * 0.40):int(ini + (fim - ini) * 0.85)]]
    if len(x) < ordem * 3:
        return None
    x = [x[i] - 0.97 * x[i - 1] for i in range(1, len(x))]                   # pré-ênfase
    x = [v * (0.54 - 0.46 * math.cos(2 * math.pi * i / (len(x) - 1))) for i, v in enumerate(x)]
    coef = _lpc(x, ordem)
    if coef is None:
        return None
    fs = []
    for z in _raizes(coef):
        if z.imag <= 0:
            continue
        f = abs(cmath.phase(z)) * sr / (2 * math.pi)
        bw = -math.log(abs(z)) * sr / math.pi if abs(z) < 1 else 0
        if 180 < f < 3600 and bw < 700:
            fs.append(f)
    fs.sort()
    return fs[:2] if len(fs) >= 2 else None


def conferir_vogais(medidas, vozes):
    """Aponta sílaba com vogal fora da faixa e família fora da ordem de F2 (BI soando BO).
    A ordem só se compara dentro da mesma voz: a masculina tem todos os formantes mais
    graves, então BO do Antonio abaixo de BU da Francisca não diz nada."""
    avisos = []
    for s, f in medidas.items():
        if f is None:
            avisos.append('%s: não consegui medir a vogal' % s.upper()); continue
        (f1min, f1max), (f2min, f2max) = FAIXA[s[-1]]
        if not (f1min <= f[0] <= f1max and f2min <= f[1] <= f2max):
            avisos.append('%s: F1 %d F2 %d fora da faixa de /%s/' % (s.upper(), f[0], f[1], s[-1]))
    familias = {}
    for s, f in medidas.items():
        if f is not None and len(s) == 2:
            familias.setdefault((s[0], vozes[s]), {})[s[1]] = f[1]
    for (c, _), f2 in sorted(familias.items()):
        seq = [v for v in ORDEM_F2 if v in f2]
        for v1, v2 in zip(seq, seq[1:]):
            if f2[v1] <= f2[v2]:
                avisos.append('%s%s (F2 %d) não está acima de %s%s (F2 %d): podem soar iguais'
                              % (c.upper(), v1.upper(), f2[v1], c.upper(), v2.upper(), f2[v2]))
    return avisos


def relatorio_vogais(feitos, vozes, tabela=True):
    medidas = {n: formantes(c) for n, c in feitos.items()}
    if tabela:
        print('\nvogais (F1/F2 em Hz):')
        for n, f in medidas.items():
            print('  %s  %s  %s' % (n.upper(), '%4d %4d' % tuple(f) if f else 'sem medida', vozes[n]))
    avisos = conferir_vogais(medidas, vozes)
    print('\n' + ('\n'.join('  ! ' + a for a in avisos) if avisos
                  else 'nenhum alerta de vogal. Mesmo assim: ouça todas antes de levar para a escola.'))
    return avisos


# ---------------------------------------------------------------- nitidez (energia por banda)

CORTES = (1500, 3000, 6000, 12000)


def _fft(x):
    n = len(x)
    if n == 1:
        return x
    p, i = _fft(x[0::2]), _fft(x[1::2])
    t = [cmath.exp(-2j * math.pi * k / n) * i[k] for k in range(n // 2)]
    return [p[k] + t[k] for k in range(n // 2)] + [p[k] - t[k] for k in range(n // 2)]


def bandas(caminho, N=1024):
    """% da energia em 0-1,5k, 1,5-3k, 3-6k e 6-12 kHz.

    Para a fase de letras: se uma letra tem muito mais agudo que as outras (gravação limpa
    contra mp3 abafado, por exemplo), ela soa mais nítida, e a nitidez vira dica para a
    criança achar a letra sem discriminar o som. Compare com a média do banco."""
    a = ler_pcm(caminho)
    acc = [0.0] * (N // 2)
    jan = [0.5 - 0.5 * math.cos(2 * math.pi * i / (N - 1)) for i in range(N)]
    for off in range(0, len(a) - N, N // 2):
        seg = a[off:off + N]
        if max(map(abs, seg)) < 50:                       # pula o silêncio da janela
            continue
        for k, v in enumerate(_fft([complex(seg[i] * jan[i]) for i in range(N)])[:N // 2]):
            acc[k] += abs(v) ** 2
    tot = sum(acc) or 1.0
    out, ant = [], 0
    for c in CORTES:
        out.append(100.0 * sum(acc[int(ant * N / SR):int(c * N / SR)]) / tot); ant = c
    return out


def relatorio_bandas(feitos, pasta):
    """As letras geradas contra a média das que já estão no jogo."""
    resto = [p for p in glob.glob(os.path.join(pasta, '*.*'))
             if not p.endswith('.meta') and os.path.splitext(os.path.basename(p))[0] not in feitos]
    print('\nnitidez (% da energia)    0-1,5k 1,5-3k  3-6k 6-12k')
    for n, c in feitos.items():
        print('  %-22s %s' % (n.upper(), ' '.join('%5.1f%%' % v for v in bandas(c))))
    if resto:
        media = [sum(col) / len(resto) for col in zip(*(bandas(p) for p in resto))]
        print('  %-22s %s' % ('média das outras %d' % len(resto),
                              ' '.join('%5.1f%%' % v for v in media)))
        print('  muito mais energia acima de 3 kHz que a média = soa mais nítida = vira dica')


# ---------------------------------------------------------------- síntese

async def _tts(texto, voz, vel, caminho):
    import edge_tts
    for tentativa in range(3):
        try:
            await edge_tts.Communicate(texto, voz, rate=vel).save(caminho)
            return
        except Exception as e:                      # rede instável: tenta de novo
            if tentativa == 2:
                raise
            print('  %s, tentando de novo...' % e)
            await asyncio.sleep(2)


def sintetizar(texto, voz, vel):
    tmp = tempfile.mktemp(suffix='.mp3')
    try:
        asyncio.run(_tts(texto, voz, vel, tmp))
        return ler_pcm(tmp)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def gerar(fila, saida_de, origem=None):
    """Gera e normaliza cada item; devolve {nome: caminho}."""
    print('%-4s %-30s %-5s %-10s %6s %6s %6s' % ('', 'voz', 'vel', 'falado', 'fala', 'pico', 'rms'))
    feitos = {}
    for nome, pasta, texto, voz, vel in fila:
        cru = ler_pcm(origem) if origem else sintetizar(texto, voz, vel)
        a, m = normalizar(cru)
        caminho = saida_de(nome, pasta, voz)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        escrever(a, caminho)
        feitos[nome] = caminho
        print('%-4s %-30s %-5s %-10s %6.3f %6d %6d%s' % (
            nome, 'gravação' if origem else voz, '' if origem else vel, '' if origem else texto,
            m['fala'], m['pico'], m['rms'],
            '  CORTADA: fala maior que a janela' if m['cortada'] else ''))
    return feitos


def pagina(caminho, banco, nomes, vozes):
    """Uma tabela para ouvir as vozes lado a lado e escolher."""
    linhas = []
    for n in nomes:
        celulas = ''.join('<td><audio controls preload="none" src="%s/%s.wav"></audio></td>'
                          % (html.escape(v), n) for v in vozes)
        linhas.append('<tr><th>%s</th>%s</tr>' % (n.upper(), celulas))
    with open(caminho, 'w', encoding='utf-8') as f:
        f.write('<!doctype html><meta charset="utf-8"><title>Candidatas: %s</title>'
                '<style>body{font-family:sans-serif;margin:16px}th{text-align:left;padding:4px 12px}'
                'audio{height:32px}</style><h1>%s</h1><table><tr><th></th>%s</tr>%s</table>'
                % (banco, banco, ''.join('<th>%s</th>' % html.escape(v) for v in vozes),
                   ''.join(linhas)))


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('banco', choices=sorted(BANCOS))
    ap.add_argument('itens', nargs='*', help='ex.: ba bo')
    ap.add_argument('--todos', action='store_true', help='o banco inteiro (no lugar dos itens)')
    ap.add_argument('--voz', help='vale para todos os itens, sobre a tabela do script')
    ap.add_argument('--vel', help='ex.: -25%%; vale para todos os itens, sobre a tabela')
    ap.add_argument('--candidatos', action='store_true',
                    help='gera com todas as VOZES em Alternativas~/ (o Unity ignora) sem tocar no jogo')
    ap.add_argument('--medir', action='store_true', help='não gera: só mede o que já está no jogo')
    ap.add_argument('--de', metavar='ARQUIVO', help='normaliza uma gravação em vez de sintetizar')
    ap.add_argument('--ligar', action='store_true',
                    help='põe os itens como alvo (sessionWords) na cena da fase')
    args = ap.parse_args()

    if bool(args.itens) == args.todos:
        ap.error('diga quais itens, ou --todos (refazer o banco inteiro sem querer troca vozes '
                 'escolhidas de ouvido)')
    fila = itens(args.banco, args.itens, args.voz, args.vel)
    if args.de and len(fila) != 1:
        ap.error('--de vale para um item só')

    if args.candidatos:
        base = os.path.join(fila[0][1], 'Alternativas~')
        vozes = [args.voz] if args.voz else VOZES
        for v in vozes:
            print('\n== %s' % v)
            feitos = gerar([(n, p, t, v, r) for n, p, t, _, r in fila],
                           lambda n, p, voz: os.path.join(base, voz, n + '.wav'))
            if args.banco == 'silabas':
                relatorio_vogais(feitos, {n: v for n in feitos}, tabela=False)
        pagina(os.path.join(base, 'ouvir.html'), args.banco, [n for n, *_ in fila], vozes)
        print('\nouça em %s' % os.path.join(base, 'ouvir.html'))
        print('escolhida a voz, anote em EXCECOES_* aqui no script, gere no jogo e apague Alternativas~/')
        return

    if args.medir:
        feitos = {n: destino_no_jogo(n, p) for n, p, *_ in fila}
    else:
        feitos = gerar(fila, lambda n, p, voz: destino_no_jogo(n, p), origem=args.de)

    if not args.medir or args.ligar:                  # --medir sozinho não escreve nada
        guids = {n: garantir_assets(c, args.banco, n) for n, c in feitos.items()}
        if args.ligar:
            ligar_na_cena(args.banco, guids)

    if args.banco == 'silabas':
        relatorio_vogais(feitos, {n: v for n, _, _, v, _ in fila})
    else:
        relatorio_bandas(feitos, fila[0][1])


if __name__ == '__main__':
    main()
