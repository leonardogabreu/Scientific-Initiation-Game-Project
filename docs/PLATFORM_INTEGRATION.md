# Integração com a plataforma Adapt2Learn

Como o jogo conversa com a API do Adapt2Learn: de onde vêm as palavras, o que é registrado e
como testar. Base da API: `https://adapt2learn-895112363610.us-central1.run.app`.

## 1. Ponte com o host (WebGL)

O jogo roda dentro de um iframe da plataforma e recebe a sessão do HTML que o hospeda:

| Direção | Como |
| --- | --- |
| Unity → host | `PingReady()` (`Assets/Plugins/WebGL/WebGLBridge.jslib`) chama `window.UnityReady()` |
| host → Unity | `SendMessage("WebGLManager", "OnReceiveParams", json)` e `SendMessage("WebGLManager", "OnReceiveAuthToken", token)` |

O nome do GameObject (`WebGLManager`) e os nomes dos dois métodos fazem parte do contrato:
renomear qualquer um deles quebra a integração **sem erro de compilação**.

Parâmetros, lidos da query string pelo host: `discipline`, `subarea`, `school_id`, `game_id`,
`session_number`.

O template que faz isso é `Assets/WebGLTemplates/Adapt2Learn/` (Player Settings →
`PROJECT:Adapt2Learn`), derivado do template do `maze-revolution`. Ele já inclui o SDK do
Firebase Auth e envia o ID token para o Unity a cada refresh.

## 2. Palavras

`GET /api/word-challenges/puzzles?school_id=&discipline=&subarea=` → `{ challenge_id, word, image_url, puzzle }`

`ChasingLettersApiManager` busca **todas** as palavras da partida (uma por rodada), já deixando
a próxima adiantada enquanto o aluno joga a atual. Uma palavra é descartada e outra é sorteada
quando:

- tem algum caractere fora de `ChasingLettersGameManager.Alphabet` (a esteira não saberia produzir a letra);
- não cabe nas mesas da paridade correspondente (`DeliverTablesManager.CanFitWord`);
- já foi servida nesta sessão.

Sem sessão da plataforma (Editor, token ausente, 404 por não haver desafio cadastrado para a
escola/disciplina/subárea), `ChasingLettersGameManager` cai no banco local em
`Assets/Resources/WordData`. O `puzzle` (letras embaralhadas e slots) devolvido pela API não é
usado: neste jogo as letras chegam pela esteira, sorteadas pelo `LetterBoxSpawner`.

## 3. Respostas aos desafios

`POST /api/word-challenges/responses` → `{ challenge_id, game_session_number, correct }`

Enviado **a cada tentativa completa** de montar a palavra: `correct: false` quando o aluno
preencheu todas as mesas e entregou errado, `correct: true` quando acertou. Entrega com mesas
vazias não é tentativa e não gera resposta — só o evento `word_mistake` com `complete: false`.

**Não é opcional:** este é o único lugar de onde o backend sabe quais desafios o aluno já viu.
O `get_word_puzzle` chama `load_answered_challenge_ids()`, que lê exatamente esta coleção, e
`pick_word_challenge()` prefere os desafios ausentes dela. Sem esses POSTs, todo desafio conta
como não visto e o sorteio vira aleatório puro — entre sessões o aluno repete palavras e pode
nunca ver parte do banco. (A repetição *dentro* de uma sessão é evitada no cliente, pelo
`servedChallengeIds` do `ChasingLettersApiManager`.)

Efeito colateral a ter em mente: o backend marca o desafio como visto na primeira resposta,
inclusive numa errada. Se o aluno erra a palavra inteira e abandona a sessão sem completá-la,
aquele desafio passa a ser despriorizado no sorteio mesmo sem ter sido aprendido.

Para análise, este endpoint é redundante: `word_completed` e `word_mistake` em
`/api/events/game` carregam o mesmo `challenge_id` e muito mais contexto. Ele existe aqui pelo
efeito no sorteio, não pelo dado.

**A sessão de tutorial (`game_mode: tutorial`) não envia resposta nenhuma aqui.** Lá a criança é
guiada até a letra certa, então registrar isso como desafio respondido corretamente faria a
plataforma despriorizar palavras que ela nunca montou sozinha. As letras do tutorial também vêm
da própria cena, não da API, então o `challenge_id` sai vazio nos eventos dessa sessão.

