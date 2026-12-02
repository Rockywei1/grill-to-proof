#!/usr/bin/env python3
"""Deterministic state, Git-hygiene, baseline, and slice-rollback helper for grill-to-proof."""

import sys

sys.dont_write_bytecode = True

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

GRILL_DIR_NAME = ".grill"
ARCHIVED_DIR_NAME = "_archived"
BASELINE_FILE_NAME = ".baseline.json"
STATE_FILE_NAME = "state.md"
EVIDENCE_FILE_NAME = "evidence.md"

DEFAULT_STALE_DAYS = 7
DEFAULT_WATERMARK_LINES = 180
SECONDS_PER_DAY = 86400.0
MAX_SLUG_LENGTH = 96

DATE_PREFIX_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-")
SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$")
EVIDENCE_ID_RE = re.compile(r"^## \[E(\d+)\]", re.MULTILINE)
BACKTICK_RUN_RE = re.compile(r"`+")

HEADER_META_RE = re.compile(
    r"-\s*\*\*Domain\*\*:\s*(?P<domain>[^|\n]+?)\s*\|\s*"
    r"\*\*Track\*\*:\s*(?P<track>[^|\n]+?)\s*\|\s*"
    r"\*\*Phase\*\*:\s*(?P<phase>[^\n]+)"
)
OBJECTIVE_RE = re.compile(r"^-\s*\*\*Objective\*\*:\s*(.+)$", re.MULTILINE)
SNAPSHOT_RE = re.compile(r"^-\s*\*\*Current Snapshot\*\*:\s*(.+)$", re.MULTILINE)
BASELINE_LINE_RE = re.compile(r"^-\s*\*\*Pre-Existing Dirty Baseline\*\*:.*$", re.MULTILINE)
CRITERION_RE = re.compile(r"^\s*-\s*\[(?P<mark>[ xX])\]\s*(?P<id>C\d+)\b", re.MULTILINE)


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def emit_json(payload: Dict[str, Any], exit_code: int = 0) -> int:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return exit_code


def fail(message: str, exit_code: int = 1, **extra: Any) -> int:
    payload: Dict[str, Any] = {"ok": False, "error": message}
    payload.update(extra)
    sys.stderr.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return exit_code


def run_git(
    cwd: Path,
    args: Sequence[str],
    *,
    text: bool = True,
) -> Tuple[int, Any, str]:
    cmd = ["git", "-C", str(cwd), *args]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError:
        return 127, ("" if text else b""), "git executable not found"

    stderr_text = proc.stderr.decode("utf-8", errors="replace").strip()
    if text:
        stdout_val: Any = proc.stdout.decode("utf-8", errors="replace")
    else:
        stdout_val = proc.stdout
    return proc.returncode, stdout_val, stderr_text


def validate_slug_token(raw_slug: str) -> str:
    cleaned = raw_slug.strip()
    if not cleaned or len(cleaned) > MAX_SLUG_LENGTH or not SAFE_SLUG_RE.match(cleaned):
        raise ValueError(
            f"Invalid slug '{raw_slug}': must match [A-Za-z0-9][A-Za-z0-9._-]{{0,95}} with no path separators."
        )
    if ".." in cleaned:
        raise ValueError(f"Invalid slug '{raw_slug}': '..' is not permitted.")
    return cleaned


def resolve_plan_dir(root: Path, raw_slug: str, *, create_mode: bool = False) -> Tuple[str, Path]:
    token = validate_slug_token(raw_slug)
    grill_root = root / GRILL_DIR_NAME

    exact_dir = grill_root / token
    if exact_dir.is_dir():
        return token, exact_dir

    if grill_root.is_dir():
        suffix_matches = sorted(
            d.name
            for d in grill_root.iterdir()
            if d.is_dir()
            and not d.name.startswith(("_", "."))
            and DATE_PREFIX_RE.match(d.name)
            and d.name[11:] == token
        )
        if len(suffix_matches) == 1:
            matched = suffix_matches[0]
            return matched, grill_root / matched
        if len(suffix_matches) > 1:
            raise ValueError(
                f"Ambiguous slug '{token}' matches multiple directories: {', '.join(suffix_matches)}. Specify the full dated slug."
            )

    if not create_mode:
        raise FileNotFoundError(f"No active .grill plan directory found for slug '{raw_slug}'.")

    dated_slug = token if DATE_PREFIX_RE.match(token) else f"{dt.date.today().isoformat()}-{token}"
    if len(dated_slug) > MAX_SLUG_LENGTH:
        raise ValueError(f"Dated slug '{dated_slug}' exceeds {MAX_SLUG_LENGTH} characters.")
    return dated_slug, grill_root / dated_slug


