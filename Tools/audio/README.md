# Geração dos bancos de áudio

Dois bancos saem destes scripts, e ficam versionados porque um estímulo de medida precisa de
procedência: quem repetir o estudo tem que poder reproduzir o som exato que a criança ouviu.

| banco | arquivos | origem |
|---|---|---|
| sílabas | 45 em `WordSounds/Syllables/` | sintéticas (Luciana) |
| letras | 18 em `WordSounds/Letters/*.wav` | sintéticas (Luciana) |
| letras | 8 em `WordSounds/Letters/*.mp3` | **gravação humana**, anteriores a este pipeline |

```bash
cd Tools/audio
python3 banco.py                  # as 45 sílabas
python3 letras.py --sintetizar    # as letras que faltarem
python3 letras.py                 # normaliza gravação humana de gravacoes/
python3 letras.py --status        # o que já existe e o que falta
```

Tudo com guid determinístico, inclusive `.meta` e `AudioWord` — rodar de novo não duplica
asset, e `--sintetizar --force` refaz sem duplicar em `sessionWords`. Requer macOS (usa `say`
e `afconvert`); sem dependência externa.

## A ressalva que importa mais

**A fase de letra mistura voz humana e sintética.** As 8 primeiras (`A B C D E I O U`) são
gravação; as outras 18 são Luciana. Dentro de um mesmo item isso faz o timbre virar dica: a
criança pode resolver `D|T` por reconhecer a voz, sem discriminar fonologia — e `D|T` é o
exemplar da célula `confusao_fonologica`.

Foi uma decisão consciente do pesquisador, não um descuido. Para desfazer:
`python3 letras.py --sintetizar --force` refaz as 26 numa voz só, ao custo de perder a
continuidade com o dado já coletado na voz humana.

O banco de sílabas não tem esse problema: é inteiro sintético e não tinha dado anterior.

## Decisões que o código carrega

**Voz Luciana.** Das dez vozes pt_BR do macOS, é a única que reproduz a ordem de F2 do
português (`i > e > a > o > u`). Shelley, Grandma, Rocko e Flo põem `/i/` cerca de 1000 Hz
**abaixo** de `/e/`, o que faz `BI` soar como `BO`; Sandy comprime as cinco vogais entre
1030 e 1411 Hz, deixando todas parecidas. Qualquer uma delas criaria a confusão que o item
deveria medir. Medido por LPC em `formante.py`.

**A armadilha lexical, que apareceu duas vezes.** O `say` pronuncia como PALAVRA o que for
palavra do português, e aí o estímulo sai errado:

- *Sílabas:* `de do lo me no te` levavam a elevação da vogal final átona — "de" saía `[di]`
  — e ficavam **byte a byte idênticas** a `di du li mi ni ti`. Essas seis vão com a vogal
  acentuada. A detecção é por hash, não por lista fixa: se a voz mudar, o script acha.
- *Letras:* a família "efe" saía com **e fechado**. "esse" é demonstrativo e sai `/ˈesi/`,
  mas o nome da letra é `/ˈɛsi/`, com e aberto. As seis (`f l m n r s`) vão como
  `éfe éle éme éne érre éssi`.

Nos dois casos o `targetWord` do `AudioWord` não muda — a caixa continua desenhando a letra.

**Convenção das oito gravações humanas.** Medida, não escolhida: 1,872 s totais, ~0,18 s de
silêncio na frente, RMS da fala em 5600, pico abaixo de 23192. Rampas de 8 ms e 25 ms nas
pontas porque o corte seco deixava a última amostra em -950, o que é um clique audível.

## O que a síntese não alcança

A Luciana tem o espaço vocálico comprimido. O `/ɛ/` dela trava em **F1 454** — testei nove
grafias e nenhuma passa disso — enquanto o `E` humano gravado tem **F1 675**.

Consequência direta: o contraste entre as duas famílias de nome, que é o eixo fonológico do
domínio, existe mas vale cerca de metade do que valeria com voz humana.

| | F1 |
|---|---|
| família "bê" (`gê tê pê vê zê`) | 324 |
| família "efe", grafia ingênua | ~350 — **colapsadas** |
| família "efe", grafia corrigida | 409 |
| `E` humano, para referência | 675 |

Se houver sessão de gravação, **as 6 da família "efe" são as que mais ganham**, porque são
exatamente as que a síntese representa pior. As da família "bê" a Luciana faz bem, porque o
`/e/` fechado está dentro do que ela alcança.

## Conferência auditiva

Conferido de ouvido pelo pesquisador: as 45 sílabas em 2026-12-04, as 18 letras em
2026-12-05 (a família "efe" foi refeita nesta data, depois de ele apontar que o `S` saía
"êse" em vez de "ése").

Refazer essa escuta é obrigatório se a voz, a velocidade ou a versão do macOS mudarem — os
números deste README garantem faixa e formante, não pronúncia.
