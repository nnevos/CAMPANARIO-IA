from pathlib import Path


def test_root_is_intentionally_small_and_operational() -> None:
    root = Path(__file__).resolve().parents[1]
    forbidden = {
        "BEHAVIORAL_FOUNDATION_PLAN.md", "CHANGELOG.md", "PHASE2_CONTEXT_MANAGER_PLAN.md",
        "RECOVERY.md", "REFACTOR_CHECKPOINT.md", "ABRIR_MANUAL.bat", "AJUSTAR_VELOCIDADE_VOZ.bat", "COMPARAR_MODELOS.bat",
        "CONSULTAR_ULTIMO_TESTE.bat", "INICIAR_CAMPANARIO.bat", "TESTAR_COMPORTAMENTO.bat",
        "TESTAR_COMPORTAMENTO_MEGA.bat", "TROCAR_MODELO.bat", "TESTAR_AGENTES.bat",
    }
    assert not any((root / name).exists() for name in forbidden)
    assert (root / "CAMPANARIO.bat").exists()
    # R2.12 archive snapshot contains no docs/history checkout. Validate the
    # authoritative recovery/security materials actually included in this ZIP.
    assert (root / "docs/operations/FAILSAFE_V9_CEREBROS.md").is_file()
    assert (root / "docs/governance/MANUAL_TECNICO_VIVO.md").is_file()


def test_transient_artifacts_are_ignored_by_project_policy() -> None:
    root = Path(__file__).resolve().parents[1]
    ignored = (root / ".gitignore").read_text(encoding="utf-8")
    for marker in (".venv/", ".pytest_cache/", "test_reports/", ".env"):
        assert marker in ignored
