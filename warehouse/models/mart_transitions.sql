-- Which emotion follows which: the other speaker's previous turn (cross) or one's own (self).
with gold as (
    select split, 'gold' as source, dialog_key, turn, speaker, emotion as label from {{ ref('stg_turns') }}
    union all
    select 'test', 'model', dialog_key, turn, speaker, pred from {{ ref('int_turns_scored') }}
),
lagged as (
    select *,
        lag(label) over (partition by source, dialog_key order by turn)          as prev_any,
        lag(speaker) over (partition by source, dialog_key order by turn)        as prev_speaker,
        lag(label) over (partition by source, dialog_key, speaker order by turn) as prev_self
    from gold
)
select split, source, 'cross' as kind, prev_any as from_label, label as to_label, count(*) as n
from lagged where prev_any is not null and prev_speaker <> speaker
group by all
union all
select split, source, 'self', prev_self, label, count(*)
from lagged where prev_self is not null
group by all
order by split, source, kind, from_label, to_label
