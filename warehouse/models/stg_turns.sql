-- One row per turn. DailyDialog alternates speakers, so the speaker is the turn's parity.
with ok as (
    select * from {{ ref('stg_dialogues') }}
    where dialog_key not in (select dialog_key from {{ ref('quarantine_dialogues') }})
)
select
    dialog_key, split, dialog_no,
    i - 1                                       as turn,
    case when (i - 1) % 2 = 0 then 'A' else 'B' end as speaker,
    turns[i]                                    as text,
    ['neutral', 'anger', 'disgust', 'fear', 'joy', 'sadness', 'surprise'][emotion_codes[i] + 1] as emotion,
    ['inform', 'question', 'directive', 'commissive'][act_codes[i]]                           as act
from ok, unnest(range(1, len(turns) + 1)) as r(i)
