-- BigQuery version of models/mart_data_quality.sql: the per-split counts are joined instead of
-- computed in correlated subqueries.
with d as (select split, content_hash from {{ ref('stg_dialogues') }}),
dup as (
    select split, sum(n - 1) as duplicates_within_split
    from (select split, content_hash, count(*) as n from d group by split, content_hash) group by split
),
t as (select split, count(*) as n from {{ ref('stg_turns') }} group by split),
o as (select split, countif(in_train) as n from {{ ref('int_split_overlap') }} group by split),
q as (select split, count(*) as n from {{ ref('quarantine_dialogues') }} group by split)
select d.split,
       count(*) as dialogues,
       any_value(ifnull(t.n, 0)) as turns,
       any_value(dup.duplicates_within_split) as duplicates_within_split,
       if(d.split = 'train', null, any_value(ifnull(o.n, 0))) as also_in_train,
       any_value(ifnull(q.n, 0)) as quarantined
from d join dup using (split)
left join t using (split) left join o using (split) left join q using (split)
group by d.split
