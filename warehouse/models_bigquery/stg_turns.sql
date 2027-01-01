-- BigQuery version of models/stg_turns.sql: arrays are indexed from 0 with offset().
with ok as (
    select * from {{ ref('stg_dialogues') }}
    where dialog_key not in (select dialog_key from {{ ref('quarantine_dialogues') }})
)
select
    dialog_key, split, dialog_no,
    i                                            as turn,
    if(mod(i, 2) = 0, 'A', 'B')                  as speaker,
    turns[offset(i)]                             as text,
    ['neutral', 'anger', 'disgust', 'fear', 'joy', 'sadness', 'surprise'][offset(emotion_codes[offset(i)])] as emotion,
    ['inform', 'question', 'directive', 'commissive'][offset(act_codes[offset(i)] - 1)]                  as act
from ok, unnest(generate_array(0, array_length(turns) - 1)) as i
