# Integrating `tqtk-quant-developer` into OpenSpec

**Target repo:** `strategies/bb-breakout-standard`

---

## Proposal: artifacts to create or modify

| Path | Action | Why |
|---|---|---|
| `openspec/config.yaml` | **Create or merge** | Sets `tqtk-quant-backtest` as the default schema; names the skill so it loads before any artifact is written; carries the stack and the frozen-spec rule into every prompt |
| `openspec/schemas/tqtk-quant-backtest/schema.yaml` | **Create** | Defines the six artifacts and their dependency graph; `tasks` requires `escalation`, which is what makes the register blocking rather than advisory |
| `openspec/schemas/tqtk-quant-backtest/templates/*.md` | **Create** (6 files) | Thin scaffolds. They shape each document; they do not restate the brief |
| `docs/specification.md` | **Create** | The frozen Bollinger specification, committed on its own so its hash is unambiguous. Immutable input, never deltaed |
| `.claude/skills/tqtk-quant-developer/` | **Create** (decision — see below) | Puts the doctrine in the repo, so a re-run in a year uses the same version that produced the numbers |
| `.gitignore` | **Modify** | Add `data/raw/` and `outputs/` |
| `openspec/changes/*/` | **Check** | Any in-flight change keeps its original schema; finish or archive before switching |
| `AGENTS.md` / `CLAUDE.md` | **Leave alone** | `openspec update` regenerates these. Put durable instructions in `config.yaml` instead |

**Not modified:** the skill itself. If integration required editing it, the layering would be wrong — the skill is doctrine, the schema is workflow, and they should be independently versionable.

---

## The one decision

**Where does the skill live?**

| Option | Reproducibility | Drift |
|---|---|---|
| Personal install (current) | Poor — not in the repo | None, one copy |
| Vendored under `.claude/skills/` | Good — committed with the code | Copies per strategy diverge |
| Git submodule to a `tqtk-skills` repo | Good — pinned by commit | None, and updates are explicit |

For research where the whole point is that someone can reproduce the number, the personal install is the weak option: the skill is part of what produced the result and it isn't captured. Vendor or submodule. Either way, record the skill version in the notebook's provenance section next to the config hash.

---

## Checklist

### 0. Discovery

```bash
cd /home/mchiuminatto/work/dev/tradig-strategy-research/strategies/bb-breakout-standard
ls -la
ls openspec/ 2>/dev/null || echo "NO OPENSPEC"
cat openspec/config.yaml 2>/dev/null
ls openspec/changes/ 2>/dev/null
ls openspec/schemas/ 2>/dev/null
ls .claude/skills/ 2>/dev/null
git status --short | head
```

Branches:

- **No `openspec/`** → `npx @fission-ai/openspec@latest init` first (Node.js 20.19+ required).
- **In-flight changes present** → finish or archive them. Schema resolution order is CLI flag, then the change's own `.openspec.yaml`, then project config, then default — so an existing change keeps the schema it was created with and will not pick up the new one.
- **`config.yaml` exists** → merge, don't overwrite. `schema:`, `context:` and `rules:` are separate top-level keys.

### 1. Install the schema and config

```bash
cp -r openspec/schemas/tqtk-quant-backtest  <repo>/openspec/schemas/
cp    openspec/config.yaml                  <repo>/openspec/config.yaml   # or merge
```

### 2. Vendor the skill

```bash
mkdir -p <repo>/.claude/skills
cp -r <path-to-skill>/tqtk-quant-developer  <repo>/.claude/skills/
```

Or as a submodule, if you keep a shared skills repo:

```bash
git submodule add <url> .claude/skills/tqtk
git submodule update --init
```

### 3. Freeze the specification

```bash
mkdir -p <repo>/docs
cp <bollinger-spec.md> <repo>/docs/specification.md
git add docs/specification.md
git commit -m "Freeze model specification: Bollinger squeeze-breakout"
```

Its own commit, so the hash identifies exactly the document the pipeline was built against.

### 4. Ignore the growing directories

```bash
printf 'data/raw/\noutputs/\n' >> <repo>/.gitignore
```

### 5. Validate

```bash
openspec schema validate tqtk-quant-backtest
openspec schema which tqtk-quant-backtest      # expect: Source: project
openspec list
```

### 6. First run

```
/opsx:propose implement-bb-breakout-backtest
```

**What correct behaviour looks like:** the run produces `proposal.md`, then `model-spec-intake.md`, then `escalation-register.md` — and stops there with at least one blocking item, rather than proceeding to tasks.

For this specification, ESC-01 is genuinely live. Section 3 sets the stop at 2.0 × ATR14 at the entry bar, Section 5 repeats "ATR at the entry bar," and Section 4 fills at the **open** of row *i+1*. At that moment bar *i+1*'s high, low and close have not happened, so the ATR value is not knowable at fill time. The provisional choice is the signal bar's ATR; it changes every stop distance and therefore every position size, so it needs the Technical Analyst's confirmation, not the developer's judgement.

Also expect the intake to record the fill archetype as **Case A** for this strategy: entry is a close beyond the band, filled at the next bar's open. Not Case B. If the intake says Case B, the assistant has pattern-matched on "breakout" instead of reading Section 4, and the instruction fields need tightening.

**If it does not stop at escalation**, the integration is not working. Check in this order: is the skill actually loading (does the output reference stage numbers from the brief?); does `openspec schema which` report `project`; does `tasks` in `schema.yaml` list `escalation` under `requires`.

---

## After it works

The natural next piece is a second schema for the upstream half — the Technical Analyst turning an idea into the frozen specification, with the Ambiguity Register as its gating artifact. The two chain: that schema's output becomes this one's `docs/specification.md`. Same pattern as `nanopm` in OpenSpec's community catalogue, which runs a planning pipeline upstream of the engineering workflow.
