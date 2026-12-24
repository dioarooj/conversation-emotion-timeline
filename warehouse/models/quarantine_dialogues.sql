-- Dialogues that cannot be split into turns safely are kept out of every model below.
select dialog_key, split, reason
from (
    select dialog_key, split,
        case
            when emotion_codes is null then 'no emotion line'
            when act_codes is null then 'no act line'
            when len(turns) <> len(emotion_codes) then 'turn count differs from emotion labels'
            when len(turns) <> len(act_codes) then 'turn count differs from act labels'
            when len(list_filter(emotion_codes, lambda x: x is null or x not between 0 and 6)) > 0
                then 'emotion code outside 0-6'
            when len(list_filter(act_codes, lambda x: x is null or x not between 1 and 4)) > 0 then 'act code outside 1-4'
        end as reason
    from {{ ref('stg_dialogues') }}
)
where reason is not null