## 4. Eventos de jogo

`POST /api/events/game` → `{ event_type, game_id, payload }`

Enviados pela `GameEventReporter` (fila persistente, um por vez, com retry). Todos os payloads
carregam `session_number`.

| `event_type` | Quando | Campos além de `session_number` |
| --- | --- | --- |
| `start_session` | aluno aperta jogar | `school_id`, `discipline`, `subarea`, `words_to_win`, `game_mode`, `block_id`, `level`, `letter_pool`, `app_version`, `build_guid` |
| `start_word` | palavra da rodada definida | `word_index`, `challenge_id`, `word`, `word_length`, `source` (`platform`/`local`), `game_mode`, `block_id`, `phase` |
| `interaction_missed` | aluno aperta interagir sem nada ao alcance | `word_index`, `challenge_id`, `word`, `phase`, `time`, `block_id` |
| `letter_picked` | aluno pega uma letra | `word_index`, `challenge_id`, `word`, `letter`, `source` (`belt`/`table`), `slot`, `action_index`, `time` |
| `letter_placed` | aluno põe a letra numa mesa | idem, com `source` = `hand` |
| `letter_swapped` | aluno troca a letra carregada pela de uma caixa ou mesa | idem, mais `given_letter` (a que ficou no lugar); `letter` é a que passou a carregar |
| `letter_discarded` | aluno joga a letra no lixo | idem, com `slot` = -1 |
| `word_mistake` | entrega errada na zona de submit | `word_index`, `challenge_id`, `word`, `submitted_word`, `mistake_number`, `complete`, `time` |
| `hint_used` | aluno pede dica | `word_index`, `challenge_id`, `word`, `hint_number`, `time` |
| `audio_replayed` | aluno aperta o botão para ouvir a palavra de novo (só na fase de escuta) | `word_index`, `challenge_id`, `word`, `replay_number`, `time` |
| `tutorial_wrong_key` | criança aperta uma tecla errada no modo tutorial, no instante do erro | `round_index`, `round_number`, `step`, `requested_key`, `pressed_key`, `wrong_key_number`, `time`, mais `word_index`, `challenge_id`, `word` |
| `tutorial_stray_key` | criança aperta tecla (ou clica) FORA de um passo que espera input | `round_index`, `round_number`, `step`, `pressed_key`, `time`, mais `word_index`, `challenge_id`, `word` |
| `tutorial_step` | passo do modo tutorial concluído com a ação correta | `round_index`, `step`, `requested_key`, `awaits_input`, `time`, `wrong_keys`, `wrong_keys_pressed`, mais `word_index`, `challenge_id`, `word` |
| `word_completed` | palavra montada corretamente | `word_index`, `challenge_id`, `word`, `mistakes`, `hints`, `actions`, `time`, `first_try`, `audio_replays` |
| `finish_session` | última palavra concluída | `words_completed`, `total_mistakes`, `total_time` |

`challenge_id` vem vazio quando a palavra veio do banco local. `time` é em segundos, contado a
partir do início da palavra (ou da sessão, em `finish_session`).

### Identificar bloco, fase e build

Cinco campos existem para que a análise saiba **de onde** cada evento veio. Nenhum deles é
recuperável depois: o jogo só grava o que grava na hora.

| Campo | Onde | Para que |
| --- | --- | --- |
| `block_id` | `start_session` e todo evento de rodada | **Desambigua blocos.** Uma aplicação tem mais de um bloco de rodadas; o `session_number` vem da plataforma e não muda quando a cena recarrega, e o `word_index` reinicia em 1 a cada bloco. Sem o `block_id`, dois blocos da mesma aplicação produzem o mesmo `(session_number, word_index)` e a análise mergeia rodadas diferentes. |
| `level` | `start_session` | A cena da fase (`2-Chasing_Letters`, `3-Audio_Words`, `4-Audio_Images`, `5-Tutorial`, `6-Audio_Syllables`). O `game_mode` identifica a *fonte de desafio*; `level` identifica a *cena*, e é o que separa tutorial de fase de pesquisa sem depender de inferência. |
| `letter_pool` | `start_session` | As peças que a esteira pode produzir, separadas por vírgula. É o que permite atribuir um **acerto** a uma célula de confusão: no erro o par é (alvo, letra entregue), mas no acerto não há letra errada — o par vem do competidor mais difícil disponível. Sem o pool, acerto não é atribuível. Vale na fase de escuta, onde o pool é fixo na sessão; na fase de figuras ele é montado por rodada e o campo sai vazio ou parcial. |
| `phase` | eventos de rodada | `treino` ou `sondagem`. Sem este carimbo a sondagem entra no Learner Model como treino, e o mecanismo adaptativo passa a aprender com a própria régua. O default é `treino`. |
| `app_version` / `build_guid` | `start_session` | Qual build gerou o dado. O `build_guid` é único por build e **sai vazio no Editor**, o que por si já distingue dado de teste de dado de campo. |

