-- Pooled emotional contagion (cross-speaker lag 1) and inertia (same speaker's previous turn),
-- for gold labels, model probabilities (soft) and the model's top label (hard). "within" centres
-- each conversation first, which removes differences in overall mood between conversations.
-- Correlations are rounded to 12 decimals: DuckDB aggregates in parallel, and the summation order
-- changes the last bits of a float, which would make two builds of the same data differ.
with long as (
    select dialog_key, turn, speaker, 'valence' as measure, 'gold' as source, valence_gold as x from {{ ref('int_turns_scored') }}
    union all select dialog_key, turn, speaker, 'valence', 'soft', valence_soft from {{ ref('int_turns_scored') }}
    union all select dialog_key, turn, speaker, 'valence', 'hard', valence_hard from {{ ref('int_turns_scored') }}
    union all select dialog_key, turn, speaker, 'intensity', 'gold', intensity_gold from {{ ref('int_turns_scored') }}
    union all select dialog_key, turn, speaker, 'intensity', 'soft', intensity_soft from {{ ref('int_turns_scored') }}
    union all select dialog_key, turn, speaker, 'intensity', 'hard', intensity_hard from {{ ref('int_turns_scored') }}
),
centred as (
    select *, x - avg(x) over (partition by measure, source, dialog_key) as xc from long
),
lagged as (
    select *,
        lag(x)  over w_any  as x_prev_any,  lag(xc) over w_any  as xc_prev_any,
        lag(speaker) over w_any as prev_speaker,
        lag(x)  over w_self as x_prev_self, lag(xc) over w_self as xc_prev_self
    from centred
    window w_any  as (partition by measure, source, dialog_key order by turn),
           w_self as (partition by measure, source, dialog_key, speaker order by turn)
)
select measure, source, 'contagion' as kind,
       round(corr(x, x_prev_any), 12) as r, round(corr(xc, xc_prev_any), 12) as within_r, count(*) as pairs
from lagged where x_prev_any is not null and prev_speaker <> speaker
group by measure, source
union all
select measure, source, 'inertia', round(corr(x, x_prev_self), 12), round(corr(xc, xc_prev_self), 12), count(*)
from lagged where x_prev_self is not null
group by measure, source
order by measure, kind, source
