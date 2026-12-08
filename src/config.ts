// Settings for the app. Change MODEL_ID if your model lives somewhere else on the Hugging Face Hub.
export const MODEL_ID = "Aro231/emotion-in-dialogue";
export const GITHUB_URL = "https://github.com/dioarooj/conversation-emotion-timeline";

// The seven labels the model can predict, with a colour and emoji for each.
// The emoji is shown next to the colour everywhere, so the colour is never the only cue.
export const EMOTIONS: Record<string, { emoji: string; color: string }> = {
  neutral: { emoji: "😐", color: "#8a8f9c" },
  joy: { emoji: "😄", color: "#e0a100" },
  surprise: { emoji: "😮", color: "#d9480f" },
  sadness: { emoji: "😢", color: "#3b6fd6" },
  anger: { emoji: "😠", color: "#d6336c" },
  fear: { emoji: "😨", color: "#7048e8" },
  disgust: { emoji: "🤢", color: "#2f9e44" },
};