`game_mode` diz de qual fase vieram os dados: `word_image` (montar a palavra da imagem),
`audio_word` (fase de escuta: montar a palavra ouvida), `audio_image` (fase de figuras: ouvir a
palavra e entregar a figura certa), `audio_syllable` (fase de sílabas — ver 4.2) ou `tutorial`
(modo guiado — ver 4.1). Em `audio_image` cada caixa é uma figura inteira, então os
campos de letra (`letter` nos eventos de pegar, soltar e trocar) trazem a palavra da figura, como
`GATO`. Nas fases de áudio, `audio_replays` conta só os toques pedidos pelo aluno, não os
automáticos do início de cada palavra.

Em `word_mistake`, `complete: false` marca a entrega feita com mesas ainda vazias — é ruído de
manuseio, não erro de conteúdo, e vale filtrar na análise.

### 4.1 Modo tutorial (`game_mode: tutorial`)

Modo guiado para crianças com síndrome de Down: a tela congela e só destrava quando a criança
aperta exatamente a tecla de navegação pedida, que então leva o robô automaticamente até o alvo.
São 3 rodadas de uma letra cada, na cena `5-Tutorial`.

**Estes dados ficam fora das métricas de desempenho.** A criança é conduzida até a resposta
certa, então acerto, tempo de palavra e número de erros não dizem nada sobre o que ela sabe —
tratar como se dissessem levaria a concluir que ela domina o conteúdo. Do lado do jogo, a sessão
de tutorial não alimenta o ajuste dinâmico de dificuldade nem o `/api/word-challenges/responses`.
Do lado do backend, **filtre `game_mode = "tutorial"` em qualquer agregação de desempenho**
(`word_completed`, `word_mistake`, `letter_*`, `finish_session`). O campo `adjustment_system_type`
do `start_session` continua refletindo a configuração do jogo, mas nenhum ajuste roda nessa
sessão.

O que o tutorial produz de dado novo e aproveitável é **tempo de reação**, no evento
`tutorial_step`:

| Campo | O que é |
| --- | --- |
| `round_index` | rodada, 0-based (0, 1, 2) |
| `step` | passo da máquina de estados: `Cue`, `AwaitKeyToBelt`, `MoveToBelt`, `AwaitPick`, `AwaitKeyToTable`, `MoveToTable`, `AwaitPlace`, `RoundComplete` |
| `requested_key` | `KeyCode` que o passo pediu (`UpArrow`, `LeftArrow`, `Space`...), ou `None` nos passos automáticos |
| `awaits_input` | `true` só nos passos que esperam uma tecla — é o filtro para o tempo de reação |
| `time` | segundos **não escalados** entre o início do passo e a ação correta (o tutorial roda com `Time.timeScale = 0` nos passos de espera, então o tempo escalado não serviria) |
| `wrong_keys` | quantas teclas erradas a criança apertou antes de acertar esse passo |
| `wrong_keys_pressed` | quais, em ordem, separadas por vírgula (ex.: `DownArrow,DownArrow,A`) — mostra se ela confundiu o eixo ou errou por perto |
| `round_number` | rodadas concluídas, **não cíclico**. Use este para ordenar a sessão: no modo infinito o `round_index` cicla em 0,1,2 e não distingue a 2ª rodada da 5ª |
| `key_already_held` | a tecla certa já estava **segurada** quando o passo começou — a criança respondeu antes de ser perguntada. O `time` desse passo não vale; exclua da análise de latência |
| `aborted` | o passo terminou **sem resposta**. Não é acerto: sem este campo ele sairia como tempo ~0 e zero erros, indistinguível de um acerto instantâneo |

