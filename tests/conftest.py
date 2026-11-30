import shutil
from pathlib import Path

import pytest

from research_pipeline.engine import Runtime, make_run
from research_pipeline.models import ResearchBrief, Settings
from research_pipeline.storage import read_json

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace(tmp_path):
    for name in ("IDENTITY.md", "CONTEXT.md"):
        shutil.copy2(ROOT / name, tmp_path / name)
    for name in ("stages", "references", "fixtures"):
        shutil.copytree(ROOT / name, tmp_path / name)
    return tmp_path


@pytest.fixture
def new_run(workspace):
    def create(topic="architecture", settings=None, inputs=None):
        fixture = read_json(workspace / "fixtures" / f"{topic}.json")
        path = make_run(workspace, ResearchBrief(question=fixture["question"]), "demo",
                        settings or Settings(), inputs, topic)
        return Runtime(workspace, path)
    return create
