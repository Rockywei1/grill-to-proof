<p align="center">
  <img src="assets/logo.png" alt="grill-to-proof" width="720">
</p>

# grill-to-proof

An explicit-invocation Agent Skill (`SKILL.md` + zero-dependency `scripts/grill_ctl.py`) that turns coding and research agents into adversarial collaborators—enforcing read-only reconnaissance, high-leverage requirement grilling, pre-mortem route audits with concrete kill criteria, deterministic Git-safe state persistence, and evidence-graded acceptance before closing high-stakes work.

Instead of rushing into speculative edits or rubber-stamping weak assumptions, `grill-to-proof` separates deterministic construction (`Build`) from empirical investigation (`Explore`) and treats rigorous hypothesis falsification as a valid, successful stop-loss outcome.

## Why It Exists

Left unguided on ambiguous or high-risk tasks, autonomous CLI agents fail in predictable patterns: inventing unverified facts, anchoring on their first design guess, looping ad-hoc patches on broken premises, clobbering uncommitted user edits during rollbacks, losing constraints across `/compact` summaries, or declaring victory from happy-path static reading.

`grill-to-proof` replaces free-form improvisation with five gated phases (`Phase 0` through `Phase 4`), two hard approval boundaries (`Gate 1` for the Goal Contract, `Gate 2` before any project file mutation), and a deterministic Python stdlib helper (`scripts/grill_ctl.py`) for Git exclusion, stale-plan archiving, non-mutating worktree snapshots, and hunk-safe slice rollbacks.

## Workflow Architecture

```text
Phase 0: Stale-Aware Triage (auto-archives >=7d plans) & Read-Only Recon
   │
   ▼
Phase 1: High-Leverage Grilling (2–3 questions/turn, 2–3 rounds max)
   │
   ═══► GATE 1: Lock Goal Contract (grill_ctl.py init -> state.md + Git info/exclude)
   │
   ▼
Phase 2: Side-by-Side Candidate Routes ──► Adversarial Pre-Mortem & Kill Criterion ──► Actionable Plan
   │
   ═══► GATE 2: Mutation Fence Approval (grill_ctl.py baseline -> git stash create OID)
   │
   ▼
Phase 3: Track-Aware Execution & Differentiated Circuit Breaker
   ├── Build Track   : Auto-advancing verified slices + Hard 3-Attempt Ceiling
   └── Explore Track : Bounded 2–3 probe loops/turn + Blocked-Evidence Halt
   │
   ▼
Phase 4: Evidence-Graded Acceptance (PASS | PARTIAL | FAIL | FALSIFIED) & Strict Deactivation
```

## Core Design Pillars

- **Explicit-only lifecycle (`disable-model-invocation: true`, `user-invocable: true`)**: Never hijacks routine coding or quick questions, and permanently deactivates after `Phase 4 (Closed)` unless explicitly re-invoked.
- **Audit-before-recommend pre-mortems**: Evaluates 2–3 viable routes side by side and stress-tests failure modes, hidden assumptions, scope cuts, and a measurable **Kill Criterion** (observable signal/command + concrete threshold) *before* locking a `[Recommended]` route.
- **Dual-track execution & hard circuit breakers**:
  - *`Build` (Deterministic Construction)*: Advances automatically across verified slices to avoid approval fatigue, pausing only at irreversible boundaries or a **Hard 3-Attempt Ceiling** (halting unconditionally on the 3rd failed verification attempt on a slice—or earlier on repeated root errors or Kill Criterion triggers—without allowing repeated semantic failures to masquerade as "mechanical repairs").
  - *`Explore` (Hypothesis-Driven Investigation)*: Runs bounded batches of 2–3 lightweight empirical probes per turn. Disproving a hypothesis with solid data is treated as valid progress (`FALSIFIED` stop-loss), halting only when two consecutive attempts fail to produce usable evidence.
- **Role-separated, two-file `.grill/<slug>/` ledger**:
  - `state.md` (*Required at Gate 1*): Head-first control board placing `Current Snapshot` at the top, followed by `Domain Redlines`, `Goal Contract`, `Route & Pre-Mortem`, and single-line `Plan`, `Findings Index`, and `Errors & Dead Ends` entries (~180-line soft watermark audited via `grill_ctl.py check-state`).
  - `evidence.md` (*On-demand*): Created only when raw command outputs, benchmark tables, or archived batches exceed ~15 lines; appended atomically via `grill_ctl.py append-evidence` (`[E1]`, `[E2]`, ...) without loading historical logs into context.
- **Deterministic Git hygiene & hunk-safe rollback (`scripts/grill_ctl.py`)**: Pure Python 3 standard-library helper that idempotently registers `.grill/` in `git rev-parse --git-path info/exclude` (across standard repos, worktrees, and submodules), auto-archives unfinished `.grill/` plans untouched for >=7 days, captures non-mutating `git stash create` worktree/index commit OIDs at Gate 2, and restores pre-existing dirty hunks byte-for-byte on slice rollback while removing only slice-created files.

## Repository Layout

```text
.
├── LICENSE
├── README.md
├── SKILL.md
├── assets/
│   └── logo.png
└── scripts/
    └── grill_ctl.py
```

## Installation

Repository: `https://github.com/Rockywei1/grill-to-proof`