def ensure_git_exclude(root: Path) -> Dict[str, Any]:
    rc_top, top_out, _ = run_git(root, ["rev-parse", "--show-toplevel"])
    if rc_top != 0:
        return {"git_repo": False, "exclude_updated": False, "exclude_path": None}

    rc_exc, exc_out, err_exc = run_git(root, ["rev-parse", "--git-path", "info/exclude"])
    if rc_exc != 0:
        return {"git_repo": True, "exclude_updated": False, "exclude_path": None, "warning": err_exc}

    raw_exc = exc_out.strip()
    exc_path = Path(raw_exc) if Path(raw_exc).is_absolute() else (root / raw_exc)
    exc_path = exc_path.resolve()
    exc_path.parent.mkdir(parents=True, exist_ok=True)

    existing_text = ""
    if exc_path.exists():
        existing_text = exc_path.read_text(encoding="utf-8", errors="replace")

    existing_entries = {line.strip() for line in existing_text.splitlines() if line.strip() and not line.lstrip().startswith("#")}
    if ".grill/" in existing_entries or ".grill" in existing_entries:
        return {"git_repo": True, "exclude_updated": False, "exclude_path": str(exc_path)}

    prefix = "" if (not existing_text or existing_text.endswith("\n")) else "\n"
    with exc_path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(f"{prefix}.grill/\n")

    return {"git_repo": True, "exclude_updated": True, "exclude_path": str(exc_path)}


def parse_state_summary(state_path: Path, now_ts: float, stale_days: float) -> Dict[str, Any]:
    content = state_path.read_text(encoding="utf-8", errors="replace")
    meta_match = HEADER_META_RE.search(content)
    domain = meta_match.group("domain").strip() if meta_match else "unknown"
    track = meta_match.group("track").strip() if meta_match else "unknown"
    phase = meta_match.group("phase").strip() if meta_match else "unknown"

    obj_match = OBJECTIVE_RE.search(content)
    snap_match = SNAPSHOT_RE.search(content)
    objective = obj_match.group(1).strip() if obj_match else ""
    snapshot = snap_match.group(1).strip() if snap_match else ""

    is_closed = bool(re.search(r"\bClosed\b", phase, re.IGNORECASE))
    mtime = state_path.stat().st_mtime
    age_days = max(0.0, (now_ts - mtime) / SECONDS_PER_DAY)

    return {
        "slug": state_path.parent.name,
        "path": str(state_path),
        "domain": domain,
        "track": track,
        "phase": phase,
        "closed": is_closed,
        "stale": (not is_closed) and (age_days >= stale_days),
        "age_days": round(age_days, 2),
        "updated_at": dt.datetime.fromtimestamp(mtime, tz=dt.timezone.utc).isoformat(),
        "objective": objective,
        "snapshot": snapshot,
    }


def parse_porcelain_z(raw_bytes: bytes) -> Tuple[List[str], List[str]]:
    """Parse `git status --porcelain=v1 -z --untracked-files=all`, handling R/C 2-path entries."""
    dirty_tracked: List[str] = []
    untracked: List[str] = []
    tokens = raw_bytes.split(b"\x00")
    idx = 0
    total = len(tokens)

    while idx < total:
        entry = tokens[idx]
        idx += 1
        if len(entry) < 4:
            continue
        xy = entry[:2].decode("ascii", errors="replace")
        path_str = entry[3:].decode("utf-8", errors="surrogateescape")

        orig_path_str: Optional[str] = None
        if ("R" in xy or "C" in xy) and idx < total:
            orig_path_str = tokens[idx].decode("utf-8", errors="surrogateescape")
            idx += 1

        if is_grill_internal_path(path_str):
            continue
        if xy == "!!":
            continue
        if xy == "??":
            untracked.append(path_str)
        else:
            dirty_tracked.append(path_str)
            if orig_path_str and not is_grill_internal_path(orig_path_str):
                dirty_tracked.append(orig_path_str)

    return sorted(set(dirty_tracked)), sorted(set(untracked))


