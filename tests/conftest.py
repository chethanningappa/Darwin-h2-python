import pytest

@pytest.fixture(autouse=True)
def private_folders(tmp_path, monkeypatch):
    """Tests never touch the real database or logs, and never call an AI provider or Neo4j."""
    monkeypatch.setenv('DARWIN_DB', str(tmp_path / 'test.db'))
    monkeypatch.setenv('DARWIN_LOGS', str(tmp_path / 'logs'))
    monkeypatch.setenv('DARWIN_KEY', 'test key')
    monkeypatch.setenv('DARWIN_LLM', 'off')
    monkeypatch.delenv('NEO4J_URI', raising=False)
