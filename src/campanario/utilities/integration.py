from pathlib import Path
from campanario.utilities.service import UtilityService, OPERATIONS, WRITE

_SERVICE = None

def service(base:Path|None=None):
 global _SERVICE
 if base is not None:return UtilityService(base)
 if _SERVICE is None:
  from campanario.config import get_settings
  s=get_settings();_SERVICE=UtilityService(s.data_dir/s.memory_environment/'utilidades')
 return _SERVICE