def is_grill_internal_path(posix_rel_path: str) -> bool:
    parts = [p for p in posix_rel_path.replace("\\", "/").split("/") if p]
    return GRILL_DIR_NAME in parts


def build_initial_state_markdown(
    slug: str,
    domain: str,
    track: str,
    objective: str,
) -> str:
    obj_text = objective if objective else "<core objective>"
    return (
        f"# Grill-to-Proof State: {slug}\n\n"
        f"- **Domain**: {domain} | **Track**: {track} | **Phase**: 1 (Waiting Gate 1)\n"
        f"- **Pre-Existing Dirty Baseline**: pending Gate 2 snapshot\n"
        f"- **Current Snapshot**: Initialized `{slug}`; awaiting Gate 1 / Route Pre-Mortem.\n"
        f"- **Domain Redlines**:\n"
        f"  1. <redline 1>\n"
        f"  2. <redline 2>\n"
        f"  3. <redline 3>\n\n"
        f"## 1. Goal Contract\n"
        f"- **Objective**: {obj_text}\n"
        f"- **Non-Goals**: <explicit exclusions>\n"
        f"- **Constraints**: <resources, environment, safety boundaries>\n"
        f"- **Acceptance Criteria**:\n"
        f"  - [ ] C1 [PENDING]: <verifiable criterion>\n\n"
        f"## 2. Approved Route & Pre-Mortem\n"
        f"- **Selected Route**: <summary>\n"
        f"- **Top Failure Modes & Mitigations**: <key risks>\n"
        f"- **Kill Criterion**: <observable signal + threshold forcing route switch>\n"
        f"- **Cut Scope**: <removed complexity>\n\n"
        f"## 3. Plan / Hypotheses\n"
        f"- [ ] Step 1: <atomic action + objective verification check>\n\n"
        f"## 4. Verified Findings Index\n"
        f"- <1-line factual finding citing command/file, or `[E1]` if raw output is stored in `evidence.md`>\n\n"
        f"## 5. Errors & Dead Ends\n"
        f"| Attempt | Error Signature & Failed Action | Root Cause / Anti-Repeat Rule |\n"
        f"| :--- | :--- | :--- |\n\n"
        f"## 6. Lessons & Pitfalls\n"
        f"- <reusable constraint, root-cause insight, or non-obvious trap discovered>\n"
    )


