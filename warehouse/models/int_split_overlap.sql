-- Does a validation or test dialogue also occur, word for word, in the training split?
with train as (select distinct content_hash from {{ ref('stg_dialogues') }} where split = 'train')
select d.dialog_key, d.split, d.dialog_no, d.content_hash in (select content_hash from train) as in_train
from {{ ref('stg_dialogues') }} d
where d.split <> 'train'
