<p align="center">
  <img src="assets/logo.png" alt="grill-to-proof" width="720">
</p>

# grill-to-proof

An explicit-invocation Agent Skill (`SKILL.md`) that turns coding and research agents into adversarial collaborators—enforcing read-only reconnaissance, high-leverage requirement grilling, pre-mortem route audits with explicit kill criteria, isolated state persistence, and evidence-graded acceptance before closing high-stakes work.

Instead of rushing into speculative edits or rubber-stamping weak assumptions, `grill-to-proof` separates deterministic construction (`Build`) from empirical investigation (`Explore`) and treats rigorous hypothesis falsification as a valid, successful stop-loss outcome.

## Why It Exists

Left unguided on ambiguous or high-risk tasks, autonomous CLI agents fail in predictable patterns: inventing unverified facts, anchoring on their first design guess, looping ad-hoc patches on broken premises, losing constraints across `/compact` summaries, or declaring victory from happy-path static reading.

`grill-to-proof` replaces free-form improvisation with five gated phases (`Phase 0` through `Phase 4`) and two hard approval boundaries (`Gate 1` for the Goal Contract, `Gate 2` before any project file mutation).

## Workflow Architecture

```text
Phase 0: Task Resolution & Read-Only Recon
   │
   ▼
Phase 1: High-Leverage Grilling (2–3 questions/turn, 2–3 rounds max)
   │
   ═══► GATE 1: Lock Goal Contract (creates .grill/<slug>/state.md)
   │
   ▼
Phase 2: Side-by-Side Candidate Routes ──► Adversarial Pre-Mortem & Kill Criterion ──► Actionable Plan
   │
   ═══► GATE 2: Mutation Fence Approval (records dirty-worktree baseline)
   │
   ▼
Phase 3: Track-Aware Execution & Differentiated Circuit Breaker
   ├── Build Track   : Auto-advancing verified slices + 2-Strike Semantic Halt
   └── Explore Track : Bounded 2–3 probe loops/turn + Blocked-Evidence Halt
   │
   ▼
Phase 4: Evidence-Graded Acceptance (PASS | PARTIAL | FAIL | FALSIFIED) & Clean Exit
```

## Core Design Pillars

- **Manual-only activation (`disable-model-invocation: true`)**: Never hijacks routine coding or quick questions. Loads strictly when invoked on demand via `/grill-to-proof` or `$grill-to-proof`.
- **Audit-before-recommend pre-mortems**: Evaluates 2–3 viable routes side by side and stress-tests failure modes, hidden assumptions, scope cuts, and an observable **Kill Criterion** *before* locking a `[Recommended]` route—preventing autoregressive confirmation bias.
- **Dual-track execution & differentiated circuit breakers**:
  - *`Build` (Deterministic Construction)*: Advances automatically across verified slices to avoid approval fatigue, pausing only at irreversible boundaries or a **2-Strike Semantic Halt** (allowing up to 2 local syntax/import repairs per slice while halting immediately on repeated semantic failures or Kill Criterion triggers).
  - *`Explore` (Hypothesis-Driven Investigation)*: Runs bounded batches of 2–3 lightweight empirical probes per turn. Disproving a hypothesis with solid data is treated as valid progress (`FALSIFIED` stop-loss), halting only when two consecutive attempts fail to produce usable evidence.
- **Role-separated, demand-driven `.grill/<slug>/` state**:
  - `state.md` (*Required at Gate 1*): Head-first control board placing `Current Snapshot` at the top, followed by `Domain Redlines`, `Goal Contract`, `Route & Pre-Mortem`, and single-line `Plan`, `Findings Index`, and `Errors & Dead Ends` entries (~180-line soft watermark via lossless batch folding and same-root dead-end consolidation).
  - `evidence.md` (*On-demand*): Created only when raw command outputs, benchmark tables, or archived batches exceed ~15 lines; referenced by `[E#]` tags and read selectively during verification.
  - `glossary.md` (*On-demand*): Created only when unfamiliar cross-domain terminology affects task decisions; synced at milestones for live human reference and never read back by the agent (zero token overhead).
- **Compaction survival & dirty-worktree safety**: Automatically registers `.grill/` in the local Git exclude path (`git rev-parse --git-path info/exclude` across standard repos, worktrees, and submodules), records pre-existing uncommitted files before Gate 2, bans blanket destructive Git rollbacks (`git reset --hard`, `git checkout -- .`, `git restore .`), and re-reads both `SKILL.md` and `state.md` after context compaction.
- **Adaptive register & anti-handwaving closure**: Matches the user's demonstrated technical fluency while translating newly introduced cross-domain trade-offs into plain practical consequences. Requires reproducible commands, raw output excerpts, and boundary/negative checks for executable tasks—or quantitative unit-economics bounds and counter-argument stress tests for analytical work.

## Repository Layout

```text
.
├── LICENSE
├── README.md
├── SKILL.md
└── assets/
    └── logo.png
```

## Installation

Repository: `https://github.com/Rockywei1/grill-to-proof`

Each one-command installer clones (or fast-forward updates) the skill into `~/.agents/skills/grill-to-proof` and installs only runtime skill files across **Claude Code**, **OpenAI Codex CLI**, **Google Gemini CLI**, **Google Antigravity (IDE / App / CLI)**, **Cursor CLI**, and **OpenCode CLI** (excluding `.git`, `assets/`, `README.md`, and `LICENSE`).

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

for dst in \
  "$HOME/.claude/skills/grill-to-proof" \
  "$HOME/.codex/skills/grill-to-proof" \
  "$HOME/.gemini/skills/grill-to-proof" \
  "$HOME/.gemini/antigravity/skills/grill-to-proof" \
  "$HOME/.gemini/antigravity-cli/skills/grill-to-proof" \
  "$HOME/.gemini/config/skills/grill-to-proof" \
  "$HOME/.cursor/skills/grill-to-proof" \
  "$HOME/.config/opencode/skills/grill-to-proof"
do
  rm -rf "$dst"
  mkdir -p "$dst"
  for item in "$src"/*; do
    name="$(basename "$item")"
    case "$name" in
      assets|README.md|LICENSE) continue ;;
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

$targets = @(
    "$env:USERPROFILE\.claude\skills\grill-to-proof",
    "$env:USERPROFILE\.codex\skills\grill-to-proof",
    "$env:USERPROFILE\.gemini\skills\grill-to-proof",
    "$env:USERPROFILE\.gemini\antigravity\skills\grill-to-proof",
    "$env:USERPROFILE\.gemini\antigravity-cli\skills\grill-to-proof",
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
    & robocopy $src $dst /MIR /XD .git assets /XF README.md LICENSE /NFL /NDL /NJH /NJS /NC /NS | Out-Null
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

| CLI Surface | Explicit Trigger | Notes |
| :--- | :--- | :--- |
| **Claude Code** | `/grill-to-proof <task>` | Auto-invocation disabled via `disable-model-invocation: true` |
| **Antigravity CLI / IDE** | `/grill-to-proof <task>` | Run `/skills reload` if installed during an active session |
| **OpenAI Codex CLI** | `$grill-to-proof <task>` | Inspect installed skills anytime via `/skills` |
| **Gemini CLI / Cursor / OpenCode** | `/grill-to-proof <task>` or named prompt | Loaded on explicit user request |

During an active session, steer naturally in plain language at any turn: reply with compact option codes (`1A 2rec`), fast-track combined Gate 1+2 approval, switch between automatic slice progression and step-by-step sign-off, amend minor Goal Contract criteria in place, run chat-only without `.grill/` files, or exit the protocol for a direct answer.

## License

Released under the [MIT License](LICENSE).
