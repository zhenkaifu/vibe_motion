#!/usr/bin/env python3
"""VibeMotion 分段四重门禁自愈闭环与多段/单段重生成引擎。

四重硬校验门禁（每段独立执行）：
1. 零素材与沙箱路径安全门禁（``validate_segment_imports_and_assets``）；
2. 全局/段内 JSX 结构去重门禁（``check_visual_novelty``）；
3. 动效与美学布局质检门禁（``check_motion_and_layout_hygiene``）；
4. TypeScript 独立类型编译检查（``check_segment_typescript``）。

任一门禁不通过时，自动携带精准诊断定向重写**该单个分段**（最多自动修复 2 次）；
超过重试上限时删除坏文件并抛出包含明确分段号的 ``SegmentGenerationError``，绝不静默降级。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

try:
    from .segment_codegen import (
        LlmClient,
        MissingApiKeyError,
        SegmentGenerationError,
        check_segment_typescript,
        clean_generated_segments_dir,
        generate_segment_tsx,
        segment_id_to_filename,
        write_segment_registry,
    )
    from .segment_quality_gate import (
        GateResult,
        VisualMemoryLedger,
        check_motion_and_layout_hygiene,
        check_visual_novelty,
        extract_visual_fingerprint,
        validate_segment_imports_and_assets,
    )
    from .segment_security_gate import GENERATED_SEGMENTS_DIR
except ImportError:
    from segment_codegen import (
        LlmClient,
        MissingApiKeyError,
        SegmentGenerationError,
        check_segment_typescript,
        clean_generated_segments_dir,
        generate_segment_tsx,
        segment_id_to_filename,
        write_segment_registry,
    )
    from segment_quality_gate import (
        GateResult,
        VisualMemoryLedger,
        check_motion_and_layout_hygiene,
        check_visual_novelty,
        extract_visual_fingerprint,
        validate_segment_imports_and_assets,
    )
    from segment_security_gate import GENERATED_SEGMENTS_DIR

StatusCallback = Callable[[str, str, dict[str, Any]], None]

MAX_REPAIR_RETRIES = 2


def compile_and_repair_segment(
    segment: dict[str, Any],
    art_bible: dict[str, Any],
    ledger: VisualMemoryLedger,
    *,
    generated_dir: Path | None = None,
    remotion_dir: Path | None = None,
    api_key: str | None = None,
    user_notes: str = "",
    llm_client: LlmClient | None = None,
    run_tsc: bool = True,
    max_retries: int = MAX_REPAIR_RETRIES,
    on_status: StatusCallback | None = None,
    registered_segment_ids: list[str] | None = None,
) -> dict[str, Any]:
    """生成单个分段并通过四重门禁，失败时定向自愈最多 max_retries 次。"""
    seg_id = str(segment["id"])
    gen_dir = (generated_dir or GENERATED_SEGMENTS_DIR).resolve()
    gen_dir.mkdir(parents=True, exist_ok=True)
    target_path = gen_dir / segment_id_to_filename(seg_id)

    ledger_summary = ledger.to_prompt_summary(exclude_segment_id=seg_id)
    feedback = ""
    previous_code = ""
    last_errors: list[str] = []

    for attempt in range(max_retries + 1):
        stage = "generating" if attempt == 0 else "repairing"
        if on_status:
            on_status(seg_id, stage, {"attempt": attempt + 1, "maxAttempts": max_retries + 1, "feedback": feedback})

        tsx_code = generate_segment_tsx(
            segment,
            art_bible,
            ledger_summary,
            api_key=api_key,
            feedback=feedback,
            user_notes=user_notes,
            previous_code=previous_code,
            llm_client=llm_client,
        )

        # Gate 1: 安全与零素材门禁
        sec_res = validate_segment_imports_and_assets(tsx_code, target_path=target_path, generated_root=gen_dir)
        # Gate 2: 全局/段内视觉去重门禁
        nov_res = check_visual_novelty(tsx_code, ledger, segment_id=seg_id)
        # Gate 3: 动效与布局质检门禁
        hyg_res = check_motion_and_layout_hygiene(tsx_code)

        static_failures = [r for r in (sec_res, nov_res, hyg_res) if not r.passed]
        if static_failures:
            last_errors = [err for r in static_failures for err in r.errors]
            feedback = "\n".join(r.feedback for r in static_failures if r.feedback)
            previous_code = tsx_code
            continue

        # 写入沙箱并更新注册表后执行 Gate 4: TypeScript 编译检查
        target_path.write_text(tsx_code, encoding="utf-8")
        if run_tsc:
            current_ids = list(registered_segment_ids or [])
            if seg_id not in current_ids:
                current_ids.append(seg_id)
            write_segment_registry(current_ids, generated_dir=gen_dir)
            ts_res = check_segment_typescript(target_path, remotion_dir=remotion_dir)
            if not ts_res.passed:
                last_errors = list(ts_res.errors)
                feedback = ts_res.feedback
                previous_code = tsx_code
                continue

        # 四重门禁全部通过！更新滑动视觉记忆账本
        fp = nov_res.details.get("fingerprint") or extract_visual_fingerprint(tsx_code)
        ledger.record_segment(
            seg_id,
            used_concept=str(segment.get("assignedVisualConcept", "")),
            used_composition=str(segment.get("assignedComposition", "")),
            used_motion=str(segment.get("assignedMotion", "")),
            dominant_elements=list(fp.get("dominantElements") or []),
            ending_visual_state=f"完成「{segment.get('title', seg_id)}」视觉收束并衔接下一段转场",
            fingerprint=fp,
        )
        if on_status:
            on_status(seg_id, "passed", {"attempt": attempt + 1, "file": target_path.name})
        return {
            "segmentId": seg_id,
            "file": str(target_path),
            "attempts": attempt + 1,
            "fingerprint": fp,
            "warnings": list(sec_res.warnings) + list(nov_res.warnings) + list(hyg_res.warnings),
        }

    # 超过重试上限：删除坏文件并恢复注册表，绝不保留坏代码或降级模板
    if target_path.exists():
        target_path.unlink()
    if registered_segment_ids is not None:
        clean_ids = [sid for sid in registered_segment_ids if sid != seg_id]
        write_segment_registry(clean_ids, generated_dir=gen_dir)

    if on_status:
        on_status(seg_id, "failed", {"errors": last_errors})
    raise SegmentGenerationError(
        seg_id,
        f"超过最大自动修复次数（{max_retries} 次）仍未通过门禁校验：{'；'.join(last_errors[:4])}",
        diagnostics=last_errors,
    )


def generate_all_segments(
    plan: dict[str, Any],
    *,
    generated_dir: Path | None = None,
    remotion_dir: Path | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
    run_tsc: bool = True,
    on_segment_status: StatusCallback | None = None,
) -> dict[str, Any]:
    """清空历史分段并按顺序逐段生成、校验、自愈并装配最终注册表。"""
    segments = plan.get("segments") or []
    art_bible = plan.get("artBible") or {}
    if not segments:
        raise ValueError("DirectorPlan 中没有可生成的分段")

    gen_dir = clean_generated_segments_dir(generated_dir)
    ledger = VisualMemoryLedger()
    passed_ids: list[str] = []
    results: list[dict[str, Any]] = []

    if on_segment_status:
        for seg in segments:
            on_segment_status(str(seg["id"]), "queued", {"title": seg.get("title", "")})

    for seg in segments:
        res = compile_and_repair_segment(
            seg,
            art_bible,
            ledger,
            generated_dir=gen_dir,
            remotion_dir=remotion_dir,
            api_key=api_key,
            llm_client=llm_client,
            run_tsc=run_tsc,
            on_status=on_segment_status,
            registered_segment_ids=passed_ids,
        )
        passed_ids.append(str(seg["id"]))
        results.append(res)

    registry_path = write_segment_registry(passed_ids, generated_dir=gen_dir)
    return {
        "segmentIds": passed_ids,
        "registryPath": str(registry_path),
        "segments": results,
        "ledger": ledger.to_prompt_summary(),
    }


def regenerate_single_segment(
    plan: dict[str, Any],
    segment_id: str,
    *,
    user_notes: str = "",
    generated_dir: Path | None = None,
    remotion_dir: Path | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
    run_tsc: bool = True,
    on_segment_status: StatusCallback | None = None,
) -> dict[str, Any]:
    """仅重写单个指定分段，保留其余已通过分段不受破坏，并在通过后刷新注册表。"""
    segments = plan.get("segments") or []
    art_bible = plan.get("artBible") or {}
    target_seg = next((s for s in segments if str(s.get("id")) == str(segment_id)), None)
    if target_seg is None:
        raise ValueError(f"找不到要重生成的分段：{segment_id}")

    gen_dir = (generated_dir or GENERATED_SEGMENTS_DIR).resolve()
    gen_dir.mkdir(parents=True, exist_ok=True)

    # 从已有其余分段重建滑动记忆账本与指纹（仅抽指纹，绝不传源码）
    ledger = VisualMemoryLedger()
    existing_ids: list[str] = []
    for seg in segments:
        sid = str(seg["id"])
        fpath = gen_dir / segment_id_to_filename(sid)
        if fpath.is_file():
            existing_ids.append(sid)
            if sid != segment_id:
                code = fpath.read_text(encoding="utf-8", errors="ignore")
                fp = extract_visual_fingerprint(code)
                ledger.record_segment(
                    sid,
                    used_concept=str(seg.get("assignedVisualConcept", "")),
                    used_composition=str(seg.get("assignedComposition", "")),
                    used_motion=str(seg.get("assignedMotion", "")),
                    dominant_elements=list(fp.get("dominantElements") or []),
                    fingerprint=fp,
                )

    # 备份旧文件以便极端失败时恢复其余分段注册表不受损
    target_path = gen_dir / segment_id_to_filename(segment_id)
    backup_code = target_path.read_text(encoding="utf-8") if target_path.is_file() else None

    try:
        res = compile_and_repair_segment(
            target_seg,
            art_bible,
            ledger,
            generated_dir=gen_dir,
            remotion_dir=remotion_dir,
            api_key=api_key,
            user_notes=user_notes,
            llm_client=llm_client,
            run_tsc=run_tsc,
            on_status=on_segment_status,
            registered_segment_ids=existing_ids,
        )
    except Exception:
        if backup_code is not None:
            target_path.write_text(backup_code, encoding="utf-8")
            write_segment_registry(existing_ids, generated_dir=gen_dir)
        raise

    all_ids = [str(s["id"]) for s in segments if (gen_dir / segment_id_to_filename(str(s["id"]))).is_file()]
    registry_path = write_segment_registry(all_ids, generated_dir=gen_dir)
    return {
        **res,
        "registryPath": str(registry_path),
        "segmentIds": all_ids,
    }
