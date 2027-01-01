-- BigQuery version of models/stg_dialogues.sql. Arrays in BigQuery cannot hold NULL and a NULL
-- array is stored as an empty one, so a code that is not a number becomes -1 (caught by the
-- quarantine as "outside 0-6") and a missing label line becomes an empty array.
select
    t.split,
    t.line_no                                                              as dialog_no,
    concat(t.split, '-', lpad(cast(t.line_no as string), 5, '0'))          as dialog_key,
    array(select trim(x) from unnest(split(t.line, '__eou__')) as x with offset o
          where trim(x) <> '' order by o)                                  as turns,
    if(e.line is null, [],
       array(select ifnull(safe_cast(x as int64), -1) from unnest(split(trim(e.line), ' ')) as x with offset o order by o)) as emotion_codes,
    if(a.line is null, [],
       array(select ifnull(safe_cast(x as int64), -1) from unnest(split(trim(a.line), ' ')) as x with offset o order by o)) as act_codes,
    to_hex(md5(lower(regexp_replace(trim(t.line), r'\s+', ' '))))         as content_hash
from raw.dd_text t
left join raw.dd_emotion e using (split, line_no)
left join raw.dd_act a using (split, line_no)
