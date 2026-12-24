-- Model quality on test dialogues that also occur in the training split versus the rest.
-- Macro-F1 over the six emotions (neutral excluded), as reported in emotion-in-dialogue.
with labels as (select unnest(['anger', 'disgust', 'fear', 'joy', 'sadness', 'surprise']) as label),
per_class as (
    select t.in_train, l.label,
        sum(case when t.pred = l.label and t.gold = l.label then 1 else 0 end) as tp,
        sum(case when t.pred = l.label and t.gold <> l.label then 1 else 0 end) as fp,
        sum(case when t.pred <> l.label and t.gold = l.label then 1 else 0 end) as fn
    from {{ ref('int_turns_scored') }} t cross join labels l
    group by t.in_train, l.label
)
select s.in_train, s.dialogues, s.turns, s.accuracy, f.macro_f1_emotions
from (
    select in_train, count(distinct dialog_key) as dialogues, count(*) as turns,
           round(avg(case when pred = gold then 1.0 else 0.0 end), 12) as accuracy
    from {{ ref('int_turns_scored') }} group by in_train
) s
join (
    select in_train, round(avg(case when 2 * tp + fp + fn = 0 then 0 else 2.0 * tp / (2 * tp + fp + fn) end), 12) as macro_f1_emotions
    from per_class group by in_train
) f using (in_train)
order by in_train
