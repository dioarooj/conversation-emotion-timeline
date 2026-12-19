# Can emotion dynamics be measured from a classifier's output?

The app reports two measures from affective science for every session:

- **Emotional inertia**: how much a speaker's emotional state carries over to their own next turn.
- **Emotional contagion**: how much a speaker's state follows the other person's previous turn.

Both are correlations of turn **valence** (P(joy) minus the probability of anger, disgust, fear
and sadness) with an earlier turn. Before anyone uses these numbers in a user study, they
should be checked against human labels. This folder does that on DailyDialog, where every turn
of 1,000 test conversations (7,740 turns) has a human emotion label and the app's own model has
made a prediction.

```bash
pip install -r research/requirements.txt
cd research
python validate.py            # gold labels vs the app's model (about 1 minute on a CPU)
python context_ablation.py    # does context in the classifier create contagion? (about 2 minutes)
python -m pytest              # Python tests; the same fixture is checked by the TypeScript tests
```

All numbers below are from these scripts, on a CPU. Results: [`results/validation.json`](results/validation.json),
[`results/context_ablation.json`](results/context_ablation.json).

## 1. Pooled over all conversations

Correlation with the previous turn, with 95% bootstrap intervals over conversations (1,000 resamples).

| Measure | Human labels | Model probabilities | Model top label |
|---|---|---|---|
| Valence contagion | 0.41 [0.36, 0.46] | 0.46 [0.42, 0.48] | 0.36 [0.32, 0.39] |
| Valence inertia | 0.48 [0.43, 0.52] | 0.42 [0.39, 0.45] | 0.31 [0.27, 0.34] |
| Intensity contagion | 0.35 [0.31, 0.40] | 0.38 [0.35, 0.41] | 0.29 [0.26, 0.32] |
| Intensity inertia | 0.41 [0.36, 0.45] | 0.33 [0.30, 0.36] | 0.22 [0.19, 0.25] |

![Validation of the dynamics measures](results/dynamics_validation.png)

Using the model's probabilities, as the app does, gets close to the human-label values. Using only
its top label underestimates every measure, because most mild emotions become "neutral".

The transition structure is also recovered: the matrices of "previous turn's emotion → reply's
emotion" from human labels and from predictions correlate at 0.97 (rows with at least 20 turns).
The model over-predicts emotion after a neutral turn (22% of replies vs 13% in the human labels).

## 2. Most of that is shared mood, not turn-to-turn contagion

The pooled numbers mix two things: some conversations are happier than others, and within a
conversation one turn may follow the last. Shuffling the turns within each conversation (red lines
in the figure) keeps the first and destroys the second, and still leaves correlations of 0.26 to
0.31. Centering valence within each conversation isolates the turn-to-turn part:

| Within a conversation | Human labels | Model probabilities | Model top label |
|---|---|---|---|
| Valence contagion | **0.01** [-0.06, 0.07] | 0.11 [0.06, 0.15] | 0.05 [0.02, 0.09] |
| Valence inertia | **0.12** [0.07, 0.18] | 0.08 [0.04, 0.11] | 0.01 [-0.03, 0.04] |

With human labels, DailyDialog shows no turn-to-turn contagion of valence once mood is accounted
for, but a small inertia: speakers stay in their own state more than they mirror the other person.
The app's model finds contagion that the human labels do not show.

## 3. The context the model reads creates contagion

A likely cause: the model labels each turn while reading the two previous turns, so the other
person's words leak into the prediction. To test this, the same TF-IDF + logistic regression
classifier was trained on DailyDialog with 0, 1 or 2 previous turns as extra features:

| Classifier | Emotions-only macro-F1 | Within-conversation valence contagion | Within-conversation valence inertia |
|---|---|---|---|
| Human labels | | 0.01 | 0.12 |
| No context | 0.357 | -0.02 | -0.05 |
| 1 previous turn | 0.390 | 0.16 | -0.03 |
| 2 previous turns | 0.388 | 0.19 | 0.07 |

Context improves classification by about 0.03 macro-F1, and at the same time manufactures
contagion of 0.16 to 0.19 where human labels show none. Accuracy and validity pull in different
directions here: **to measure contagion, classify each turn without context**. The app now warns
about this when context is switched on. Without context, inertia is underestimated instead, so
no single setting recovers both measures; inertia is better read from the context model.

## 4. Single sessions

For one conversation, how well do the model's numbers match the human labels? Spearman correlation
across conversations:

| Per-conversation measure | Agreement with human labels |
|---|---|
| Mean valence (1,000 conversations) | 0.68 |
| Mean intensity (1,000 conversations) | 0.59 |
| Valence contagion (176 conversations with 10 or more turns) | 0.43 |

Session averages are usable for comparing conditions. Contagion in a single short session is noisy
and should be aggregated over sessions, which is what the app's note says.

## Limitations

DailyDialog is written dialogue between two people, with one emotion label per turn and mostly
neutral turns. Spoken human-robot interaction may behave differently. The predictions used in
sections 1, 2 and 4 come from the app's DistilRoBERTa model with two turns of context; section 3
uses a simpler classifier so that context can be varied while everything else stays fixed.
