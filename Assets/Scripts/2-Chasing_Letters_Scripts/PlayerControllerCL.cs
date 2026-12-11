using TMPro;
using UnityEngine;
using UnityEngine.AI;

public class PlayerControllerCL : MonoBehaviour
{
    public bool isCarrying = false;
    public GameObject carriedLetter;
    public TMP_Text carriedLetterText;

    [Header("Interaction Settings")]
    public float interactionRadius = 1.5f;
    public LayerMask interactionLayer;

    [Header("Managers")]
    [SerializeField] private InteractionEffectManager interactionEffectManager;
    [Tooltip("Opcionais: se vazios, são resolvidos na cena. Usados para registrar a trajetória.")]
    public DataCollectionManager dataCollectionManager;
    public DeliverTablesManager deliverTablesManager;

    [Header("Interaction Prompt")]
    [SerializeField] private float promptCheckInterval = 0.1f;
    private float promptCheckTimer = 0f;

    [Header("Animator")]
    private Animator animator;
    private NavMeshAgent agent;
    private Vector3 lastPosition;
    private NearbyLetterTracker nearbyLetterTracker;

    void Start()
    {
        animator = GetComponent<Animator>();
        agent = GetComponent<NavMeshAgent>();
        lastPosition = transform.position;
        nearbyLetterTracker = GetComponent<NearbyLetterTracker>();

        if (dataCollectionManager == null)
        {
            dataCollectionManager = FindAnyObjectByType<DataCollectionManager>();
        }

        if (deliverTablesManager == null)
        {
            deliverTablesManager = FindAnyObjectByType<DeliverTablesManager>();
        }

        if (DifficultyManager.Instance != null)
        {
            ApplyDifficultyProfile(DifficultyManager.Instance.CurrentProfile);
        }
    }

    void OnEnable()
    {
        if (DifficultyManager.Instance != null)
        {
            DifficultyManager.Instance.onDifficultyChanged += ApplyDifficultyProfile;
        }
    }

    void OnDisable()
    {
        if (DifficultyManager.HasInstance)
        {
            DifficultyManager.Instance.onDifficultyChanged -= ApplyDifficultyProfile;
        }
    }

    private void ApplyDifficultyProfile(DifficultyProfile profile)
    {
        if (agent != null) agent.speed = profile.playerSpeed;
    }

    void Update()
    {
        // agent.velocity fica zerado quando o movimento vem de NavMeshAgent.Move (modo setas),
        // então a velocidade da animação é medida pelo deslocamento real.
        if (animator != null && Time.deltaTime > 0f)
        {
            animator.SetFloat("Speed", (transform.position - lastPosition).magnitude / Time.deltaTime);
        }
        lastPosition = transform.position;

        // No modo tutorial o TutorialDirector é o dono do input: ele chama
        // TryInteractWithClosest() no passo certo, e este Space concorreria com ele no mesmo frame.
        if (!TutorialDirector.IsActive && Input.GetKeyDown(KeyCode.Space) && GameCycleManager.Instance != null && GameCycleManager.Instance.currentGameState == GameStateCL.Playing)
        {
            TryInteractWithClosest();
        }

        if (interactionEffectManager == null) return;

        // Timer limiting the ammount of times it seeks for new interactibles, for better performance.
        promptCheckTimer += Time.deltaTime;
        if (promptCheckTimer >= promptCheckInterval)
        {
            promptCheckTimer = 0f;
            InteractibleEffectForNearest();
            nearbyLetterTracker?.SetNearbyLetters();
        }
    }

    private void InteractibleEffectForNearest()
    {
        InteractableCL interactible = GetClosestInteractible();
        interactionEffectManager.InteractionEffect(interactible);
    }

    /// <summary>
    /// Interage com o interactible mais próximo, se houver, e devolve se interagiu com algo.
    /// O TutorialDirector usa esse retorno para saber se o Space da criança valeu.
    /// </summary>
    public bool TryInteractWithClosest()
    {
        InteractableCL closestInteractable = GetClosestInteractible();

        // Apertou interagir sem nada ao alcance. Nenhuma fase registrava isso, e é um dos
        // pontos de quebra que a triagem precisa distinguir: "não entendeu a tarefa" e "não
        // chegou perto da caixa" produziam o mesmo silêncio no log.
        if (closestInteractable == null)
        {
            if (dataCollectionManager == null) dataCollectionManager = FindAnyObjectByType<DataCollectionManager>();
            dataCollectionManager?.RegisterInteractionMissed();
            return false;
        }

        ExecuteInteraction(closestInteractable);
        return true;
    }

    private InteractableCL GetClosestInteractible()
    {
        // Scans around the player
        Collider[] colliders = Physics.OverlapSphere(transform.position, interactionRadius, interactionLayer);

        InteractableCL closestInteractable = null;
        float closestDistance = Mathf.Infinity;

        foreach (Collider hitCollider in colliders)
        {
            InteractableCL interactable = hitCollider.GetComponent<InteractableCL>();
            if (interactable != null)
            {
                float distance = Vector3.Distance(transform.position, hitCollider.transform.position);
                if (distance < closestDistance)
                {
                    closestDistance = distance;
                    closestInteractable = interactable;
                }
            }
        }
        return closestInteractable;
    }