Tecla errada não avança o jogo nem pune: o ícone da tecla pulsa e o áudio da letra toca de novo.
Cada repetição dessas também vira um `audio_replayed`, e por isso `audio_replays` no
`word_completed` da rodada é a contagem de repetições de áudio do tutorial.

**Cada tecla errada também vira um `tutorial_wrong_key`, no instante do erro.** O `tutorial_step`
traz `wrong_keys` e `wrong_keys_pressed`, mas só quando o passo é **concluído** — e isso deixava
três buracos:

1. **Passo abandonado perdia tudo.** Se a criança aperta errado e nunca acerta (desiste, ou a
   professora encerra), nenhum `tutorial_step` nasce. Era justamente a criança com mais
   dificuldade que não produzia dado.
2. **Não havia instante por tecla.** Com a ordem mas sem o tempo, 12 teclas em 3 segundos
   (apertando tudo) e 12 em 40 segundos (tentando) ficavam idênticas no dado.
3. **Erro de tecla e pedido de áudio ficavam somados.** Como tecla errada repete o áudio, ela
   entra em `audio_replays`; com o evento por tecla dá para separar as duas coisas na análise.

**Os quatro passos automáticos não escutam input**, e nenhum outro script escuta enquanto o
tutorial está ativo: o `GridClickerChasingLetters` sai cedo e o Space do `PlayerControllerCL`
está atrás do mesmo flag. Durante o cue, os dois trechos de auto-andar e o fim de rodada, o
teclado da criança era descartado em silêncio — e é a criança que martela tecla enquanto o robô
anda que produzia zero dado. O **`tutorial_stray_key`** cobre essa janela, e inclui o clique
(`pressed_key: "Mouse0"`), porque o mouse é o controle **padrão** do jogo.

`tutorial_stray_key` **não é** tecla errada: o passo não pediu nada. Somar os dois numa contagem
de "erros" é erro de análise — `tutorial_wrong_key` é erro de resposta, `tutorial_stray_key` é
tentativa fora de hora.

`wrong_key_number` é 1-based dentro do passo, e `time` é medido do início do passo até aquele
erro — então a sequência de `tutorial_wrong_key` de um passo reconstrói o ritmo das tentativas.
Este evento tolera não haver rodada aberta pelo mesmo motivo que o `tutorial_step`.

Os campos de palavra (`word_index`, `challenge_id`, `word`) vêm da rodada em curso: `word` é a
letra da rodada e `challenge_id` sai sempre vazio. O `tutorial_step` é o único evento que tolera
não haver rodada aberta ainda — o passo `Cue` pode acontecer antes do início da tentativa de
palavra, e nesse caso esses três campos saem vazios/zerados, mas o tempo de reação é preservado.

**Trajetória.** Os quatro eventos de letra reconstroem a montagem passo a passo: `action_index`
é sequencial dentro da palavra e `slot` é a posição na palavra (0 = primeira letra, -1 quando
não se aplica). Dá para ver o aluno montando `CAOLA`, tirando a letra do slot 2 e corrigindo —
não só que a entrega deu errado. Todo evento é enviado na hora, e não acumulado até o fim da
palavra, para que uma sessão abandonada no meio ainda deixe o registro do que aconteceu.

O ponto de instrumentação é o `PlayerControllerCL.ExecuteInteraction`, por onde passa toda ação
do aluno; o `slot` vem do `DeliverTablesManager.GetSlotIndex`.

Para conferir no backend: `GET /api/events?origin=game&game_id=<id>` (professor) ou
`GET /api/events/game/<game_id>/fields?event_type=word_completed`.

### 4.2 Fase de sílabas (`game_mode: audio_syllable`)

A criança ouve a sílaba e **monta ela nas mesas, letra por letra**: com `BA`, passam `B` e `A`
na esteira e ela põe `B` na primeira mesa e `A` na segunda. Mesmo gesto da fase de escuta, com
duas mesas em vez de uma.

Consequências para quem lê o dado:

- `word` é a sílaba (`BA`); `word_length` é **2**, e os campos de letra trazem um caractere.
- `letter_pool` é o da sessão, igual às fases de letra: as letras das sílabas alvo mais os
  `distractorLetters`. Na cena de hoje, `BAEIOUMDPTNFLV`.
