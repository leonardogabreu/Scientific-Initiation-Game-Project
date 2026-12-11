# Banco de áudio

Estado em 2026-12-11. Este arquivo existe porque o áudio é o caminho crítico das fases de
escuta: sem som, a letra ou a sílaba **não pode ser alvo**, só competidor. Como gerar, as
decisões de pronúncia e a convenção de duração e volume estão em
[Tools/audio/README.md](../Tools/audio/README.md).

## Resumo

| fase | cena | alvos | distratores |
|---|---|---|---|
| Letras | `3-Audio_Words` | **26** (todas) | nenhum (`distractorLetters` vazio) |
| Sílabas | `6-Audio_Syllables` | **10** de 45 geradas: `BA BE BI BO BU MA ME MI MO MU` | `D P T N F L V` |

Na fase de letras, a esteira passou de 14 para 26 letras e `correctLetterChance` foi de 0 para
40 (commit `9c705b7`), o que muda a dificuldade de cada rodada. Antes disso a fase tinha só as
vogais. É bom ter isso em conta ao comparar com dado coletado antes.

As 35 sílabas restantes já têm som e `AudioWord`, escolhidos de ouvido como as outras. Para
virar alvo, basta `python gerar.py silabas da de --medir --ligar` (`--medir` para não
regerar o som).

## Sílabas: voz de cada uma

Todas refeitas em 2026-12-11 e escolhidas de ouvido pelo pesquisador, velocidade -25%.

| voz | sílabas |
|---|---|
| Antonio | as outras 36 |
| Francisca | `be bu du te mu ni fo ve` |
| Francisca, falado "Pú!" | `pu` (com ponto final, as três vozes comiam o P) |

## Letras: voz de cada uma

| voz | letras | quando |
|---|---|---|
| ChatGPT (voz antiga) | `a` | antes de 2026-11 |
| Francisca, -25% | `b c d e i o` | 2026-11-18 e 19 |
| Francisca, -40% | `t` | 2026-12-11 (a de -25% parecia cortar o T) |
| Antonio | `u` | 2026-11-19 |
| Luciana (macOS) | `f g h j k l m n p q r s v w x y z` | 2026-12-05, Matheus |

As 17 letras na voz Luciana foram ouvidas pelo pesquisador em 2026-12-11 e estão claras; ao
contrário das sílabas, ficam como estão. Para trocar alguma no futuro:
`python gerar.py letras f --candidatos` e o fluxo do README.

## A ressalva de desenho

Vozes diferentes na mesma fase podem virar dica: se um par de letras parecidas (`D|T`, por
exemplo) vem em vozes diferentes, a criança pode distinguir as duas pela voz, sem perceber
a diferença do som. Hoje `D` e `T` estão na mesma voz (Francisca). A mistura de Antonio e
Francisca é uma decisão do pesquisador, para a criança ouvir voz de homem e de mulher.

Ao trocar uma letra, rode a tabela de nitidez (`python gerar.py letras t --medir`). Ela
compara a letra com a média das outras. Uma letra com muito mais energia acima de 3 kHz soa
mais nítida, e a nitidez também vira dica.
