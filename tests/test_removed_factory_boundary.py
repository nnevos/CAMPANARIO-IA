"""Guard the user-requested removal of the abandoned automation experiment."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_experimental_factory_files_removed():
    for rel in (
        'src/campanario/renpy_factory',
        'src/campanario/web/renpy_factory.html',
        'tools/windows/ABRIR_FABRICA_RENPY.bat',
        'docs/manual/31_FABRICA_RENPY.md',
        'tests/test_renpy_factory.py',
    ):
        assert not (ROOT / rel).exists(), rel
    assert not list((ROOT / 'docs/adr').glob('*renpy*'))
