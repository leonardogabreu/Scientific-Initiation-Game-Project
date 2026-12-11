# -*- coding: utf-8 -*-
"""Entra gravação crua das letras, sai estímulo ligado no jogo.

    1. grave um arquivo por letra em Tools/audio/gravacoes/  (p.wav, q.wav, t.wav, ...)
    2. cd Tools/audio && python3 letras.py      (--status mostra o que falta)
    3. abra o Unity

Normaliza na mesma convenção das oito que já existiam, escreve o AudioWord com guid próprio
(então não precisa arrastar nada no Editor) e põe a letra em `sessionWords` da cena de escuta,
tirando ela de `distractorLetters` — estar nos dois lugares a tornaria alvo e competidor da
mesma rodada.

Não toca em letra que já tem áudio, a menos que receba --force.
"""
import sys, os, re, io, glob, hashlib, wave, audioop, array, math, cmath
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import suave

RAIZ = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
GRAVACOES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gravacoes')
DIR_AUDIO = os.path.join(RAIZ, 'Assets/Prefabs/SFX/WordSounds/Letters')
DIR_ASSET = os.path.join(RAIZ, 'Assets/Resources/AudioWords')
CENA = os.path.join(RAIZ, 'Assets/Scenes/3-Audio_Words.unity')
GUID_AUDIOWORD = '46de5936a7209e4b882f9195e78c9756'
EXTS = ('.wav', '.aiff', '.aif', '.m4a', '.mp3', '.caf', '.flac')

guid = lambda s: hashlib.md5(('letra:' + s).encode()).hexdigest()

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


