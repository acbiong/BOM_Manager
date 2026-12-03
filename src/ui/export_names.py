"""Local-time suffix shared by export suggestions and final file selection."""
from datetime import datetime
from pathlib import Path
import re

def timestamped(path,stamp=None):
    path=Path(path)
    stamp=stamp or datetime.now().strftime('%Y%m%d_%H%M')
    stem=re.sub(r'_\d{8}_\d{4}$','',path.stem)
    return str(path.with_name(stem+'_'+stamp+path.suffix))
