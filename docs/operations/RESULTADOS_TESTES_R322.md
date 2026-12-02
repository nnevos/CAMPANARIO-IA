# Resultados de testes — R3.22 (sobre a base R3.21)

Ambiente: sandbox Linux, Python 3.12. **Sem Windows, sem Ollama, sem Tesseract, sem o livro real de Ordem Paranormal.**

## Suítes novas (R3.16/R3.22)
39 aprovados, 1 pulado (imagem sem OCR só roda onde Tesseract está ausente): `test_r316_document_qa.py`,
`test_r316_tabelas_e_regressao_ocultista.py`, `test_r316_analise_dados.py`. Gabaritos lidos das fixtures
SINTÉTICAS rotuladas ou calculados de forma independente (nunca do conhecimento do modelo).

## Regressão geral
- Base R3.21 pura: **32 falhas, 1337 aprovados**.
- R3.22: **32 falhas, 1376 aprovados, 1 pulado** — exatamente o mesmo conjunto de 32 falhas; nenhuma nova.

## As 32 falhas pré-existentes (idênticas antes e depois; não corrigidas, não ocultadas)
- tests/test_ambiente_python_unificado.py::test_mark_required_before_any_data_migration
- tests/test_ambiente_python_unificado.py::test_setup_is_staged_no_automatic_data_activation
- tests/test_api_chat.py::test_web_ui_disables_cache_and_contains_build_marker
- tests/test_capability_registry.py::test_capability_timeout_emits_failed_event
- tests/test_capability_registry.py::test_device_can_provide_capability_and_disconnect_makes_it_unavailable
- tests/test_capability_registry.py::test_registry_executes_by_capability_name_without_caller_knowing_provider
- tests/test_etapa1_fluxos_failsafes.py::test_web_assets_match_current_release_version
- tests/test_fase4_tres_pastas.py::test_windows_launcher_prefers_external_environment_and_has_fallback
- tests/test_interaction_library.py::test_only_simulation_lessons_not_dialogue_or_memory
- tests/test_manual_docs.py::test_current_manual_distinguishes_providers_from_contracts
- tests/test_manual_docs.py::test_legacy_manuals_are_clearly_marked_as_historical
- tests/test_manual_docs.py::test_manual_redirects_to_current_version
- tests/test_memoryllm_response_contract.py::test_default_memoryllm_backend_and_isolation
- tests/test_mobile_readiness.py::test_mobile_device_bootstrap_pair_auth_and_location_capability
- tests/test_mobile_readiness.py::test_mobile_proof_client_over_real_local_http_and_websocket
- tests/test_python_unificado_smoke_voz.py::test_windows_powershell_calls_file_not_inline_python
- tests/test_r36_multistage_ocr_semantic.py::test_visual_model_output_is_unverified_not_canonical_fact
- tests/test_removed_factory_boundary.py::test_experimental_factory_files_removed
- tests/test_research_anti_hallucination.py::test_wikipedia_fallback_to_ddg_when_api_unavailable
- tests/test_resposta_conversacional_com_evidencia.py::test_no_source_never_invents_or_synthesizes
- tests/test_retomada_3pastas_windows.py::test_powershell_scripts_no_python_c_and_resume_has_safety_check
- tests/test_upload_pdf_grande_stream.py::test_huge_file_rejected_before_disk_write
- tests/test_utilities_interface.py::test_browser_upload_then_import_delete_and_backup
- tests/test_utilities_offline.py::test_api_utilities_page_and_loopback
- tests/test_v08_platform.py::test_legacy_implementation_not_on_active_import_path
- tests/test_web_auto_chat.py::test_model_can_decline_and_invalid_output_is_not_executed
- tests/test_web_auto_chat.py::test_model_can_request_search_for_uncertain_information
- tests/test_web_auto_chat.py::test_no_web_when_opted_out_or_no_reason
- tests/test_web_auto_chat.py::test_normal_chat_retrieves_sources_before_agent_for_both_types
- tests/test_web_auto_chat.py::test_search_failure_is_passed_as_failure_not_fake_evidence
- tests/test_web_research.py::test_explicit_chat_command_calls_retrieval_without_changing_other_chat
- tests/test_web_research.py::test_explicit_chat_research_note_records_real_sources_and_failure

Causas prováveis (não investigadas a fundo): `uv.lock`/ambiente Python unificado e caminhos Windows (.bat/.ps1),
testes de pesquisa web sem rede, versão de httpx/h11 do sandbox (limite de 200 MB: 400 em vez de 413),
Biblioteca de Interações, e vazamento do `.env` do usuário para o ambiente de teste (DATA_DIR do Windows).

## Não executado
Ollama real e métricas por classe de pergunta; livro real de Ordem Paranormal; OCR real; Windows do usuário.
