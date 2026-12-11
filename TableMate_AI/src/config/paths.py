"""Shared dataset paths; no copying or rewriting input data."""
import os
from pathlib import Path
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / '.env')

def resolve_data_dir():
    rag = os.getenv('TABLEMATE_DATA_DIR')
    vision = os.getenv('VISION_DATA_DIR')
    result = Path(rag or vision or ROOT / 'data/preprocessed').expanduser().resolve()
    if rag and vision and Path(vision).expanduser().resolve() != result:
        raise ValueError('TABLEMATE_DATA_DIR and VISION_DATA_DIR must refer to the same directory')
    return result

DATA_DIR = resolve_data_dir()

def aihub_path():
    return next((DATA_DIR / n for n in ('aihub_preprocessed.csv', 'aihub_menu_korean_clean.csv') if (DATA_DIR / n).is_file()), DATA_DIR / 'aihub_preprocessed.csv')
