-- Model output for the test split (8-bit ONNX DistilRoBERTa, two turns of context).
select
    dialog_id as dialog_no, turn, gold as gold_in_file, pred, text as text_in_file,
    p_neutral, p_anger, p_disgust, p_fear, p_joy, p_sadness, p_surprise
from raw.predictions
