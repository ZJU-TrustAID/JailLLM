def test_shared_snapshot_picker(tmp_path, monkeypatch):
    monkeypatch.setenv("TRUSTLLM_MODELS_ROOT", str(tmp_path))
    from website import server
    from textbook_toolkit.model_paths import default_models_root

    snapshot = tmp_path / "org" / "model"
    snapshot.mkdir(parents=True)
    for name in ("config.json", "tokenizer_config.json", "tokenizer.json", "model.safetensors"):
        (snapshot / name).write_text('{"fixture":true}')
    assert default_models_root() == tmp_path
    assert server.local_models([tmp_path]) == [{"name": "org/model", "path": str(snapshot)}]
