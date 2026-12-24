-- One row per dialogue line of the release, all three files joined by line number.
select
    t.split,
    t.line_no                                                     as dialog_no,
    t.split || '-' || lpad(t.line_no::varchar, 5, '0')            as dialog_key,
    list_filter(list_transform(string_split(t.line, '__eou__'), lambda x: trim(x)), lambda x: x <> '') as turns,
    list_transform(string_split(trim(e.line), ' '), lambda x: try_cast(x as integer))           as emotion_codes,
    list_transform(string_split(trim(a.line), ' '), lambda x: try_cast(x as integer))           as act_codes,
    md5(lower(regexp_replace(trim(t.line), '\s+', ' ', 'g')))     as content_hash
from raw.dd_text t
left join raw.dd_emotion e using (split, line_no)
left join raw.dd_act a using (split, line_no)
