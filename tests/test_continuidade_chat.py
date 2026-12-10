from pathlib import Path
import importlib.util


def test_handoff_is_regenerable_and_contains_core_goals():
    root = Path(__file__).resolve().parents[1]
    path = root / 'tools' / 'maintenance' / 'ATUALIZAR_CONTINUIDADE.py'
    spec = importlib.util.spec_from_file_location('campanario_continuidade', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    content = module.build_handoff()
    for required in ('Ponto Zero', 'Todd', 'Morgana', 'pesquisa web', 'desenvolvimento', 'memoria'):
        assert required.lower() in content.lower()
    assert '.env,' in content
