# Geração dos bancos de áudio

Os bancos ficam versionados porque um estímulo de medida precisa de procedência: quem repetir
o estudo tem que poder reproduzir o som exato que a criança ouviu. O que está no jogo, voz por
voz, está em [docs/AUDIO_RECORDING.md](../../docs/AUDIO_RECORDING.md).

## Como usar

`gerar.py` roda em Linux, Windows e macOS. Precisa de Python 3.8+, de `edge-tts` (voz neural
da Microsoft, precisa de internet) e de `ffmpeg` (do sistema ou do pacote `imageio-ffmpeg`).

```bash
cd Tools/audio
pip install -r requirements.txt
```

| comando | o que faz |
|---|---|
| `python gerar.py silabas ba bo` | refaz essas sílabas no jogo, cada uma com a voz da tabela do script |
| `python gerar.py silabas --todos` | refaz o banco inteiro (sem `--todos` ou itens, o script recusa) |
| `python gerar.py letras t --voz pt-BR-AntonioNeural --vel -15%` | força voz/velocidade |
| `python gerar.py silabas ba --candidatos` | gera em 3 vozes em `Alternativas~/` e cria `ouvir.html` para comparar; não toca no jogo |
| `python gerar.py silabas --todos --medir` | não gera nada: confere o que está no jogo |
| `python gerar.py letras k --de gravacao.m4a` | usa uma gravação humana (qualquer formato) em vez de síntese |
| `python gerar.py letras k --ligar` | além de gerar, põe a letra como alvo na cena da fase |

Fluxo para trocar um som: `--candidatos`, ouvir, anotar a escolha em `EXCECOES_SILABA` ou
`EXCECOES_LETRA` no script (para ele reproduzir o banco depois), gerar no jogo, apagar a pasta
`Alternativas~/`. O Unity ignora pastas terminadas em `~`, mas o git não.

## O que o script garante

- **Guid estável.** O som é reescrito com o mesmo nome e a mesma extensão, e o `.meta` não é
  tocado: cena e `AudioWord` continuam ligados. Item que ainda não existe ganha `.meta` e
  `AudioWord` com guid determinístico (md5 de `letra:asset:k`, `silaba:audio:ba`...), o
  mesmo esquema do banco anterior, então rodar de novo não duplica.
- **`--ligar`.** Põe o `AudioWord` em `sessionWords` da cena (`3-Audio_Words` para letras,
  `6-Audio_Syllables` para sílabas), o que faz o item virar alvo. Na fase de letras também
  tira a letra de `distractorLetters`, porque estar nas duas listas a faria alvo e competidor
  da mesma rodada. Na de sílabas não mexe nos distratores: lá eles são letras soltas.
- **Mesma duração e volume para todos.** Mono, 24 kHz, 1,872 s totais, ~0,18 s de silêncio
  na frente, RMS da fala em 5600, pico abaixo de 23192, rampas de 8 ms e 25 ms nas pontas. É
  a convenção medida nas oito primeiras letras do jogo; mudar exige refazer o banco todo.
- **Margem antes da consoante (30 ms).** A soltura de /p/ e /t/ da voz neural tem só 4-10%
  da energia da vogal. Sem a margem, a rampa de entrada caía em cima dela e "Pú" virava "Ú".
- **Conferência de vogal (sílabas).** Mede F1/F2 de cada vogal por LPC e avisa quando uma
  sai da faixa esperada ou quando duas da mesma família e da mesma voz saem da ordem do
  português (`i > e > a > o > u` em F2). Vozes diferentes não se comparam: a masculina tem
  todos os formantes mais graves.
- **Tabela de nitidez (letras).** Mostra quanto da energia de cada letra está em cada faixa
  de frequência, ao lado da média das outras letras do jogo. Uma letra com muito mais agudo
  que as outras soa mais nítida, e a criança pode achá-la por isso, sem discriminar o som.

## Decisões de pronúncia

- **Sílaba com vogal aberta e acento:** `Bá. Bé. Bí. Bó. Bú.`, como a fase de letras já
  fala o E ("É.") e o O ("Ó."). O acento força a tônica e o timbre; sem ele, "de" e "te"
  saem [di] e [ti]. O ponto final dá entonação de palavra isolada.
- **Consoantes das sílabas:** `b d p t m n f l v`. Ficam de fora C, G, S, X, R e H, cujo som
  muda com a vogal.
- **Família "efe" com E aberto escrito** (`Éfe. Éle. Éme. Éne. Érre. Ésse.`): sem isso a voz
  lê "esse" como o demonstrativo, com E fechado.
- **Vozes:** Antonio e Francisca (`pt-BR-AntonioNeural`, `pt-BR-FranciscaNeural`),
  misturadas de propósito, para a criança ouvir voz de homem e de mulher. A Thalita
  (`pt-BR-ThalitaMultilingualNeural`) troca as vogais em quase todas as famílias e não serve.

## Histórico

O banco de 2026-12-05 foi gerado pelo Matheus com a voz Luciana do macOS (`say`), em scripts
que só rodavam no Mac e quebraram no Python 3.13 (usavam o módulo `audioop`). Na escola, nem o
pesquisador nem as crianças entendiam as sílabas, e a medição explicou: todo E da Luciana saía
com F1 ~315 Hz, colado no I, e todo O quase igual ao U. Em 2026-12-11 as 45 sílabas e o T foram
refeitos com o `gerar.py` e escolhidos de ouvido. Os scripts antigos ficam no histórico do
git (commit `9c705b7`).
