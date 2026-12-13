import os
from pathlib import Path
from decouple import Config, RepositoryEnv

_env_path = Path(__file__).parent / '.env'
_config   = Config(RepositoryEnv(str(_env_path))) if _env_path.exists() else Config({})

API_URL  = _config('AA_API_URL',  default='http://localhost:8000').rstrip('/')
EMAIL    = _config('AA_EMAIL',    default='')
PASSWORD = _config('AA_PASSWORD', default='')