    private void ExecuteInteraction(InteractableCL interactable)
    {
        GameObject interactionObject = interactable.gameObject;

        switch (interactable.type)
        {
            case InteractableType.LetterBox:
            nearbyLetterTracker?.SetLetter(interactable);

            LetterStatus letterStatus = interactionObject.GetComponent<LetterStatus>();
                if (!isCarrying)
                {
                    string pickedFromBelt = CarryLetterBox(interactionObject, true);
                    letterStatus?.NotifyLetterDisabled(true);
                    dataCollectionManager?.RegisterLetterPicked(pickedFromBelt, "belt", -1);
                }
                else
                {
                    string handedToBelt = carriedLetterText != null ? carriedLetterText.text : null;
                    string takenFromBelt = SwapLetterBox(interactionObject);
                    letterStatus?.NotifyLetterDisabled(true);
                    dataCollectionManager?.RegisterLetterSwapped(takenFromBelt, handedToBelt, "belt", -1);
                }
                break;

            case InteractableType.Table:
            case InteractableType.Deliver:
                if (interactionObject.transform.childCount > 0)
                {
                    GameObject tableLetter = interactionObject.transform.GetChild(0).gameObject;
                    if (deliverTablesManager == null) deliverTablesManager = FindAnyObjectByType<DeliverTablesManager>();
                    int slot = deliverTablesManager != null ? deliverTablesManager.GetSlotIndex(interactionObject) : -1;

                    if (isCarrying && tableLetter.activeInHierarchy)
                    {
                        string handedToTable = carriedLetterText != null ? carriedLetterText.text : null;
                        string takenFromTable = SwapLetterBox(tableLetter);
                        dataCollectionManager?.RegisterLetterSwapped(takenFromTable, handedToTable, "table", slot);
                    }
                    else if (isCarrying && !tableLetter.activeInHierarchy)
                    {
                        string placed = DropLetterBox(interactionObject);
                        dataCollectionManager?.RegisterLetterPlaced(placed, slot);
                    }
                    else if (!isCarrying && tableLetter.activeInHierarchy)
                    {
                        string pickedFromTable = CarryLetterBox(interactionObject, false);
                        dataCollectionManager?.RegisterLetterPicked(pickedFromTable, "table", slot);
                    }
                }
                break;

            case InteractableType.Trash:
                if (isCarrying && carriedLetterText != null)
                {
                    dataCollectionManager?.RegisterLetterDiscarded(carriedLetterText.text);
                }

                if (carriedLetter != null)
                {
                    carriedLetter.SetActive(false);
                }
                isCarrying = false;
                if (animator != null)
                {
                    animator.SetBool("IsCarrying", false);
                }
                if (carriedLetterText != null)
                {
                    carriedLetterText.text = "";
                }
                break;

            case InteractableType.Hint:
                HintManager.Instance?.ShowHint();
                break;

            case InteractableType.Submit:
                SubmitZoneManager.Instance?.EvaluateWord();
                break;

            case InteractableType.InteractionButton:
                InteractionButtonController button = interactionObject.GetComponent<InteractionButtonController>();
                button?.Press();
                break;
        }
    }

    public string CarryLetterBox(GameObject targetObj, bool isFromSpawner)
    {
        if (carriedLetter == null || carriedLetterText == null) return null;

        GameObject targetBox = null;

        if (isFromSpawner)
        {
            targetBox = targetObj;
        }
        else if (targetObj.transform.childCount > 0)
        {
            targetBox = targetObj.transform.GetChild(0).gameObject;
        }

        if (targetBox == null) return null;

        InteractableCL targetInteractable = targetBox.GetComponent<InteractableCL>();
        TMP_Text targetBoxText = targetInteractable != null ? targetInteractable.LetterText : null;

        if (targetBoxText != null)
        {
            carriedLetterText.text = targetBoxText.text;
        }

        carriedLetter.SetActive(true);
        targetBox.SetActive(false);
        isCarrying = true;

        if (animator != null)
        {
            animator.SetBool("IsCarrying", true);
        }
       
        return carriedLetterText.text;
    }

    public string SwapLetterBox(GameObject targetObj)
    {
        if (carriedLetter == null || carriedLetterText == null) return null;

        InteractableCL targetInteractable = targetObj.GetComponent<InteractableCL>();
        TMP_Text targetBoxText = targetInteractable != null ? targetInteractable.LetterText : null;
        if (targetBoxText == null) return null;

        string previousCarriedLetter = carriedLetterText.text;
        carriedLetterText.text = targetBoxText.text;
        targetBoxText.text = previousCarriedLetter;

        return carriedLetterText.text;
    }

    public string DropLetterBox(GameObject targetObj)
    {
        if (targetObj.transform.childCount == 0) return null;

        GameObject interactionLetter = targetObj.transform.GetChild(0).gameObject;
        if (interactionLetter == null) return null;

        InteractableCL interactableCL = interactionLetter.GetComponent<InteractableCL>();
        TMP_Text interactionLetterText = interactableCL != null ? interactableCL.LetterText : null;

        if (interactionLetterText != null)
        {
            interactionLetterText.text = carriedLetterText.text;
        }

        string droppedLetter = carriedLetterText != null ? carriedLetterText.text : null;

        interactionLetter.SetActive(true);
        carriedLetter.SetActive(false);
        isCarrying = false;

        if (animator != null)
        {
            animator.SetBool("IsCarrying", false);
        }

        return droppedLetter;
    }
}