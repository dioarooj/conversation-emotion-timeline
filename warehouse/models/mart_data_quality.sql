-- One row per split: size, exact duplicates inside the split, and overlap with train.
with d as (select split, content_hash from {{ ref('stg_dialogues') }}),
dup as (
    select split, sum(n - 1) as duplicates_within_split
    from (select split, content_hash, count(*) as n from d group by all) group by split
)
select d.split,
       count(*) as dialogues,
       (select count(*) from {{ ref('stg_turns') }} t where t.split = d.split) as turns,
       any_value(dup.duplicates_within_split) as duplicates_within_split,
       case when d.split = 'train' then null else
           (select count(*) from {{ ref('int_split_overlap') }} o where o.split = d.split and o.in_train) end as also_in_train,
       (select count(*) from {{ ref('quarantine_dialogues') }} q where q.split = d.split) as quarantined
from d join dup using (split)
group by d.split
order by case d.split when 'train' then 0 when 'validation' then 1 else 2 end
