"""Gera o banco de silabas ja ligado: wav + .meta com guid proprio + AudioWord + .meta.

Escrever o guid eu mesmo evita o passo manual no Editor: o Unity respeita o guid do
.meta que ja existe, entao o AudioWord pode apontar para o clip antes do primeiro
import. Guid deterministico (md5 do nome), para rodar de novo nao duplicar asset.
"""
import os, sys, hashlib, wave, audioop, array
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from suave import gerar, SR

RAIZ = '/Users/matheusprandini/Github/Scientific-Initiation-Game-Project'
DIR_AUDIO = RAIZ + '/Assets/Prefabs/SFX/WordSounds/Syllables'
DIR_ASSET = RAIZ + '/Assets/Resources/AudioWords/Syllables'
GUID_AUDIOWORD = '46de5936a7209e4b882f9195e78c9756'   # script AudioWord

CONSOANTES = 'bdptmnflv'   # som consistente; fora C G S X R H, que mudam com a posicao
VOGAIS = 'aeiou'

def guid(semente):
    return hashlib.md5(('silaba:' + semente).encode()).hexdigest()

META_PASTA = """fileFormatVersion: 2
guid: %s
folderAsset: yes
DefaultImporter:
  externalObjects: {}
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""

# mesmos ajustes de import das oito humanas, para o Unity tratar igual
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

def main():
    import hashlib as _h, collections
    for d, semente in ((DIR_AUDIO, 'pasta-audio'), (DIR_ASSET, 'pasta-asset')):
        os.makedirs(d, exist_ok=True)
        with open(d + '.meta', 'w') as f:
            f.write(META_PASTA % guid(semente))

    silabas = [c + v for c in CONSOANTES for v in VOGAIS]

    # 1a passada: texto normal
    medidas = {s: gerar(s, '%s/%s.wav' % (DIR_AUDIO, s)) for s in silabas}

    # 2a passada: as que sairam identicas a outra sao palavras do portugues e
    # levaram elevacao da vogal final atona. Refaz SO essas com a tonica forcada.
    def hashes():
        h = collections.defaultdict(list)
        for s in silabas:
            h[_h.md5(open('%s/%s.wav' % (DIR_AUDIO, s), 'rb').read()).hexdigest()].append(s)
        return h
    colididas = sorted({s for g in hashes().values() if len(g) > 1 for s in g})
    refeitas = []
    for s in colididas:
        antes = _h.md5(open('%s/%s.wav' % (DIR_AUDIO, s), 'rb').read()).hexdigest()
        m = gerar(s, '%s/%s.wav' % (DIR_AUDIO, s), forcar=True)
        depois = _h.md5(open('%s/%s.wav' % (DIR_AUDIO, s), 'rb').read()).hexdigest()
        if depois != antes:
            medidas[s] = m; refeitas.append(s)
        else:
            gerar(s, '%s/%s.wav' % (DIR_AUDIO, s))   # a tonica nao mudou nada: volta ao normal

    # metas e AudioWord, com o guid que eu mesmo escrevo
    for s in silabas:
        g_audio, g_asset = guid('audio:' + s), guid('asset:' + s)
        with open('%s/%s.wav.meta' % (DIR_AUDIO, s), 'w') as f:
            f.write(META_AUDIO % g_audio)
        with open('%s/%s.asset' % (DIR_ASSET, s), 'w') as f:
            f.write(ASSET % (GUID_AUDIOWORD, s, s, g_audio))
        with open('%s/%s.asset.meta' % (DIR_ASSET, s), 'w') as f:
            f.write(META_ASSET % g_asset)

    restantes = {k: v for k, v in hashes().items() if len(v) > 1}
    print('colidiram no texto normal: %s' % (' '.join(colididas) or 'nenhuma'))
    print('refeitas com tonica:       %s' % (' '.join(refeitas) or 'nenhuma'))
    print('ainda identicas:           %s' % (restantes or 'nenhuma'))
    print()
    print('%-5s %-7s %6s %6s %6s' % ('sil', 'falado', 'fala', 'pico', 'rms'))
    for s in silabas:
        m = medidas[s]
        print('%-5s %-7s %6.3f %6d %6d' % (s, m['falado'], m['fala'], m['pico'], m['rms']))
    return medidas

if __name__ == '__main__':
    main()
