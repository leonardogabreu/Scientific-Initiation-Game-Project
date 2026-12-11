# Banco de áudio

Estado em 2026-12-05. Este arquivo existe porque o áudio é o caminho crítico das fases de
escuta: sem som, a letra ou a sílaba **não pode ser alvo**, só competidor.

## Estado atual

| fase | alvos | origem do som |
|---|---|---|
| Fase 2 — Escuta (letras) | **26** | 8 gravadas + 18 sintéticas |
| Fase 4 — Sílabas | **10** de 45 prontas | sintéticas |

Nenhuma letra falta. `distractorLetters` ficou vazio: as seis que eram competidor mudo
(`Q L V T Z P`) viraram alvo. **A esteira passou de 14 para 26 letras**, o que torna cada
rodada mais difícil — é bom ter isso em conta ao ler o dado da transição.

As 45 sílabas estão geradas e ligadas; 10 são alvo (`BA BE BI BO BU MA ME MI MO MU`) e as
35 restantes só esperam entrar em `sessionWords`. Promover mais não muda a esteira: o pool
já contém as 14 letras de todas elas.

Procedência, decisões e limites da síntese: [Tools/audio/README.md](../Tools/audio/README.md).

## A ressalva de desenho

A fase de letra **mistura voz humana e sintética**. Dentro de um item, isso faz o timbre
virar dica: `D` é gravação e `T` é síntese, e `D|T` é justamente o exemplar da célula
`confusao_fonologica`. A criança pode acertar o par pela voz, sem discriminar fonologia.

Decisão consciente do pesquisador. Duas formas de desfazer:

1. **Gravar** as 18 com o locutor original — elimina o problema e é o caminho limpo.
2. `python3 letras.py --sintetizar --force` — refaz as 26 numa voz só, ao custo de perder a
   continuidade com o dado já coletado na voz humana.

## Se houver sessão de gravação

A prioridade mudou. Não são mais "as que faltam", porque não falta nenhuma — são **as que a
síntese representa pior**:

| prioridade | letras | por quê |
|---|---|---|
| 1 | `f l m n r s` | família "efe". O `/ɛ/` da Luciana trava em F1 454 contra 675 do humano, então o contraste entre as duas famílias de nome vale metade do que valeria |
| 2 | `t` | `D\|T` — o par do desenho, hoje humano contra sintético |
| 3 | `q v p z g` | família "bê"; a síntese faz bem, ganho menor |
| 4 | `x j h k w y` | irregulares, pouco valor para a taxonomia |

Como fazer: um arquivo por letra em `Tools/audio/gravacoes/`, nomeado com a própria letra
(`s.wav`, `f.wav`). Qualquer formato que o Mac leia. Fale a letra isolada, sem "a letra
esse". Não tente acertar duração nem volume — o script faz isso e erra menos que o ouvido.

```bash
cd Tools/audio && python3 letras.py
```

Normaliza, escreve o `AudioWord` com guid próprio e substitui a versão sintética. Rode
`python3 letras.py --status` para ver o que já entrou.

O script imprime uma tabela de energia por banda. **Me mostre essa tabela.** As 8 antigas
são mp3 de 48 kbps e têm só 1,5% da energia acima de 3 kHz. Gravação nova e limpa de `esse`
ou `xis` vai ter mais, porque fricativa vive lá em cima, e nitidez diferente é dica do mesmo
jeito que voz diferente. Se a tabela mostrar isso, aplico o casamento espectral — mas é caso
a medir, não a supor.

## Especificação (não negociável)

Medida nas oito gravações originais, não escolhida. O script aplica sozinho; está aqui para
quem precisar conferir.

| parâmetro | valor |
|---|---|
| formato | mp3/wav, 1 canal, 24000 Hz |
| duração total | **1,872 s** |
| silêncio inicial | ~0,180 s |
| RMS da fala | 5600 |
| pico | abaixo de 23192 |
| rampas | 8 ms na entrada, 25 ms na saída |
