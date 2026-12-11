/// <summary>
/// Fase de sílabas. É a fase de escuta com sílabas no lugar de letras — a criança ouve `BA`,
/// pega `B` e `A` na esteira e monta nas mesas.
///
/// Por isso esta classe não tem lógica nenhuma: a <see cref="AudioWordChallengeSource"/> já
/// quebra a palavra em peças, já monta o pool da esteira a partir das palavras da sessão mais
/// os <c>distractorLetters</c>, e o <c>DeliverTablesManager</c> já escolhe as mesas pela
/// paridade do tamanho — duas mesas para uma sílaba de duas letras, sem ajuste nenhum.
///
/// O que ela acrescenta é só o <c>game_mode</c>, e isso não é cosmético: o tradutor de eventos
/// do adapt2learn (`app/igplato/letters.py`) filtra por <c>audio_word</c> para montar os pares
/// de letra do Learner Model. Sem um modo próprio, cada rodada de sílaba entraria lá como se
/// fosse rodada de letra, e `BA` viraria um par de letras que ninguém comparou.
/// </summary>
public class SyllableChallengeSource : AudioWordChallengeSource
{
    public override string GameMode => "audio_syllable";
}
