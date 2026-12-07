"""Keep trusted, versioned code available for old checkpoints and strict replay.

Only this repository's bundled runtime can be selected. No code is loaded from a run,
downloaded source, or manifest-supplied module name.
"""

from importlib import import_module
from pathlib import Path

from .storage import PipelineError, read_json, write_json

V1_HASH = "4d47398d23e49f47785bd11a14bedae692c17cc5404d5dec0289b85706d5e91a"
V2_HASH = "204c2ebc8a2497b23cb2de0551dc1feda55fb05123592814a5e3ee12b78c2513"
V3_HASH = "e4f91eae652ff8a6411f7829ef852bbe388b1b5a8ed6b7a917857ab4364ba0af"
V4_HASH = "d1ec6b3c6cbeb0d8dbadc17e5f21b337084a5cb24311e0f876de4ad4fee5c9a5"
V5_HASH = "61e5570f2ee856356ab096be5eb795913680abb6a5dfb5959727650b9d64134f"
V6_HASH = "6fd702a54bed99284b5c602c4fdbe6beab7adbf9c371035b890890253381c149"
V7_HASH = "95910d99ddc32ea1c8e9b0f6e27b54f07a2ca46b41ede7d2315b30dd8289762d"
V8_HASH = "53dfbb48c1cc1fbc2c270bdfc9bb36ec7bc7dbdb38ac6b99a5fe0a247d366800"
VERSIONS = {"v1": V1_HASH, "v2": V2_HASH, "v3": V3_HASH, "v4": V4_HASH, "v5": V5_HASH,
            "v6": V6_HASH, "v7": V7_HASH, "v8": V8_HASH}


def pinned_version(run: Path) -> str | None:
    recorded = read_json(run / "manifest.json").get("implementation_sha256")
    return next((version for version, hash_ in VERSIONS.items() if hash_ == recorded), None)


def is_legacy(run: Path) -> bool:
    return read_json(run / "manifest.json").get("implementation_sha256") == V1_HASH


def legacy_module(version="v1"):
    if version not in VERSIONS:
        raise PipelineError("Unknown trusted runtime version.")
    engine = import_module(f".legacy.{version}.engine", __package__)
    if engine.implementation_hash() != VERSIONS[version]:
        raise PipelineError("The bundled legacy runtime failed its integrity check.")
    return engine


def freeze_legacy_contracts(run: Path, generation: int, version="v1") -> None:
    """Unattempted legacy stages retain the original input contracts, too."""
    parse_inputs = import_module(f".legacy.{version}.context", __package__).parse_inputs
    assets = Path(__file__).parent / f"legacy/workspace_{version}"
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
        for round_ in range(2 if version == "v1" else 3):
            path = run / "factory" / str(generation) / f"{round_}-{stage.name}.json"
            if not path.exists():
                write_json(path, bundle)


def legacy_runtime(workspace: Path, run: Path):
    version = pinned_version(run) or "v1"
    engine = legacy_module(version)
    OldError = import_module(f".legacy.{version}.storage", __package__).PipelineError

    class CompatibleRuntime(engine.Runtime):
        def execute(self, *args, **kwargs):
            freeze_legacy_contracts(self.run, self.manifest.generation, version)
            try:
                return super().execute(*args, **kwargs)
            except OldError as exc:
                raise PipelineError(str(exc)) from exc

    class TranslatedError(PipelineError, OldError):
        """Both types: the old engine calls these methods too, and hides unknown errors."""

    def translated(name):
        original = getattr(engine.Runtime, name)

        def call(self, *args, **kwargs):
            try:
                return original(self, *args, **kwargs)
            except OldError as exc:
                raise TranslatedError(str(exc)) from exc
        return call

    # Review steps the CLI and dashboard call directly. v1 has no coverage gate.
    for name in ("validate", "check_upstream", "require_coverage_decision", "review_coverage"):
        if hasattr(engine.Runtime, name):
            setattr(CompatibleRuntime, name, translated(name))

    try:
        return CompatibleRuntime(workspace, run)
    except OldError as exc:
        raise PipelineError(str(exc)) from exc


def legacy_replay(workspace: Path, run: Path):
    version = pinned_version(run) or "v1"
    OldError = import_module(f".legacy.{version}.storage", __package__).PipelineError
    try:
        return legacy_module(version).replay(workspace, run)
    except OldError as exc:
        raise PipelineError(str(exc)) from exc


def legacy_rerun(workspace: Path, run: Path, stage: str, auto_approve=False,
                 max_model_calls=None, max_search_calls=None, max_output_tokens=None, **source_limits):
    version = pinned_version(run) or "v1"
    engine = legacy_module(version)
    OldError = import_module(f".legacy.{version}.storage", __package__).PipelineError
    freeze_legacy_contracts(run, read_json(run / "manifest.json")["generation"] + 1, version)
    try:
        if version != "v1":
            return engine.rerun(workspace, run, stage, auto_approve, max_model_calls, max_search_calls,
                                max_output_tokens=max_output_tokens, **source_limits)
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