Each one-command installer clones (or fast-forward updates) the skill into `~/.agents/skills/grill-to-proof`, removes redundant legacy shadow directories if present, and installs only runtime skill files (`SKILL.md` and `scripts/`) across **Claude Code**, **OpenAI Codex CLI**, **Google Gemini CLI**, **Google Antigravity (CLI / IDE / App)**, **Cursor**, and **OpenCode** (symlinks on macOS/Linux; `robocopy` directory mirrors on Windows to avoid Developer Mode symlink requirements and `ReparsePoint` scanner skips—re-run the block after updating to refresh mirrored copies).

### macOS & Linux

```bash
bash -c '
set -euo pipefail
src="$HOME/.agents/skills/grill-to-proof"
if [ -d "$src/.git" ]; then
  git -C "$src" pull --ff-only
else
  mkdir -p "$(dirname "$src")"
  git clone https://github.com/Rockywei1/grill-to-proof.git "$src"
fi

for legacy in \
  "$HOME/.gemini/antigravity/skills/grill-to-proof" \
  "$HOME/.gemini/antigravity-cli/skills/grill-to-proof"
do
  rm -rf "$legacy"
done

for dst in \
  "$HOME/.claude/skills/grill-to-proof" \
  "$HOME/.codex/skills/grill-to-proof" \
  "$HOME/.gemini/skills/grill-to-proof" \
  "$HOME/.gemini/config/skills/grill-to-proof" \
  "$HOME/.cursor/skills/grill-to-proof" \
  "$HOME/.config/opencode/skills/grill-to-proof"
do
  rm -rf "$dst"
  mkdir -p "$dst"
  for item in "$src"/*; do
    name="$(basename "$item")"
    case "$name" in
      assets|README.md|LICENSE|__pycache__) continue ;;
    esac
    ln -s "$item" "$dst/$name"
  done
  printf "[OK] %s -> %s\n" "$dst" "$src"
done
'
```

### Windows PowerShell

```powershell
$ErrorActionPreference = "Stop"
$src = "$env:USERPROFILE\.agents\skills\grill-to-proof"

if (Test-Path (Join-Path $src ".git")) {
    git -C $src pull --ff-only
    if ($LASTEXITCODE -ne 0) { throw "git pull failed with exit code $LASTEXITCODE" }
} else {
    $srcParent = Split-Path $src -Parent
    if (-not (Test-Path $srcParent)) {
        New-Item -ItemType Directory -Path $srcParent -Force | Out-Null
    }
    git clone https://github.com/Rockywei1/grill-to-proof.git $src
    if ($LASTEXITCODE -ne 0) { throw "git clone failed with exit code $LASTEXITCODE" }
}

$legacyTargets = @(
    "$env:USERPROFILE\.gemini\antigravity\skills\grill-to-proof",
    "$env:USERPROFILE\.gemini\antigravity-cli\skills\grill-to-proof"
)
foreach ($legacy in $legacyTargets) {
    if (Test-Path -LiteralPath $legacy) {
        $legacyItem = Get-Item -LiteralPath $legacy -Force
        if ($legacyItem.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            [IO.Directory]::Delete($legacy)
        } else {
            Remove-Item -LiteralPath $legacy -Recurse -Force
        }
    }
}

$targets = @(
    "$env:USERPROFILE\.claude\skills\grill-to-proof",
    "$env:USERPROFILE\.codex\skills\grill-to-proof",
    "$env:USERPROFILE\.gemini\skills\grill-to-proof",
    "$env:USERPROFILE\.gemini\config\skills\grill-to-proof",
    "$env:USERPROFILE\.cursor\skills\grill-to-proof",
    "$env:USERPROFILE\.config\opencode\skills\grill-to-proof"
)

foreach ($dst in $targets) {
    $parent = Split-Path $dst -Parent
    if (-not (Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $item = Get-Item -LiteralPath $dst -Force -ErrorAction SilentlyContinue
    if ($null -ne $item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        [IO.Directory]::Delete($dst)
    }
    if (-not (Test-Path -LiteralPath $dst)) {
        New-Item -ItemType Directory -Path $dst -Force | Out-Null
    }
    & robocopy $src $dst /MIR /XD .git assets __pycache__ /XF README.md LICENSE *.pyc /NFL /NDL /NJH /NJS /NC /NS | Out-Null
    if ($LASTEXITCODE -ge 8) {
        throw "robocopy failed for $dst with exit code $LASTEXITCODE"
    }
    Write-Host "[OK] $dst <= $src"
}
```

### Quick Install via `skills` CLI

```bash
npx skills add Rockywei1/grill-to-proof -g -y
```

## Invocation & Steering

| CLI Surface | Explicit Trigger | Host Behavior |
| :--- | :--- | :--- |
| **Claude Code / OpenCode** | `/grill-to-proof <task>` | Slash-routed user skill; auto-invocation blocked via `disable-model-invocation: true` |
| **Antigravity (CLI / IDE / App)** | `/grill-to-proof <task>` | Installed in unified `~/.gemini/config/skills/`; run `/skills reload` if added mid-session |
| **OpenAI Codex CLI** | `$grill-to-proof <task>` | Explicit `$skill` invocation; inspect installed skills via `/skills` |
| **Gemini CLI / Cursor** | `/grill-to-proof <task>`, `@grill-to-proof`, or named prompt | Where frontmatter flags are not enforced by the host, description gating restricts loading to explicit user requests |

During an active session, steer naturally in plain language at any turn: reply with compact option codes (`1A 2rec`), fast-track combined Gate 1+2 approval, switch between automatic slice progression and step-by-step sign-off, amend minor Goal Contract criteria in place, archive stale `.grill/` plans, run chat-only without `.grill/` files, or exit the protocol for a direct answer.

## License

Released under the [MIT License](LICENSE).
