# Chasing Letters

**A 3D educational game for children learning to read and write**, built in Unity and played in the browser (WebGL) inside the **Adapt2Learn** educational platform.

Developed as my **undergraduate research project (PIBIC/CNPq – Federal University of Uberlândia)**, which studies dynamic difficulty adjustment in educational games. Besides being a game, it is a research tool: every action the child takes becomes data that the platform stores for analysis.

<img width="1789" height="1003" alt="Chasing Letters main menu" src="<img width="1788" height="996" alt="image" src="https://github.com/user-attachments/assets/90b3c220-3dd0-417e-8243-3ceacd3c3da9" />" />

### ▶ [Play it in your browser]([https://leonardogabreu.itch.io/chasing-letters])

*Desktop browser recommended. Outside the platform, the game runs with its built-in word list and sends no data.*

---

## About the game

The child controls a robot in a kitchen. Boxes with letters ride along conveyor belts, and the goal is to build the requested word:

1. The level presents the challenge: a picture of a word, the sound of a letter, or the name of an animal.
2. The boxes arrive on the belts. The ones nobody picks up fall into the oven at the end of the line.
3. The child picks up letters, places them on the delivery tables in the right order, swaps the wrong ones and throws away the ones that don't fit.
4. At the delivery zone, the child submits the word. If it's right, the next one comes.

The loop is the same in all three levels. What changes is the type of challenge and the pieces that come down the belts.

## Levels

### Level 1 – Writing

The child sees a picture and builds the word letter by letter. Words come from the platform's API, chosen for each school, subject and topic. A hint button shows the word for a few seconds.

> 📸 **[Level 1: Writing]**
<img width="1789" height="1003" alt="image" src="https://github.com/user-attachments/assets/0c9d9d37-5169-43b5-be2d-adc205a18613" />

### Level 2 – Listening

A gramophone plays the sound of a vowel, and the child has to find the matching letter on the belts. A button replays the sound, and every replay is recorded as data.

> 📸 **[Level 2: Listening]**
<img width="1778" height="1003" alt="image" src="https://github.com/user-attachments/assets/9cdcf5bd-6024-49d5-be1f-d70a8f6ea4f0" />


### Level 3 – Picture and Listening

Made for children who can't read yet. The game says the name of an animal, and the child delivers the matching picture. Each box carries a whole picture instead of a letter.

> 📸 **[Level 3: Seeing and Listening]**
<img width="1778" height="1003" alt="image" src="https://github.com/user-attachments/assets/053dacbb-0555-443c-a3fb-7da3224a32c7" />

---

## What I built

### An architecture that welcomes new levels

- **Persistent `Core` scene + additively loaded levels.** The game managers (game cycle, data collection, hints, delivery) live in `Core`, and each level brings only what belongs to it.
- **Pluggable challenge sources.** Each level's rules are a separate component (`WordImageChallengeSource`, `AudioWordChallengeSource`, `AudioImageChallengeSource`), and the rest of the game (belts, tables, delivery) doesn't know which level is running. Level 3 inherits Level 2's audio source and only changes the type of piece.
- **Content in ScriptableObjects** (`WordData`, `AudioWord`, `DifficultyProfile`), editable in the Inspector without touching code.
- **Step-by-step refactoring:** the main managers were reorganized one at a time, each in its own pull request.

### Integration with a real platform

- **JavaScript ↔ Unity bridge** (`.jslib`) and a custom WebGL template that receive the authentication token (Firebase) and session parameters from the website.
- **A single HTTP client** with authentication, timeouts and retries with exponential backoff on network failures.
- **Persistent event queue:** each event is sent right away and in order, so a session abandoned halfway still leaves a record of what happened.
- **Words from the API** with the next round preloaded, validation (only letters the belts can produce, words that fit on the tables, no repeats) and a local word bank as a fallback when there is no session.
- **Backend contract documented** in [`docs/PLATFORM_INTEGRATION.md`](docs/PLATFORM_INTEGRATION.md) (in Portuguese).

### Data collection for research

- **11 event types**, from the start of the session to every letter picked up, placed, swapped or discarded.
- **Step-by-step trajectory:** with each letter's position and the order of actions, it's possible to reconstruct *how* the child built the word, not just whether they got it right.
- **Data split by level** (`game_mode`), so data from the three levels doesn't get mixed.
- **In-game monitor panel:** the monitors who accompany the children during test sessions record engagement, frustration and notes, which serve as a reference to validate the automatic metrics.   

### Dynamic difficulty adjustment (DDA)

The child's performance is measured in three groups, each adjusting its own parameters:

