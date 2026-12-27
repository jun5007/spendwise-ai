from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from spendwise.sample_data import create_sample_files

for path in create_sample_files(ROOT/"data"/"samples"):
    print(path)