def cmd_triage(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    grill_root = root / GRILL_DIR_NAME
    if not grill_root.is_dir():
        return emit_json(
            {"ok": True, "root": str(root), "active": [], "stale": [], "closed_count": 0}
        )

    now_ts = dt.datetime.now(tz=dt.timezone.utc).timestamp()
    active: List[Dict[str, Any]] = []
    stale: List[Dict[str, Any]] = []
    closed_count = 0

    for entry in sorted(grill_root.iterdir()):
        if not entry.is_dir() or entry.name.startswith(("_", ".")):
            continue
        state_path = entry / STATE_FILE_NAME
        if not state_path.is_file():
            continue
        summary = parse_state_summary(state_path, now_ts, args.stale_days)
        if summary["closed"]:
            closed_count += 1
        elif summary["stale"]:
            stale.append(summary)
        else:
            active.append(summary)

    return emit_json(
        {
            "ok": True,
            "root": str(root),
            "stale_threshold_days": args.stale_days,
            "active": active,
            "stale": stale,
            "closed_count": closed_count,
        }
    )


def cmd_archive_stale(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    grill_root = root / GRILL_DIR_NAME
    if not grill_root.is_dir():
        return emit_json({"ok": True, "archived": []})

    targets: List[Path] = []
    if args.slug:
        try:
            _, plan_dir = resolve_plan_dir(root, args.slug, create_mode=False)
        except (ValueError, FileNotFoundError) as exc:
            return fail(str(exc))
        targets.append(plan_dir)
    else:
        now_ts = dt.datetime.now(tz=dt.timezone.utc).timestamp()
        for entry in sorted(grill_root.iterdir()):
            if not entry.is_dir() or entry.name.startswith(("_", ".")):
                continue
            state_path = entry / STATE_FILE_NAME
            if not state_path.is_file():
                continue
            summary = parse_state_summary(state_path, now_ts, args.stale_days)
            if summary["stale"]:
                targets.append(entry)

    archive_root = grill_root / ARCHIVED_DIR_NAME
    archived_names: List[str] = []
    if targets:
        archive_root.mkdir(parents=True, exist_ok=True)
        for src_dir in targets:
            dst_dir = archive_root / src_dir.name
            if dst_dir.exists():
                stamp = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y%m%d%H%M%S")
                dst_dir = archive_root / f"{src_dir.name}-{stamp}"
            shutil.move(str(src_dir), str(dst_dir))
            archived_names.append(dst_dir.name)

    return emit_json({"ok": True, "archive_dir": str(archive_root), "archived": archived_names})


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.is_dir():
        return fail(f"Workspace root does not exist: {root}")

    try:
        dated_slug, plan_dir = resolve_plan_dir(root, args.slug, create_mode=True)
    except ValueError as exc:
        return fail(str(exc))

    exclude_info = ensure_git_exclude(root)
    plan_dir.mkdir(parents=True, exist_ok=True)
    state_path = plan_dir / STATE_FILE_NAME

    created = False
    if not state_path.exists():
        state_path.write_text(
            build_initial_state_markdown(
                slug=dated_slug,
                domain=args.domain,
                track=args.track,
                objective=args.objective,
            ),
            encoding="utf-8",
            newline="\n",
        )
        created = True

    return emit_json(
        {
            "ok": True,
            "slug": dated_slug,
            "plan_dir": str(plan_dir),
            "state_path": str(state_path),
            "created": created,
            "git_exclude": exclude_info,
        }
    )


def cmd_baseline(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    try:
        dated_slug, plan_dir = resolve_plan_dir(root, args.slug, create_mode=False)
    except (ValueError, FileNotFoundError) as exc:
        return fail(str(exc))

    state_path = plan_dir / STATE_FILE_NAME
    baseline_path = plan_dir / BASELINE_FILE_NAME

    rc_top, top_out, _ = run_git(root, ["rev-parse", "--show-toplevel"])
    captured_at = dt.datetime.now(tz=dt.timezone.utc).isoformat()

    if rc_top != 0:
        record: Dict[str, Any] = {
            "git_repo": False,
            "captured_at": captured_at,
        }
        baseline_summary = "non-git workspace (manual per-file backup required)"
    else:
        git_top = Path(top_out.strip()).resolve()
        rc_head, head_out, _ = run_git(git_top, ["rev-parse", "--verify", "HEAD"])
        has_head = rc_head == 0
        head_oid = head_out.strip() if has_head else None

        rc_st, raw_status, err_st = run_git(
            git_top,
            ["status", "--porcelain=v1", "-z", "--untracked-files=all"],
            text=False,
        )
        if rc_st != 0:
            return fail(f"git status failed: {err_st}")

        dirty_tracked, pre_untracked = parse_porcelain_z(raw_status)

        worktree_oid: Optional[str] = head_oid
        index_oid: Optional[str] = head_oid
        stash_created = False

        if has_head and dirty_tracked:
            rc_stash, stash_out, err_stash = run_git(git_top, ["stash", "create"])
            if rc_stash != 0:
                return fail(f"git stash create failed: {err_stash}")
            candidate_oid = stash_out.strip()
            if candidate_oid:
                worktree_oid = candidate_oid
                stash_created = True
                rc_idx, idx_out, err_idx = run_git(git_top, ["rev-parse", "--verify", f"{candidate_oid}^2"])
                if rc_idx != 0:
                    return fail(f"Failed to resolve stash index parent: {err_idx}")
                index_oid = idx_out.strip()

        record = {
            "git_repo": True,
            "git_toplevel": str(git_top),
            "captured_at": captured_at,
            "has_head": has_head,
            "head_oid": head_oid,
            "worktree_oid": worktree_oid,
            "index_oid": index_oid,
            "stash_created": stash_created,
            "dirty_tracked": dirty_tracked,
            "pre_untracked": pre_untracked,
        }

        if not has_head:
            baseline_summary = (
                f"unborn-HEAD | dirty_tracked={len(dirty_tracked)} | pre_untracked={len(pre_untracked)}"
            )
        else:
            short_oid = (worktree_oid or "none")[:12]
            kind = "stash-oid" if stash_created else "HEAD"
            baseline_summary = (
                f"{kind}:{short_oid} | dirty_tracked={len(dirty_tracked)} | pre_untracked={len(pre_untracked)}"
            )

    baseline_path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    if state_path.is_file():
        content = state_path.read_text(encoding="utf-8", errors="replace")
        replacement_line = f"- **Pre-Existing Dirty Baseline**: {baseline_summary}"
        if BASELINE_LINE_RE.search(content):
            updated = BASELINE_LINE_RE.sub(lambda _: replacement_line, content, count=1)
        else:
            updated = re.sub(
                r"^(-\s*\*\*Domain\*\*:[^\n]+\n)",
                rf"\1{replacement_line}\n",
                content,
                count=1,
                flags=re.MULTILINE,
            )
        state_path.write_text(updated, encoding="utf-8", newline="\n")

    return emit_json(
        {
            "ok": True,
            "slug": dated_slug,
            "baseline_file": str(baseline_path),
            "summary": baseline_summary,
            "dirty_tracked_count": len(record.get("dirty_tracked", [])),
            "pre_untracked_count": len(record.get("pre_untracked", [])),
            "worktree_oid": record.get("worktree_oid"),
        }
    )


def git_tree_has_path(git_top: Path, tree_oid: str, repo_rel_posix: str) -> bool:
    rc, _, _ = run_git(git_top, ["cat-file", "-e", f"{tree_oid}:{repo_rel_posix}"])
    return rc == 0


def cmd_rollback_slice(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    try:
        dated_slug, plan_dir = resolve_plan_dir(root, args.slug, create_mode=False)
    except (ValueError, FileNotFoundError) as exc:
        return fail(str(exc))

    baseline_path = plan_dir / BASELINE_FILE_NAME
    if not baseline_path.is_file():
        return fail(
            f"Missing Gate 2 baseline file '{baseline_path}'. Run `grill_ctl.py baseline --slug {dated_slug}` before Gate 2 edits."
        )

    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    if not baseline.get("git_repo"):
        return fail("Workspace is not a Git repository; automatic slice rollback is unavailable.")
    if not baseline.get("has_head"):
        return fail("Repository had an unborn HEAD at Gate 2; automatic tree-OID rollback is unavailable.")

    git_top = Path(baseline["git_toplevel"]).resolve()
    worktree_oid: str = baseline["worktree_oid"]
    index_oid: str = baseline["index_oid"]
    pre_untracked_set = set(baseline.get("pre_untracked", []))

    for oid_name, oid_val in (("worktree_oid", worktree_oid), ("index_oid", index_oid)):
        rc_chk, _, _ = run_git(git_top, ["cat-file", "-e", f"{oid_val}^{{commit}}"])
        if rc_chk != 0:
            return fail(f"Baseline commit object {oid_name}={oid_val} is no longer present in .git/objects.")

    results: List[Dict[str, str]] = []
    refused: List[str] = []

    for raw_target in args.files:
        candidate = (Path(raw_target) if Path(raw_target).is_absolute() else (root / raw_target)).resolve()
        try:
            rel_to_top = candidate.relative_to(git_top)
        except ValueError:
            return fail(f"Refusing path outside Git repository root: {raw_target}")

        repo_rel_posix = rel_to_top.as_posix()
        if not repo_rel_posix or is_grill_internal_path(repo_rel_posix):
            return fail(f"Refusing rollback on invalid or .grill internal path: {raw_target}")

        if repo_rel_posix in pre_untracked_set:
            refused.append(repo_rel_posix)
            results.append({"file": repo_rel_posix, "action": "refused_preexisting_untracked"})
            continue

        in_wt = git_tree_has_path(git_top, worktree_oid, repo_rel_posix)
        in_idx = git_tree_has_path(git_top, index_oid, repo_rel_posix)

        if in_wt:
            rc_co, _, err_co = run_git(git_top, ["checkout", worktree_oid, "--", repo_rel_posix])
            if rc_co != 0:
                return fail(f"git checkout failed for '{repo_rel_posix}': {err_co}")
            wt_action = "restored_worktree_to_baseline"
        else:
            if candidate.is_symlink() or candidate.is_file():
                candidate.unlink()
                wt_action = "removed_slice_created_file"
            elif candidate.is_dir():
                return fail(f"Target '{repo_rel_posix}' is a directory; pass explicit file paths.")
            else:
                wt_action = "already_absent"

        if in_idx:
            rc_rs, _, err_rs = run_git(git_top, ["reset", "-q", index_oid, "--", repo_rel_posix])
            if rc_rs != 0:
                return fail(f"git reset failed for '{repo_rel_posix}': {err_rs}")
        else:
            rc_rm, _, err_rm = run_git(
                git_top, ["rm", "-q", "--cached", "--ignore-unmatch", "--", repo_rel_posix]
            )
            if rc_rm != 0:
                return fail(f"git rm --cached failed for '{repo_rel_posix}': {err_rm}")

        results.append({"file": repo_rel_posix, "action": wt_action})

    exit_code = 2 if refused else 0
    return emit_json(
        {
            "ok": not refused,
            "slug": dated_slug,
            "baseline_worktree_oid": worktree_oid,
            "results": results,
            "refused_preexisting_untracked": refused,
        },
        exit_code=exit_code,
    )


def select_code_fence(body: str) -> str:
    longest = max((len(match.group(0)) for match in BACKTICK_RUN_RE.finditer(body)), default=0)
    return "`" * max(3, longest + 1)


def cmd_append_evidence(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    try:
        dated_slug, plan_dir = resolve_plan_dir(root, args.slug, create_mode=False)
    except (ValueError, FileNotFoundError) as exc:
        return fail(str(exc))

    if args.file:
        src_file = Path(args.file)
        if not src_file.is_file():
            return fail(f"Input file does not exist: {src_file}")
        raw_excerpt = src_file.read_text(encoding="utf-8", errors="replace")
    elif args.text is not None:
        raw_excerpt = args.text
    elif args.stdin:
        raw_excerpt = sys.stdin.read()
    else:
        return fail("Specify one of --file, --text, or --stdin for evidence content.")

    raw_excerpt = raw_excerpt.rstrip("\r\n")
    if not raw_excerpt:
        return fail("Evidence excerpt cannot be empty.")

    evidence_path = plan_dir / EVIDENCE_FILE_NAME
    existing = ""
    if evidence_path.is_file():
        existing = evidence_path.read_text(encoding="utf-8", errors="replace")

    existing_nums = [int(num) for num in EVIDENCE_ID_RE.findall(existing)]
    next_id = f"E{max(existing_nums, default=0) + 1}"
    timestamp = dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    fence = select_code_fence(raw_excerpt)
    indented_body = "\n".join(f"  {line}" if line else "" for line in raw_excerpt.splitlines())

    block = (
        f"## [{next_id}] {args.step} — {timestamp}\n"
        f"- **Command / Source**: `{args.source}`\n"
        f"- **Raw Excerpt**:\n"
        f"  {fence}text\n"
        f"{indented_body}\n"
        f"  {fence}\n"
    )

    if not existing.strip():
        prefix_text = f"# Evidence Ledger: {dated_slug}\n\n"
        full_write = prefix_text + block
        evidence_path.write_text(full_write, encoding="utf-8", newline="\n")
        start_line = prefix_text.count("\n") + 1
        end_line = full_write.count("\n")
    else:
        normalized_existing = existing.rstrip("\r\n") + "\n\n"
        full_write = normalized_existing + block
        evidence_path.write_text(full_write, encoding="utf-8", newline="\n")
        start_line = normalized_existing.count("\n") + 1
        end_line = full_write.count("\n")

    return emit_json(
        {
            "ok": True,
            "slug": dated_slug,
            "evidence_id": next_id,
            "evidence_path": str(evidence_path),
            "line_range": [start_line, end_line],
        }
    )


def cmd_check_state(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    try:
        dated_slug, plan_dir = resolve_plan_dir(root, args.slug, create_mode=False)
    except (ValueError, FileNotFoundError) as exc:
        return fail(str(exc))

    state_path = plan_dir / STATE_FILE_NAME
    if not state_path.is_file():
        return fail(f"Missing state file: {state_path}")

    content = state_path.read_text(encoding="utf-8", errors="replace")
    line_count = len(content.splitlines())

    required_markers = {
        "domain_redlines": "**Domain Redlines**:" in content,
        "goal_contract": "## 1. Goal Contract" in content,
        "kill_criterion": "**Kill Criterion**:" in content,
        "errors_dead_ends": "## 5. Errors & Dead Ends" in content,
    }
    missing_sections = [name for name, present in required_markers.items() if not present]

    criteria = CRITERION_RE.findall(content)
    completed_criteria = sum(1 for mark, _ in criteria if mark.lower() == "x")

    return emit_json(
        {
            "ok": len(missing_sections) == 0,
            "slug": dated_slug,
            "state_path": str(state_path),
            "line_count": line_count,
            "watermark_lines": args.watermark,
            "needs_folding": line_count > args.watermark,
            "criteria_total": len(criteria),
            "criteria_checked": completed_criteria,
            "missing_required_anchors": missing_sections,
        },
        exit_code=(1 if missing_sections else 0),
    )


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        fail(f"{self.prog}: {message}", exit_code=2)
        raise SystemExit(2)


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(
        prog="grill_ctl.py",
        description="Deterministic state, baseline, and rollback helper for grill-to-proof.",
    )
    sub = parser.add_subparsers(dest="command", required=True, parser_class=JsonArgumentParser)

    p_triage = sub.add_parser("triage", help="Scan .grill/*/state.md and partition active vs stale plans.")
    p_triage.add_argument("--root", default=".", help="Workspace root directory (default: current directory).")
    p_triage.add_argument("--stale-days", type=float, default=DEFAULT_STALE_DAYS, help="Age threshold in days.")
    p_triage.set_defaults(func=cmd_triage)

    p_arch = sub.add_parser("archive-stale", help="Move stale unfinished plans (or a named slug) to .grill/_archived/.")
    p_arch.add_argument("--root", default=".", help="Workspace root directory.")
    p_arch.add_argument("--stale-days", type=float, default=DEFAULT_STALE_DAYS, help="Age threshold in days.")
    p_arch.add_argument("--slug", default=None, help="Specific slug to archive immediately.")
    p_arch.set_defaults(func=cmd_archive_stale)

    p_init = sub.add_parser("init", help="Initialize .grill/<YYYY-MM-DD-slug>/state.md and Git info/exclude.")
    p_init.add_argument("--root", default=".", help="Workspace root directory.")
    p_init.add_argument("--slug", required=True, help="Task slug (dated prefix added automatically if absent).")
    p_init.add_argument("--domain", default="software", help="Domain label.")
    p_init.add_argument("--track", default="Build", choices=["Build", "Explore"], help="Initial execution track.")
    p_init.add_argument("--objective", default="", help="Initial one-line objective.")
    p_init.set_defaults(func=cmd_init)

    p_base = sub.add_parser("baseline", help="Capture non-mutating Gate 2 dirty-worktree snapshot OID.")
    p_base.add_argument("--root", default=".", help="Workspace root directory.")
    p_base.add_argument("--slug", required=True, help="Active task slug.")
    p_base.set_defaults(func=cmd_baseline)

    p_rb = sub.add_parser("rollback-slice", help="Revert specified slice files back to exact Gate 2 baseline.")
    p_rb.add_argument("--root", default=".", help="Workspace root directory.")
    p_rb.add_argument("--slug", required=True, help="Active task slug.")
    p_rb.add_argument("--files", nargs="+", required=True, help="Workspace/repo file paths touched by the failed slice.")
    p_rb.set_defaults(func=cmd_rollback_slice)

    p_ev = sub.add_parser("append-evidence", help="Append a numbered [E#] raw proof block to evidence.md.")
    p_ev.add_argument("--root", default=".", help="Workspace root directory.")
    p_ev.add_argument("--slug", required=True, help="Active task slug.")
    p_ev.add_argument("--step", required=True, help="Step or Criterion ID (e.g., 'Step 2' or 'C1').")
    p_ev.add_argument("--source", required=True, help="Exact command or source URL.")
    ev_src = p_ev.add_mutually_exclusive_group(required=True)
    ev_src.add_argument("--file", help="Read raw excerpt from a file.")
    ev_src.add_argument("--text", help="Inline raw excerpt string.")
    ev_src.add_argument("--stdin", action="store_true", help="Read raw excerpt from stdin.")
    p_ev.set_defaults(func=cmd_append_evidence)

    p_chk = sub.add_parser("check-state", help="Audit state.md line watermark and required immutable sections.")
    p_chk.add_argument("--root", default=".", help="Workspace root directory.")
    p_chk.add_argument("--slug", required=True, help="Active task slug.")
    p_chk.add_argument("--watermark", type=int, default=DEFAULT_WATERMARK_LINES, help="Soft line-count watermark.")
    p_chk.set_defaults(func=cmd_check_state)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
