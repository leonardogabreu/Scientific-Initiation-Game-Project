using System.Collections.Generic;
using UnityEngine;

/// <summary>
/// Traduz o que acontece na partida em eventos de jogo da plataforma.
///
/// O envio em si é da GameEventReporter (fila persistente com retry); aqui fica só o que é
/// específico do Chasing Letters: o recorte de cada rodada e os totais da sessão. Além dos
/// eventos, cada palavra concluída também vira uma resposta em /api/word-challenges/responses,
/// que é o que faz a plataforma parar de sortear desafios já vistos pelo aluno.
/// </summary>
public class DataCollectionManager : MonoBehaviour
{
    private WordAttemptData currentWordAttempt;
    private float wordStartTime;
    private float wordStartTimeUnscaled;
    public static DataCollectionManager Instance { get; private set; }

    void Awake()
    {
        if (Instance != null && Instance != this)
        {
            Destroy(gameObject);
            return;
        }
        Instance = this;
    }

    void OnDestroy()
    {
        if (Instance == this) Instance = null;
    }

    private float sessionStartTime;
    private int wordsCompleted;
    private int sessionMistakes;

    /// <summary>Fase de resposta. As strings batem com `PHASE_*` do backend.</summary>
    public const string PhaseTraining = "treino";
    public const string PhaseProbe = "sondagem";

    /// <summary>
    /// Em que fase a rodada corrente está. Treino é o default, e a rodada de sondagem
    /// (quando ela existir) muda isto antes de a rodada começar.
    ///
    /// Sem este carimbo a sondagem entra no Learner Model como se fosse treino — e aí o
    /// mecanismo adaptativo aprende com a própria régua, que é o que o `include_probe=False`
    /// do backend existe para evitar.
    /// </summary>
    public string CurrentPhase { get; set; } = PhaseTraining;

    /// <summary>
    /// Identificador desta CARGA DE CENA, carimbado em todo evento da sessão.
    ///
    /// Necessário porque uma aplicação tem mais de um bloco de rodadas: o `session_number` vem
    /// da plataforma e não muda quando a cena recarrega, e o `word_index` reinicia em 1 a cada
    /// bloco. Sem o `block_id`, dois blocos da mesma aplicação produzem o mesmo
    /// `(session_number, word_index)` e a análise mergeia rodadas diferentes.
    /// </summary>
    private string blockId = "";

    public void ReportSessionStarted(int wordsToWin)
    {
        sessionStartTime = Time.time;
        wordsCompleted = 0;
        sessionMistakes = 0;
        blockId = System.Guid.NewGuid().ToString("N").Substring(0, 12);

        WebGLManager session = WebGLManager.Instance;

        GameEventReporter.Instance?.Report("start_session", new StartSessionPayload
        {
            session_number = session?.SessionNumber ?? 0,
            school_id = session?.SchoolId ?? "",
            discipline = session?.Discipline ?? "",
            subarea = session?.Subarea ?? "",
            words_to_win = wordsToWin,
            correct_letter_chance = ChasingLettersGameManager.Instance != null
                ? ChasingLettersGameManager.Instance.GetCorrectLetterChance(DifficultyManager.Instance.CurrentProfile.correctLetterChance)
                : DifficultyManager.Instance.CurrentProfile.correctLetterChance,
            min_spawn_time = DifficultyManager.Instance.CurrentProfile.minSpawnTime,
            max_spawn_time = DifficultyManager.Instance.CurrentProfile.maxSpawnTime,
            treadmill_speed = DifficultyManager.Instance.CurrentProfile.treadmillSpeed,
            player_speed = DifficultyManager.Instance.CurrentProfile.playerSpeed,
            hint_display_time = DifficultyManager.Instance.CurrentProfile.hintDisplayTime,
            hint_cooldown = DifficultyManager.Instance.CurrentProfile.hintCooldown,
            word_difficulty = DifficultyManager.Instance.CurrentProfile.wordDifficulty.ToString(),
            adjustment_system_type = DifficultyManager.Instance.adjustmentSystemType.ToString(),
            game_mode = GameMode,
            block_id = blockId,
            level = LevelSelection.TargetScene ?? "",
            letter_pool = LetterPool,
            app_version = Application.version ?? "",
            build_guid = Application.buildGUID ?? ""
        });
    }

