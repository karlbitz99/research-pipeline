"""Keep trusted, versioned code available for old checkpoints and strict replay.

Only this repository's bundled runtime can be selected. No code is loaded from a run,
downloaded source, or manifest-supplied module name.
"""

from pathlib import Path

from .storage import PipelineError, read_json, write_json

V1_HASH = "4d47398d23e49f47785bd11a14bedae692c17cc5404d5dec0289b85706d5e91a"


def is_legacy(run: Path) -> bool:
    return read_json(run / "manifest.json").get("implementation_sha256") == V1_HASH


def legacy_module():
    from .legacy.v1 import engine
    if engine.implementation_hash() != V1_HASH:
        raise PipelineError("The bundled legacy runtime failed its integrity check.")
    return engine


def freeze_legacy_contracts(run: Path, generation: int) -> None:
    """Unattempted legacy stages retain the original input contracts, too."""
    from .legacy.v1.context import parse_inputs
    assets = Path(__file__).parent / "legacy/workspace_v1"
    for stage in (assets / "stages").iterdir():
        if not stage.is_dir():
            continue
        contract = (stage / "CONTEXT.md").read_text()
        references, working, mechanical = {}, [], []
        for role, relative in parse_inputs(contract):
            if role == "reference":
                references[relative] = (assets / relative).read_text()
            else:
                (mechanical if role == "mechanical" else working).append(relative)
        bundle = {"identity": (assets / "IDENTITY.md").read_text(),
                  "routing": (assets / "CONTEXT.md").read_text(), "contract": contract,
                  "references": references, "working": working, "mechanical": mechanical}
        for round_ in (0, 1):
            path = run / "factory" / str(generation) / f"{round_}-{stage.name}.json"
            if not path.exists():
                write_json(path, bundle)


def legacy_runtime(workspace: Path, run: Path):
    engine = legacy_module()
    from .legacy.v1.storage import PipelineError as OldError

    class CompatibleRuntime(engine.Runtime):
        def execute(self, *args, **kwargs):
            freeze_legacy_contracts(self.run, self.manifest.generation)
            try:
                return super().execute(*args, **kwargs)
            except OldError as exc:
                raise PipelineError(str(exc)) from exc

        def validate(self, stage):
            try:
                return super().validate(stage)
            except OldError as exc:
                raise PipelineError(str(exc)) from exc

        def check_upstream(self, stage):
            try:
                return super().check_upstream(stage)
            except OldError as exc:
                raise PipelineError(str(exc)) from exc

    try:
        return CompatibleRuntime(workspace, run)
    except OldError as exc:
        raise PipelineError(str(exc)) from exc


def legacy_replay(workspace: Path, run: Path):
    from .legacy.v1.storage import PipelineError as OldError
    try:
        return legacy_module().replay(workspace, run)
    except OldError as exc:
        raise PipelineError(str(exc)) from exc


def legacy_rerun(workspace: Path, run: Path, stage: str, auto_approve=False,
                 max_model_calls=None, max_search_calls=None, max_output_tokens=None):
    from .legacy.v1.storage import PipelineError as OldError
    freeze_legacy_contracts(run, read_json(run / "manifest.json")["generation"] + 1)
    try:
        if max_output_tokens is not None:
            runtime = legacy_module().Runtime(workspace, run)
            runtime.check_upstream(stage)
            write_json(run / f"history/settings-before-{runtime.manifest.generation + 1}/manifest.json",
                       runtime.manifest)
            runtime.manifest.settings.limits.max_output_tokens = max_output_tokens
            runtime.save()
        return legacy_module().rerun(workspace, run, stage, auto_approve,
                                     max_model_calls, max_search_calls)
    except OldError as exc:
        raise PipelineError(str(exc)) from exc
