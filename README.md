# Conversation Emotion Timeline

Upload a conversation transcript and see how each speaker's emotions change over the conversation.
Built for human-robot interaction (HRI) research: after a user study with a social robot such as
Furhat, load the session transcript to find where participants got frustrated, surprised or happy,
and how that lines up with what the robot said.

Everything runs in the browser. The transcript never leaves your computer, which matters for
study data.

**Try it live:** [huggingface.co/spaces/Aro231/conversation-emotion-timeline](https://huggingface.co/spaces/Aro231/conversation-emotion-timeline)

## What it does

- Reads a transcript in `Speaker: text` format (timestamps like `[00:01:23]` optional) or a CSV
  with `speaker,text` columns.
- Labels every turn with one of seven emotions (Ekman's six basic emotions plus neutral) using my
  [emotion-in-dialogue](https://github.com/dioarooj/emotion-in-dialogue) model, with the previous
  two turns as context, the same way the model was trained.
- Shows an **emotion timeline**: one lane per speaker, one bar per turn. Bar colour is the most
  likely emotion, bar height is how emotional the turn is (the probability it is not neutral).
  Hover a bar to read the turn, click it to jump to it in the table.
- Shows a **per-speaker summary** of how often each emotion appears.
- Exports a **CSV** with every emotion's probability for every turn, ready for R, pandas or a
  spreadsheet, so sessions and study conditions can be compared.

## The model

DistilRoBERTa fine-tuned on DailyDialog, 78% accuracy on the DailyDialog test set. It is hosted on
the Hugging Face Hub as [Aro231/emotion-in-dialogue](https://huggingface.co/Aro231/emotion-in-dialogue)
and runs in the browser through [Transformers.js](https://huggingface.co/docs/transformers.js) as an
8-bit quantised ONNX file (about 80 MB, downloaded once and then cached).

Limitations: the model reads only the words, not tone of voice or facial expression. It was trained
on written everyday dialogue, so spoken transcripts and robot dialogue are out of its training
domain. Most conversation is neutral, so it is cautious and often labels mild emotions as neutral.
On the robot quiz example, for instance, "This is so annoying" comes out as surprise rather
than anger, and "I'm a bit nervous" as neutral rather than fear. Treat the output as a starting
point for analysis, not ground truth.

## Run it locally

You need [Node.js](https://nodejs.org) (the LTS version).

```bash
npm install
npm run dev
```

Then open the address it prints (usually http://localhost:5173).

`npm run build` makes a static site in `dist/` that can be hosted anywhere, such as GitHub Pages or a
static Hugging Face Space.

## How the code is organised

| File | What it does |
|------|--------------|
| `src/transcript/parse.ts` | Turns the pasted text or CSV into a list of turns |
| `src/model/worker.ts` | Loads the model and classifies turns in a background thread, so the page never freezes |
| `src/model/useClassifier.ts` | Connects the page to the worker and collects results as they arrive |
| `src/analysis.ts` | Per-speaker summaries and the CSV export |
| `src/components/Timeline.tsx` | The timeline chart, drawn with plain SVG |
| `src/components/SpeakerSummary.tsx` | The per-speaker bars |
| `src/components/TurnTable.tsx` | The turn-by-turn table |
| `src/samples/index.ts` | Two made-up example transcripts |

Built with React, TypeScript, Vite and Transformers.js.

## License

MIT
