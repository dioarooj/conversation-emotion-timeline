-- Test turns with gold labels from the release and the model's probabilities.
select
    t.dialog_key, t.dialog_no, t.turn, t.speaker, t.text, t.emotion as gold, p.pred,
    p.gold_in_file, p.text_in_file,
    p.p_neutral, p.p_anger, p.p_disgust, p.p_fear, p.p_joy, p.p_sadness, p.p_surprise,
    case t.emotion when 'joy' then 1.0 when 'anger' then -1.0 when 'disgust' then -1.0
                   when 'fear' then -1.0 when 'sadness' then -1.0 else 0.0 end            as valence_gold,
    p.p_joy - p.p_anger - p.p_disgust - p.p_fear - p.p_sadness                         as valence_soft,
    case p.pred when 'joy' then 1.0 when 'anger' then -1.0 when 'disgust' then -1.0
                when 'fear' then -1.0 when 'sadness' then -1.0 else 0.0 end               as valence_hard,
    case when t.emotion = 'neutral' then 0.0 else 1.0 end                              as intensity_gold,
    1.0 - p.p_neutral                                                                  as intensity_soft,
    case when p.pred = 'neutral' then 0.0 else 1.0 end                                 as intensity_hard,
    o.in_train
from {{ ref('stg_turns') }} t
join {{ ref('stg_predictions') }} p on t.split = 'test' and t.dialog_no = p.dialog_no and t.turn = p.turn
join {{ ref('int_split_overlap') }} o on o.dialog_key = t.dialog_key