| Group | What it measures | What it adjusts |
| --- | --- | --- |
| **Skill** | Whether a useful letter came within reach and was caught or burned | Belt speed, time between boxes, robot speed |
| **Memory** | Hint usage and time until asking for one | Hint duration and cooldown |
| **Knowledge** | Wrong attempts, right and wrong letters placed | Chance of the right letter showing up, word difficulty |

Each metric has a target and a tolerance zone ("not too easy, not too hard"). Outside that zone, the group's parameters are corrected in proportion to the deviation. The mode is chosen by the platform's game: real-time adjustment or data collection only, for later analysis.

> **Current status:** this DDA is implemented but not in use. In the test sessions, adaptation happens through an agent on the platform that automatically chooses which words are drawn for each session.

### Gameplay and accessibility

- Click-to-move (NavMesh) or keyboard movement, chosen in the settings.
- Adjustable game speed.
- "INTERAGIR" (interact) prompt above interactive objects, swapping the carried letter, a gate opened by a button.
- Audio levels for children who can't read yet, with voices generated by text-to-speech.
- AI-generated 3D models, such as the gramophone, integrated into the game, and visual effects made with the Particle System.
- Fix for a WebGL crash (*memory access out of bounds*) caused by the object pools.

> 📸 **[ Settings ]**
<img width="1788" height="996" alt="image" src="https://github.com/user-attachments/assets/4a6cdacd-caa8-49c8-80d3-829847283f94" />

---

## What I developed along the way

- **Learning to program, especially object-oriented programming:** this is the project that taught me programming. It's where I learned to use abstract classes and inheritance (`AudioImageChallengeSource` extends `AudioWordChallengeSource`, which implements the abstract `ChallengeSource`), events to connect the managers, singletons and ScriptableObjects.
- **Working with changing requirements:** new levels requested by my advisor on short deadlines, fitted into the architecture without rewriting what already worked.
- **Collaborating with the backend developer:** agreeing on API contracts, keeping field names that the stored data already depends on, and documenting what the game sends.
- **Designing for research:** deciding what to measure, how to measure it without noise (for example, ignoring letters that passed far from the robot) and how to validate the metrics.
- **Designing for children:** simple controls, audio instead of text, and monitors accompanying the children in every session.
- **Organizing work with Git:** one branch per feature, pull requests and refactoring in small steps.
- **Debugging on WebGL:** problems that only show up in the browser, such as memory and communication with JavaScript.

### How I used AI

AI was part of this project from the start, always as a learning aid: I used it to understand concepts, discuss design options, plan features and review my code. The code itself was written by me. Since this was the project where I learned to program, that was the point: using AI to learn faster, not to skip the learning.

---

## Tech stack

Unity 6 (6000.4) · C# · URP · Input System · AI Navigation (NavMesh) · TextMesh Pro · WebGL · JavaScript (jslib) · REST API · Firebase Auth

## Running the project

1. Open the project in **Unity 6000.4.1f1**.
2. Open the scene `Assets/Scenes/0-Main_Menu.unity` and press **Play**.
   In the Editor, without a platform session, the game uses the local words in `Assets/Resources/WordData`, and events are printed to the Console instead of being sent to the API.
3. To make the WebGL build for the platform, use the `PROJECT:Adapt2Learn` template (Player Settings). How to test against the API is described in [`docs/PLATFORM_INTEGRATION.md`](docs/PLATFORM_INTEGRATION.md).

The game's interface is in Portuguese, since it was made for Brazilian children.

## Project structure

```
Assets/
├── Scenes/
│   ├── 0-Main_Menu        menu, level select, settings, monitor panel
│   ├── Core               managers shared by all levels
│   ├── 2-Chasing_Letters  Level 1 – Writing
│   ├── 3-Audio_Words      Level 2 – Listening
│   └── 4-Audio_Images     Level 3 – Picture and Listening
└── Scripts/
    ├── 0-Main_Menu/
    ├── 2-Chasing_Letters_Scripts/
    │   ├── ChallengeSources/   each level's rules
    │   ├── Difficulty/         DDA and metrics
    │   └── Managers/           game cycle, data, delivery, hints, API
    └── Platform/          Adapt2Learn integration (reusable by other games)
```

## Credits

- **Development:** Leonardo Guimarães Abreu – [[LinkedIn](https://www.linkedin.com/in/leonardo-abreu-780588372/)] · [[Github](https://github.com/leonardogabreu)]
- **Advisor:** Matheus Prado Prandini - [[Github](https://github.com/matheus-prandini)]
- Undergraduate research project, PIBIC/CNPq – Federal University of Uberlândia