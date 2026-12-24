select split, emotion, count(*) as turns,
       round(count(*) / sum(count(*)) over (partition by split), 4) as share
from {{ ref('stg_turns') }}
group by split, emotion
order by split, turns desc
