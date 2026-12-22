-- Study database for Conversation Emotion Timeline.
-- Plain SQL that runs on SQLite (default) and needs only small changes for PostgreSQL.

CREATE TABLE IF NOT EXISTS sessions (
  id          INTEGER PRIMARY KEY,
  study       TEXT    NOT NULL,
  participant TEXT    NOT NULL,
  condition   TEXT,
  label       TEXT,                       -- free name, e.g. "session 2"
  created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  n_turns     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_study ON sessions (study, participant);

CREATE TABLE IF NOT EXISTS turns (
  session_id INTEGER NOT NULL REFERENCES sessions (id) ON DELETE CASCADE,
  idx        INTEGER NOT NULL,             -- position in the conversation, from 0
  speaker    TEXT    NOT NULL,
  time       TEXT,                         -- timestamp as written in the transcript
  text       TEXT,                         -- NULL unless the client asked to store text
  top_label  TEXT    NOT NULL,
  p_neutral  REAL NOT NULL, p_anger   REAL NOT NULL, p_disgust  REAL NOT NULL,
  p_fear     REAL NOT NULL, p_joy     REAL NOT NULL, p_sadness  REAL NOT NULL,
  p_surprise REAL NOT NULL,
  valence    REAL NOT NULL,                -- P(joy) minus P(anger, disgust, fear, sadness)
  PRIMARY KEY (session_id, idx)
);
