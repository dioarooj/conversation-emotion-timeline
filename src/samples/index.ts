// Made-up example transcripts so people can try the app without their own data.
// They are written in the plain "Speaker: text" format the app reads.

export const SAMPLES: { name: string; description: string; text: string }[] = [
  {
    name: "Robot quiz session",
    description: "A participant plays a quiz with a social robot. Things go wrong, then recover.",
    text: `[00:00:02] Furhat: Hello! Thanks for coming in today. I'm going to ask you some quiz questions.
[00:00:07] Participant: Okay, sounds good.
[00:00:10] Furhat: First question. What is the capital of Australia?
[00:00:15] Participant: Sydney?
[00:00:18] Furhat: Not quite. It's Canberra.
[00:00:21] Participant: Oh no, I always get that one wrong.
[00:00:25] Furhat: Don't worry, lots of people do. Next one. How many legs does a spider have?
[00:00:30] Participant: Eight!
[00:00:32] Furhat: Correct! Well done.
[00:00:34] Participant: Yes! Finally.
[00:00:38] Furhat: Question three. Which planet is closest to the sun?
[00:00:46] Participant: Hmm. Can you repeat that?
[00:00:49] Furhat: I'm sorry, I didn't understand. Could you say that again?
[00:00:53] Participant: I asked you to repeat the question.
[00:00:57] Furhat: I'm sorry, I didn't understand. Could you say that again?
[00:01:01] Participant: Seriously? This is so annoying, it keeps doing that.
[00:01:06] Experimenter: Sorry about that, let me restart the question.
[00:01:15] Furhat: Which planet is closest to the sun?
[00:01:18] Participant: Mercury.
[00:01:20] Furhat: That's right! You're on a roll.
[00:01:23] Participant: Wow, I didn't expect to know that. That's great.
[00:01:27] Furhat: Last question. Are you ready?
[00:01:29] Participant: I'm a bit nervous, I don't want to ruin my score.
[00:01:33] Furhat: What is the largest ocean on Earth?
[00:01:36] Participant: The Pacific!
[00:01:38] Furhat: Correct! You got four out of five. Congratulations!
[00:01:42] Participant: Amazing, thank you! That was really fun.`,
  },
  {
    name: "Group storytelling",
    description: "Two people and a robot make up a story together.",
    text: `Robot: Let's make up a story together. Once upon a time, there was a small dragon.
Alex: The dragon lived in a cave full of old books.
Sam: But one day the cave flooded and all the books were ruined.
Alex: Oh no, that's so sad. The poor dragon cried for days.
Robot: Then a stranger knocked on the cave door.
Sam: It was a giant spider! The dragon was terrified.
Alex: Ew, I hate spiders. That's disgusting.
Robot: The spider said: don't be afraid, I'm here to help.
Sam: Wait, what? A friendly spider? I didn't see that coming.
Alex: The spider wove a new library out of silk.
Robot: The dragon was so happy that it threw a party for the whole forest.
Sam: That's a lovely ending. I really enjoyed that.
Alex: Me too, that was great fun!`,
  },
];
