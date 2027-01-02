-- BigQuery version of models/quarantine_dialogues.sql (see stg_dialogues.sql for the -1 and empty-array rules).
select dialog_key, split, reason
from (
    select dialog_key, split,
        case
            when array_length(emotion_codes) = 0 then 'no emotion line'
            when array_length(act_codes) = 0 then 'no act line'
            when array_length(turns) <> array_length(emotion_codes) then 'turn count differs from emotion labels'
            when array_length(turns) <> array_length(act_codes) then 'turn count differs from act labels'
            when exists(select 1 from unnest(emotion_codes) as x where x not between 0 and 6) then 'emotion code outside 0-6'
            when exists(select 1 from unnest(act_codes) as x where x not between 1 and 4) then 'act code outside 1-4'
        end as reason
    from {{ ref('stg_dialogues') }}
)
where reason is not null