- **A tarefa mede discriminação *e* sequência.** Um erro pode ser "não identificou a letra" ou
  "identificou e inverteu a ordem", e os dois chegam como a mesma rodada errada. Quem separa é
  o `slot_index` dos eventos de colocar: `BA` montado como `AB` tem as duas letras certas em
  slots trocados. **Sem usar `slot_index`, a análise confunde troca de ordem com erro de
  letra** — e a inversão é um achado de memória de trabalho, não de leitura.

**O áudio desta fase é sintético, em duas vozes** (Antonio e Francisca, voz neural), gerado
por `Tools/audio/gerar.py` em 2026-12-11; a voz de cada sílaba está em
[AUDIO_RECORDING.md](AUDIO_RECORDING.md). Ele substituiu o banco da Luciana (macOS), que as
crianças não entendiam: **há um corte de série em 2026-12-11**, e rodadas de antes dessa data
não medem a mesma coisa. Ao comparar tempo de reação entre sílabas, controle pela voz.

### 4.3 Vozes do banco de letras (`game_mode: audio_word`)

A partir de 2026-12-05 esta fase tem **26 alvos com duas origens de som**:

| letras | origem |
|---|---|
| `A B C D E I O U` | sintéticas anteriores (ChatGPT no `A`, Francisca e Antonio nas outras; não são gravação humana) |
| `T` | Francisca, refeita em 2026-12-11 |
| as outras 17 | sintéticas (Luciana), de 2026-12-05 |

(Este texto dizia que as 8 primeiras eram gravação humana. Não são: a voz de cada uma está
em [AUDIO_RECORDING.md](AUDIO_RECORDING.md).)

Três coisas que isso impõe a quem analisa:

1. **Tempo de reação não é comparável entre os grupos.** As da Luciana têm duração de
   fala de 0,28 a 0,82 s (`ípsilon` é longo) contra 0,19 a 0,45 s das anteriores. Parte da
   diferença de latência é do estímulo.
2. **`D|T`: o confundimento foi resolvido em 2026-12-11.** Até essa data `D` era Francisca e
   `T` era Luciana, e a criança podia discriminar o par pela voz em vez do som. É o exemplar
   da célula `confusao_fonologica`, então **trate com reserva os efeitos dessa célula
   anteriores a 2026-12-11**. Hoje as duas letras estão na voz da Francisca.
3. **Há um corte de série em 2026-12-05.** Antes dessa data a fase tinha 8 alvos e esteira de
   14 letras; depois, 26 e 26. A esteira maior torna a busca mais difícil, e isso aparece no
   tempo por rodada sem ter nada a ver com leitura. Não junte os dois períodos numa série só
   sem controlar por isso — o `app_version` e o `build_guid` do `start_session` são o que
   separa os builds.

## 5. Camada compartilhada

`Assets/Scripts/Platform/` não tem nada específico do Chasing Letters e serve para os outros
jogos do projeto:

- **`WebGLManager`** — token e parâmetros da sessão; evento `onAuthenticated`. Se a cena de jogo
  for aberta direto (sem passar pelo menu), ele se cria sozinho em runtime.
- **`PlatformApiClient`** — única saída HTTP: injeta o `Bearer`, aplica timeout de 15s e repete
  falhas de rede e 5xx (3 tentativas, backoff exponencial). Vive num objeto persistente, então
  uma requisição em voo sobrevive à troca de cena.
- **`GameEventReporter`** — fila de eventos com envio serial.

## 6. Testando

**No Editor**, sem token, o jogo roda com as palavras locais e os eventos aparecem no Console
em vez de irem para a API (`[GameEventReporter] Sem sessão da plataforma — evento não enviado: {...}`).

Para bater na API de verdade a partir do Editor, no GameObject `WebGLManager` da cena
`0-Main_Menu` preencha, em "Somente no Editor", um ID token do Firebase e os parâmetros da
sessão. O `school_id` precisa ser o mesmo do token — o endpoint devolve 403 se não bater.

**No build**, abra com a query string que a plataforma usa:
`?discipline=...&subarea=...&school_id=...&game_id=...&session_number=1`.