    /// <summary>
    /// As peças que a esteira pode produzir nesta sessão, em ordem, separadas por vírgula.
    ///
    /// É o que permite atribuir um ACERTO a uma célula de confusão: no erro o par é (alvo, letra
    /// entregue), mas no acerto não existe letra errada — o par vem do competidor mais difícil
    /// que estava disponível. Sem o pool, acerto não é atribuível e a rodada sai da análise.
    ///
    /// Vale para a fase de escuta, onde o pool é fixo na sessão inteira. Na fase de figuras ele
    /// é montado por rodada e este campo sai vazio ou parcial — ali não deve ser usado.
    /// </summary>
    private static string LetterPool
    {
        get
        {
            var pool = ChasingLettersGameManager.Instance?.PiecePool;
            return pool != null ? string.Join(",", pool) : "";
        }
    }

    public void StartNewWordAttempt(string word, string challengeId)
    {
        currentWordAttempt = new WordAttemptData
        {
            targetWord = word,
            challengeId = challengeId,
            wordIndex = wordsCompleted + 1
        };

        wordStartTime = Time.time;
        wordStartTimeUnscaled = Time.unscaledTime;

        GameEventReporter.Instance?.Report("start_word", new StartWordPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = challengeId ?? "",
            word = word,
            word_length = word?.Length ?? 0,
            source = challengeId != null ? "platform" : "local",
            game_mode = GameMode,
            block_id = blockId,
            phase = CurrentPhase
        });
    }

    /// <summary>
    /// O aluno apertou interagir sem nada ao alcance.
    ///
    /// Nenhuma fase registrava isso, e é um dos pontos de quebra que a triagem precisa
    /// distinguir: "não entendeu a tarefa" e "não chegou perto da caixa" produzem o mesmo
    /// silêncio no log de hoje. Vale nas fases de pesquisa e no tutorial.
    /// </summary>
    public void RegisterInteractionMissed()
    {
        GameEventReporter.Instance?.Report("interaction_missed", new InteractionMissedPayload
        {
            session_number = SessionNumber,
            block_id = blockId,
            word_index = currentWordAttempt?.wordIndex ?? 0,
            challenge_id = currentWordAttempt?.challengeId ?? "",
            word = currentWordAttempt?.targetWord ?? "",
            phase = CurrentPhase,
            time = currentWordAttempt != null ? ElapsedOnWordUnscaled : 0f
        });
    }

    /// <summary>
    /// Uma letra saiu da esteira ou de uma mesa para a mão do aluno.
    /// <paramref name="slot"/> é a posição na palavra quando veio de uma mesa, ou -1.
    /// </summary>
    public void RegisterLetterPicked(string letter, string source, int slot)
    {
        if (currentWordAttempt == null || !LetterMoved(letter)) return;

        GameEventReporter.Instance?.Report("letter_picked", new LetterActionPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            letter = letter ?? "",
            source = source,
            slot = slot,
            action_index = ++currentWordAttempt.actionsCount,
            time = ElapsedOnWord
        });
    }

    /// <summary>Uma letra foi colocada numa mesa. <paramref name="slot"/> é a posição na palavra.</summary>
    public void RegisterLetterPlaced(string letter, int slot)
    {
        if (currentWordAttempt == null || !LetterMoved(letter)) return;

        GameEventReporter.Instance?.Report("letter_placed", new LetterActionPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            letter = letter ?? "",
            source = "hand",
            slot = slot,
            action_index = ++currentWordAttempt.actionsCount,
            time = ElapsedOnWord
        });

        if (IsResearchSession)
        {
            DifficultyManager.Instance.RegisterCollectedData(MetricType.RightLetterInputs, IsLetterInRightSlot(letter, slot));
        }
    }

    /// <summary>
    /// O aluno trocou a letra que carregava pela de uma caixa da esteira ou de uma mesa.
    /// <paramref name="received"/> é a que passou a carregar e <paramref name="given"/> a que
    /// deixou no lugar — sem os dois lados a trajetória fica com letras mudando sozinhas.
    /// </summary>
    public void RegisterLetterSwapped(string received, string given, string source, int slot)
    {
        if (currentWordAttempt == null || !LetterMoved(received)) return;

        GameEventReporter.Instance?.Report("letter_swapped", new LetterSwapPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            letter = received ?? "",
            given_letter = given ?? "",
            source = source,
            slot = slot,
            action_index = ++currentWordAttempt.actionsCount,
            time = ElapsedOnWord
        });

        if (IsResearchSession && source == "table" && LetterMoved(given))
        {
            DifficultyManager.Instance.RegisterCollectedData(MetricType.RightLetterInputs, IsLetterInRightSlot(given, slot));
        }
    }

    /// <summary>O aluno jogou fora a letra que estava carregando.</summary>
    public void RegisterLetterDiscarded(string letter)
    {
        if (currentWordAttempt == null || !LetterMoved(letter)) return;

        GameEventReporter.Instance?.Report("letter_discarded", new LetterActionPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            letter = letter ?? "",
            source = "hand",
            slot = -1,
            action_index = ++currentWordAttempt.actionsCount,
            time = ElapsedOnWord
        });
    }

    /// <summary>
    /// Entrega errada. <paramref name="wasCompleteAttempt"/> distingue "montou a palavra toda e
    /// errou" de "entregou com mesas vazias" — só a primeira conta como resposta ao desafio.
    /// </summary>
    public void RegisterMistake(string submittedWord, bool wasCompleteAttempt)
    {
        if (currentWordAttempt == null)
        {
            Debug.LogWarning("[DataCollectionManager] RegisterMistake chamado sem tentativa ativa.");
            return;
        }

        currentWordAttempt.mistakesCount++;
        sessionMistakes++;

        if (submittedWord != currentWordAttempt.lastCountedMistakeWord)
        {
            currentWordAttempt.distinctMistakesCount++;
            currentWordAttempt.lastCountedMistakeWord = submittedWord;
        }

        GameEventReporter.Instance?.Report("word_mistake", new WordMistakePayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            submitted_word = submittedWord ?? "",
            mistake_number = currentWordAttempt.mistakesCount,
            complete = wasCompleteAttempt,
            time = ElapsedOnWord,
            block_id = blockId,
            phase = CurrentPhase
        });

        if (IsResearchSession && wasCompleteAttempt)
        {
            ChasingLettersApiManager.Instance?.SubmitResponse(currentWordAttempt.challengeId, false);
        }
    }

    public void RegisterHint(float hintAvailableSince)
    {
        if (currentWordAttempt == null) return;

        currentWordAttempt.hintsCount++;

        float timeSinceHintAvailable = Time.time - Mathf.Max(hintAvailableSince, wordStartTime);

        GameEventReporter.Instance?.Report("hint_used", new HintUsedPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            hint_number = currentWordAttempt.hintsCount,
            time = ElapsedOnWord,
            time_since_hint_available = timeSinceHintAvailable
        });

        if (IsResearchSession)
        {
            DifficultyManager.Instance.RegisterCollectedData(MetricType.TimeUntilHint, timeSinceHintAvailable);
        }
    }

    public void RegisterAudioReplay()
    {
        if (currentWordAttempt == null) return;

        currentWordAttempt.audioReplaysCount++;

        GameEventReporter.Instance?.Report("audio_replayed", new AudioReplayedPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            replay_number = currentWordAttempt.audioReplaysCount,
            time = ElapsedOnWord
        });
    }

    /// <summary>
    /// Um passo do modo tutorial foi concluído com a ação correta.
    ///
    /// <paramref name="timeToAction"/> é tempo <b>não escalado</b> (o tutorial congela a tela com
    /// Time.timeScale = 0 nos passos de espera) e, junto com <paramref name="wrongKeys"/>, é a
    /// métrica de tempo de reação que o modo tutorial existe para produzir.
    ///
    /// Diferente dos outros métodos daqui, este não desiste quando não há tentativa de palavra
    /// ativa: o passo Cue de uma rodada pode acontecer antes do StartNewWordAttempt, que só roda
    /// no callback de SelectNewWord — e perder o tempo de reação por causa disso seria perder
    /// justamente o dado novo. Os campos da palavra saem vazios nesse caso.
    /// </summary>
    public void RegisterTutorialStep(int roundIndex, int roundNumber, string step, KeyCode requestedKey, float timeToAction, int wrongKeys, string wrongKeysPressed, bool keyAlreadyHeld, bool aborted)
    {
        GameEventReporter.Instance?.Report("tutorial_step", new TutorialStepPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt?.wordIndex ?? 0,
            challenge_id = currentWordAttempt?.challengeId ?? "",
            word = currentWordAttempt?.targetWord ?? "",
            round_index = roundIndex,
            round_number = roundNumber,
            step = step ?? "",
            requested_key = requestedKey.ToString(),
            awaits_input = requestedKey != KeyCode.None,
            time = timeToAction,
            wrong_keys = wrongKeys,
            wrong_keys_pressed = wrongKeysPressed ?? "",
            key_already_held = keyAlreadyHeld,
            aborted = aborted
        });
    }

    /// <summary>
    /// Uma tecla errada, no instante em que ela acontece.
    ///
    /// O <c>tutorial_step</c> já traz <c>wrong_keys</c> e <c>wrong_keys_pressed</c>, mas só
    /// quando o passo é CONCLUÍDO — e isso tem três buracos que este evento fecha:
    ///
    /// 1. <b>Passo abandonado perde tudo.</b> Se a criança aperta errado e nunca acerta (desiste,
    ///    ou a professora encerra), nenhum <c>tutorial_step</c> nasce e as tentativas somem.
    ///    É justamente a criança com mais dificuldade que não produzia dado.
    /// 2. <b>Não havia instante por tecla.</b> Com a ordem mas sem o tempo, 12 teclas em 3
    ///    segundos (apertando tudo) e 12 em 40 segundos (tentando) ficavam idênticas no dado.
    /// 3. <b>Contagem separada da de áudio.</b> Como tecla errada repete o áudio da letra
    ///    (regra 3 do modo), ela também entra em <c>audio_replays</c>. Com este evento dá para
    ///    separar depois o que foi pedido de novo do que foi erro de tecla.
    ///
    /// Como o <c>RegisterTutorialStep</c>, não desiste sem tentativa de palavra ativa: o erro
    /// pode acontecer antes do <c>StartNewWordAttempt</c>, e os campos da palavra saem vazios.
    /// </summary>
    public void RegisterTutorialWrongKey(int roundIndex, int roundNumber, string step, KeyCode requestedKey, KeyCode pressedKey, int wrongKeyNumber, float time)
    {
        GameEventReporter.Instance?.Report("tutorial_wrong_key", new TutorialWrongKeyPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt?.wordIndex ?? 0,
            challenge_id = currentWordAttempt?.challengeId ?? "",
            word = currentWordAttempt?.targetWord ?? "",
            round_index = roundIndex,
            round_number = roundNumber,
            step = step ?? "",
            requested_key = requestedKey.ToString(),
            pressed_key = pressedKey.ToString(),
            wrong_key_number = wrongKeyNumber,
            time = time
        });
    }

    /// <summary>
    /// Toque dado FORA de um passo que espera input.
    ///
    /// Os quatro passos automáticos do tutorial (`Cue`, `MoveToBelt`, `MoveToTable`,
    /// `RoundComplete`) não escutam nada, e nenhum outro script escuta enquanto o tutorial está
    /// ativo. Sem este evento, vários segundos por rodada de teclado da criança eram descartados
    /// em silêncio — e é a criança ansiosa, que martela tecla enquanto o robô anda, que produzia
    /// zero dado.
    ///
    /// NÃO é tecla errada: o passo não pediu nada. Somar `tutorial_stray_key` com
    /// `tutorial_wrong_key` numa contagem de "erros" seria erro de análise.
    /// </summary>
    public void RegisterTutorialStrayKey(int roundIndex, int roundNumber, string step, KeyCode pressedKey, float time)
    {
        GameEventReporter.Instance?.Report("tutorial_stray_key", new TutorialStrayKeyPayload
        {
            session_number = SessionNumber,
            block_id = blockId,
            word_index = currentWordAttempt?.wordIndex ?? 0,
            challenge_id = currentWordAttempt?.challengeId ?? "",
            word = currentWordAttempt?.targetWord ?? "",
            round_index = roundIndex,
            round_number = roundNumber,
            step = step ?? "",
            pressed_key = pressedKey.ToString(),
            time = time
        });
    }

    public void CountSavedOrBurnedLetters(bool saved)
    {
        if(currentWordAttempt == null) return;

        if (saved) currentWordAttempt.usefulLettersSaved++;  
        else currentWordAttempt.usefulLettersBurned++;

        if (IsResearchSession)
        {
            DifficultyManager.Instance.RegisterCollectedData(MetricType.ReachableLetterCaught, saved);
        }
    }
    public void FinishWordAttempt()
    {
        if (currentWordAttempt == null)
        {
            Debug.LogWarning("[DataCollectionManager] FinishWordAttempt chamado sem tentativa ativa.");
            return;
        }

        currentWordAttempt.timeSpent = ElapsedOnWord;
        wordsCompleted++;

        bool firstTry = currentWordAttempt.mistakesCount == 0;

        GameEventReporter.Instance?.Report("word_completed", new WordCompletedPayload
        {
            session_number = SessionNumber,
            word_index = currentWordAttempt.wordIndex,
            challenge_id = currentWordAttempt.challengeId ?? "",
            word = currentWordAttempt.targetWord,
            mistakes = currentWordAttempt.mistakesCount,
            hints = currentWordAttempt.hintsCount,
            useful_letters_saved = currentWordAttempt.usefulLettersSaved,
            useful_letters_burned = currentWordAttempt.usefulLettersBurned,
            actions = currentWordAttempt.actionsCount,
            time = currentWordAttempt.timeSpent,
            first_try = firstTry,
            audio_replays = currentWordAttempt.audioReplaysCount,
            block_id = blockId,
            phase = CurrentPhase
        });

        if (IsResearchSession)
        {
            ChasingLettersApiManager.Instance?.SubmitResponse(currentWordAttempt.challengeId, true);

            DifficultyManager.Instance.RegisterCollectedData(MetricType.NumberOfHints ,currentWordAttempt.hintsCount);
            DifficultyManager.Instance.RegisterCollectedData(MetricType.MissedAttemps, currentWordAttempt.distinctMistakesCount);
        }

        currentWordAttempt = null;
    }

    private bool IsLetterInRightSlot(string letter, int slot)
    {
        List<string> pieces = ChasingLettersGameManager.Instance != null ? ChasingLettersGameManager.Instance.GetPieces(currentWordAttempt.targetWord) : ChallengeSource.SplitIntoLetters(currentWordAttempt.targetWord);
        return slot >= 0 && slot < pieces.Count && letter == pieces[slot];
    }

    public void ReportSessionFinished()
    {
        GameEventReporter.Instance?.Report("finish_session", new FinishSessionPayload
        {
            session_number = SessionNumber,
            words_completed = wordsCompleted,
            total_mistakes = sessionMistakes,
            total_time = Time.time - sessionStartTime,
            block_id = blockId
        });
    }

    /// <summary>
    /// CarryLetterBox, DropLetterBox e SwapLetterBox devolvem null quando a ação não aconteceu
    /// (player mal configurado, ou alvo sem LetterText no InteractableCL). Sem esta checagem a
    /// trajetória ganharia eventos de letras que nunca se moveram.
    /// </summary>
    private static bool LetterMoved(string letter) => !string.IsNullOrEmpty(letter);

    /// <summary>
    /// false na sessão de tutorial. Lá a criança é guiada até a resposta certa, então nada do
    /// que ela faz pode alimentar o DifficultyManager — o sistema concluiria que ela domina o
    /// conteúdo e endureceria as fases reais, o oposto do que se quer — nem contar como resposta
    /// a um desafio em /api/word-challenges/responses, que é o que faz a plataforma parar de
    /// sortear a palavra para o aluno.
    ///
    /// Os eventos de /api/events/game continuam sendo enviados normalmente: eles vão marcados com
    /// game_mode "tutorial" e dá para filtrar na análise.
    /// </summary>
    private static bool IsResearchSession => !DifficultyManager.IsTutorialSession;

    private int SessionNumber => WebGLManager.Instance?.SessionNumber ?? 0;

    private float ElapsedOnWord => Time.time - wordStartTime;

    /// <summary>
    /// Mesmo relógio, sem escala. No tutorial o `BeginStep` põe `Time.timeScale = 0` em todo
    /// passo de espera, então `Time.time` não anda e o `ElapsedOnWord` sai CONGELADO — todos os
    /// eventos de um mesmo passo com o mesmo instante. Os caminhos que o tutorial exercita usam
    /// este. As fases de pesquisa rodam com escala 1, onde os dois coincidem.
    /// </summary>
    private float ElapsedOnWordUnscaled => Time.unscaledTime - wordStartTimeUnscaled;

    private string GameMode => ChasingLettersGameManager.Instance != null ? ChasingLettersGameManager.Instance.GameMode : "";

    [System.Serializable]
    private class StartSessionPayload
    {
        public int session_number;
        public string school_id;
        public string discipline;
        public string subarea;
        public int words_to_win;
        public int correct_letter_chance;
        public float min_spawn_time;
        public float max_spawn_time;
        public float treadmill_speed;
        public float player_speed;
        public float hint_display_time;
        public float hint_cooldown;
        public string word_difficulty;
        public string adjustment_system_type;
        public string game_mode;
        public string block_id;     // esta carga de cena (desambigua blocos da mesma aplicação)
        public string level;        // cena da fase: 2-Chasing_Letters, 3-Audio_Words, 5-Tutorial
        public string letter_pool;  // peças que a esteira pode produzir, separadas por vírgula
        public string app_version;  // Application.version
        public string build_guid;   // Application.buildGUID — vazio quando rodou no Editor
    }

    [System.Serializable]
    private class StartWordPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;
        public int word_length;
        public string source;
        public string game_mode;
        public string block_id;
        public string phase;        // treino | sondagem
    }

    [System.Serializable]
    private class LetterActionPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;
        public string letter;
        public string source;   // "belt", "table" ou "hand"
        public int slot;        // posição na palavra, ou -1
        public int action_index;
        public float time;
    }

    [System.Serializable]
    private class LetterSwapPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;
        public string letter;         // a que o aluno passou a carregar
        public string given_letter;   // a que ficou no lugar do alvo
        public string source;         // "belt" ou "table"
        public int slot;              // posição na palavra, ou -1
        public int action_index;
        public float time;
    }

    [System.Serializable]
    private class WordMistakePayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;
        public string submitted_word;
        public int mistake_number;
        public bool complete;   // false = entregou com mesas vazias
        public float time;
        public string block_id;
        public string phase;
    }

    [System.Serializable]
    private class HintUsedPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;
        public int hint_number;
        public float time;
        public float time_since_hint_available;
    }

    [System.Serializable]
    private class AudioReplayedPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;
        public int replay_number;
        public float time;
    }

    [System.Serializable]
    private class TutorialStrayKeyPayload
    {
        public int session_number;
        public string block_id;
        public int word_index;
        public string challenge_id;
        public string word;
        public int round_index;
        public int round_number;
        public string step;                // passo automático em que o toque aconteceu
        public string pressed_key;         // inclui "Mouse0" — o mouse é o controle padrão
        public float time;                 // segundos não escalados desde o início do passo
    }

    [System.Serializable]
    private class InteractionMissedPayload
    {
        public int session_number;
        public string block_id;
        public int word_index;
        public string challenge_id;
        public string word;
        public string phase;
        public float time;
    }

    [System.Serializable]
    private class TutorialWrongKeyPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;                // a letra da rodada do tutorial
        public int round_index;            // 0-based, cíclico no modo infinito
        public int round_number;           // rodadas concluídas, não cíclico
        public string step;                // TutorialStepKind em que o erro aconteceu
        public string requested_key;       // tecla que o passo pedia
        public string pressed_key;         // tecla que a criança apertou
        public int wrong_key_number;       // 1-based dentro do passo
        public float time;                 // segundos não escalados desde o início do passo
    }

    [System.Serializable]
    private class TutorialStepPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;                // a letra da rodada do tutorial
        public int round_index;            // 0-based, CÍCLICO no modo infinito (0,1,2,0,1,2...)
        public int round_number;           // rodadas concluídas, NÃO cíclico — é este que ordena
        public string step;                // TutorialStepKind
        public string requested_key;       // tecla pedida; "None" nos passos automáticos
        public bool awaits_input;          // false nos passos de áudio, auto-andar e entrega
        public float time;                 // segundos não escalados até a ação correta
        public int wrong_keys;             // teclas erradas antes de acertar
        public string wrong_keys_pressed;  // quais, em ordem, separadas por vírgula
        public bool key_already_held;      // a tecla certa já estava segurada: `time` não vale
        public bool aborted;               // passo terminou SEM resposta; não é acerto
    }

    [System.Serializable]
    private class WordCompletedPayload
    {
        public int session_number;
        public int word_index;
        public string challenge_id;
        public string word;
        public int mistakes;
        public int hints;
        public int useful_letters_saved;
        public int useful_letters_burned;
        public int actions;
        public float time;
        public bool first_try;
        public int audio_replays;
        public string block_id;
        public string phase;
    }

    [System.Serializable]
    private class FinishSessionPayload
    {
        public int session_number;
        public int words_completed;
        public int total_mistakes;
        public float total_time;
        public string block_id;
    }
}