def bandas(path, cortes=(1500, 3000, 6000, 12000)):
    """Energia por banda, para comparar o brilho da gravação nova com as antigas."""
    def fft(x):
        n = len(x)
        if n == 1: return x
        p, i = fft(x[0::2]), fft(x[1::2])
        t = [cmath.exp(-2j*math.pi*k/n)*i[k] for k in range(n//2)]
        return [p[k]+t[k] for k in range(n//2)] + [p[k]-t[k] for k in range(n//2)]
    w = wave.open(path); sr = w.getframerate(); d = w.readframes(w.getnframes()); w.close()
    a = array.array('h'); a.frombytes(d)
    N = 1024; acc = [0.0]*(N//2)
    for off in range(0, max(len(a)-N, 1), N//2):
        seg = a[off:off+N]
        if len(seg) < N: break
        wd = [seg[i]*(0.5-0.5*math.cos(2*math.pi*i/(N-1))) for i in range(N)]
        for k, v in enumerate(fft([complex(x) for x in wd])[:N//2]): acc[k] += abs(v)**2
    tot = sum(acc) or 1.0
    out, ant = [], 0
    for c in cortes:
        out.append(100.0*sum(acc[int(ant*N/sr):int(c*N/sr)])/tot); ant = c
    return out


def existentes():
    return {os.path.basename(p)[0].lower()
            for p in glob.glob(os.path.join(DIR_AUDIO, '*')) if p.lower().endswith(EXTS)}


def entradas():
    achados = {}
    for p in sorted(glob.glob(os.path.join(GRAVACOES, '*'))):
        if not p.lower().endswith(EXTS): continue
        nome = os.path.splitext(os.path.basename(p))[0].strip().lower()
        if len(nome) != 1 or not nome.isalpha():
            print('  ignorado (nome precisa ser a letra): %s' % os.path.basename(p)); continue
        achados[nome] = p
    return achados


def ligar_na_cena(letras_novas):
    s = io.open(CENA, encoding='utf-8').read()
    bloco = re.search(r'(  sessionWords:\n(?:  - \{fileID: 11400000, guid: [0-9a-f]{32}, type: 2\}\n)+)', s).group(1)
    faltando = [l for l in letras_novas
                if ('guid: %s,' % guid('asset:' + l)) not in bloco]   # idempotente
    novo = bloco + ''.join('  - {fileID: 11400000, guid: %s, type: 2}\n' % guid('asset:' + l)
                           for l in faltando)
    s = s.replace(bloco, novo)
    dl = re.search(r'  distractorLetters: (.*)\n', s)
    restantes = ''.join(c for c in dl.group(1).strip().upper() if c not in {l.upper() for l in letras_novas})
    s = s.replace(dl.group(0), '  distractorLetters: %s\n' % restantes)
    io.open(CENA, 'w', encoding='utf-8').write(s)
    return restantes


# Ordem de gravacao, do doc: grupo 1 (ja estao no jogo como competidor mudo),
# grupo 2 (fecham as familias de nome), grupo 3 (irregulares).
GRUPOS = [
    ('1 - ja estao no jogo', [('t', 'tê'), ('q', 'quê'), ('v', 'vê'),
                              ('p', 'pê'), ('z', 'zê'), ('l', 'éle')]),
    ('2 - fecham as familias', [('g', 'gê'), ('f', 'éfe'), ('m', 'éme'),
                                ('n', 'éne'), ('r', 'érre'), ('s', 'éssi')]),
    ('3 - irregulares', [('x', 'xis'), ('j', 'jota'), ('h', 'agá'),
                         ('k', 'cá'), ('w', 'dáblio'), ('y', 'ípsilon')]),
]


def status():
    ja = existentes()
    falta_total = 0
    for titulo, letras in GRUPOS:
        feitas = [l for l, _ in letras if l in ja]
        print('grupo %s  (%d/%d)' % (titulo, len(feitas), len(letras)))
        for l, fala in letras:
            marca = 'ok  ' if l in ja else '    '
            if l not in ja: falta_total += 1
            print('  [%s] %s.wav   %s' % ('x' if l in ja else ' ', l, fala))
        print()
    print('faltam %d de 18.  Grave em %s' % (falta_total, GRAVACOES))


def sintetizar(quais=None, forcar=False):
    """Gera as letras que faltam com a MESMA voz do banco de sílabas (Luciana).

    AVISO, e está aqui porque some fácil: as oito letras que já existem são GRAVAÇÃO
    HUMANA. Misturar sintético com humano na mesma fase faz o timbre virar dica — a
    criança pode resolver `D|T` por reconhecer a voz, sem discriminar fonologia. Quem
    quiser a fase internamente consistente usa `--todas`, que refaz as 26 numa voz só
    (ao custo de perder a continuidade com o dado já coletado na voz humana).
    """
    ja = existentes()
    fila = [(l, fala) for _, letras in GRUPOS for l, fala in letras
            if (quais is None or l in quais) and (forcar or l not in ja)]
    if not fila:
        print('nada a sintetizar'); return []

    print('%-5s %-9s %6s %6s %6s' % ('letra', 'falado', 'fala', 'pico', 'rms'))
    feitas, hashes = [], {}
    for l, fala in fila:
        destino = os.path.join(DIR_AUDIO, '%s.wav' % l)
        m = suave.gerar(l, destino, texto=fala)
        h = hashlib.md5(io.open(destino, 'rb').read()).hexdigest()
        if h in hashes:
            print('%-5s COLIDIU com %s — a voz pronunciou igual' % (l, hashes[h]))
        hashes[h] = l
        g_audio, g_asset = guid('audio:' + l), guid('asset:' + l)
        io.open(destino + '.meta', 'w').write(META_AUDIO % g_audio)
        io.open(os.path.join(DIR_ASSET, '%s.asset' % l), 'w').write(
            ASSET % (GUID_AUDIOWORD, l, l, g_audio))
        io.open(os.path.join(DIR_ASSET, '%s.asset.meta' % l), 'w').write(META_ASSET % g_asset)
        feitas.append(l)
        print('%-5s %-9s %6.3f %6d %6d' % (l, fala, m['fala'], m['pico'], m['rms']))
    return feitas


def main():
    if '--status' in sys.argv:
        status(); return

    if '--sintetizar' in sys.argv:
        feitas = sintetizar(forcar='--force' in sys.argv)
        if feitas:
            restantes = ligar_na_cena(feitas)
            print()
            print('ligadas como ALVO: %s' % ' '.join(x.upper() for x in feitas))
            print('distractorLetters restantes: %s' % (restantes or '(nenhum)'))
        return

    forcar = '--force' in sys.argv
    os.makedirs(GRAVACOES, exist_ok=True)
    achados = entradas()
    if not achados:
        print('Nada em %s' % GRAVACOES); return
    ja = existentes()
    fila = [l for l in sorted(achados) if forcar or l not in ja]
    pulados = [l for l in sorted(achados) if l in ja and not forcar]
    if pulados: print('ja tinham audio, pulados (use --force): %s' % ' '.join(pulados))
    if not fila: return

    ref = [p for p in glob.glob(os.path.join(DIR_AUDIO, '*.mp3'))]
    print()
    print('%-5s %6s %6s %6s   %s' % ('letra', 'fala', 'pico', 'rms', '0-1,5k 1,5-3k  3-6k 6-12k'))
    for l in fila:
        destino = os.path.join(DIR_AUDIO, '%s.wav' % l)
        try:
            m = suave.normalizar(achados[l], destino)
        except Exception as e:
            print('%-5s ERRO: %s' % (l, e)); continue
        g_audio, g_asset = guid('audio:' + l), guid('asset:' + l)
        io.open(destino + '.meta', 'w').write(META_AUDIO % g_audio)
        io.open(os.path.join(DIR_ASSET, '%s.asset' % l), 'w').write(
            ASSET % (GUID_AUDIOWORD, l, l, g_audio))
        io.open(os.path.join(DIR_ASSET, '%s.asset.meta' % l), 'w').write(META_ASSET % g_asset)
        b = bandas(destino)
        print('%-5s %6.3f %6d %6d   %s' % (l, m['fala'], m['pico'], m['rms'],
                                           ' '.join('%5.1f%%' % v for v in b)))

    feitas = [l for l in fila if os.path.exists(os.path.join(DIR_AUDIO, '%s.wav' % l))]
    if feitas:
        restantes = ligar_na_cena(feitas)
        print()
        print('ligadas na cena 3-Audio_Words: %s' % ' '.join(x.upper() for x in feitas))
        print('distractorLetters restantes  : %s' % (restantes or '(nenhum)'))
    print()
    print('REFERENCIA das 8 antigas (mp3 48 kbps): 90.7%  7.9%  0.8%  0.7%')
    print('Se as novas tiverem MUITO mais energia acima de 3 kHz, elas vao soar mais nitidas')
    print('que as antigas, e nitidez vira dica. Me mostre esta tabela que eu avalio.')


if __name__ == '__main__':
    main()
