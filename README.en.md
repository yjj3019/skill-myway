# skill-myway

> **한글**: [README.md](./README.md)

A personal collection of skills for Korean writing, office documents, security analysis, development logging, incident RCA, code review, prompt design, research briefs, restaurant reviews, evidence-first reviews, and proactive checks. The skill content lives in one set, and Claude Code, ChatGPT (Codex), and Grok Build all read the same `SKILL.md`. In Grok Bot the skill is stored from a conversation instead of installed as files.

## Skills

| Skill | What it does |
| --- | --- |
| `writing` | Writing and editing Korean blogs, technical posts, articles, and work documents. Includes personal-information checks and per-runtime adjustments. Auto-compares numbers, code, commands and URLs before and after an edit |
| `document-authoring` | Reader-focused technical documents, manuals, guides, reports, and source checks. Includes a checker for code blocks, tables, links and procedure elements |
| `visual-design` | Design, accessibility, and visual verification for interfaces and visual content, comparison against a reference screen, a CSS contrast calculator, and checks for animation, video, and GIF output |
| `office-docs` | PPTX/DOCX/XLSX authoring specs, long DOCX builds, reading HWP/HWPX sources, PPTX geometry, template-residue and chart-data checkers |
| `rhel-cve` | Red Hat-based RHEL CVE analysis and Confluence-ready Korean Markdown reports: single-CVE, multi-CVE/RHSB integration, explicit batch summary, and file-free validation answers. A requested xlsx, table, or column layout takes priority; web data is the baseline and Red Hat MCP is used for cross-checking; includes an RPM EVR comparator |
| `devlog` | Logs development history to Notion. Falls back to `SESSION_LOG.md` when not connected |
| `incident-rca` | Incident and error RCA: separates timeline, hypotheses, and evidence, then regression-prevention actions, with a report self-consistency checker |
| `code-review` | Code change review and weakened-test checks; feature work and bug fixes in existing code with call-path verification, porting to behave the same as a reference implementation (with a parity runner), and root-cause tracing with regression tests |
| `prompt-engineering` | Prompt structuring, review, and evaluation-case design, plus a repeated-evaluation tool and a SKILL.md format and limit checker |
| `research-brief` | Research briefs that state source grades and reference dates. Includes a checker that matches cited URLs against the opened-sources log |
| `restaurant-review` | Korean restaurant, cafe, and bar evaluation: confirms branch and business status via FORKPIN, cross-checks public records, expert guides, and verified-visit reviews by tier, and marks what could not be checked |
| `proactive-check` | Proactive check of what you hand over: reports only what needs you, suggests next steps, acts only after you say yes; scheduling is left to the host |
| `evidence-first` | Evidence-first review: completion evidence, stale/conflicting guidance, independent verification, with a citation-location checker |

## Installation

### Claude Code

```text
/plugin marketplace add yjj3019/skill-myway
/plugin install myway@skill-myway
```

On the command line, marketplace paths must start with `./`, e.g. `claude plugin marketplace add ./`. Update with `/plugin marketplace update skill-myway`.

### Codex

```sh
codex plugin marketplace add yjj3019/skill-myway
codex plugin add myway@skill-myway
```

Update with `codex plugin marketplace upgrade skill-myway`, remove with `codex plugin remove myway@skill-myway`. Restart the app after installing and confirm the version with `codex plugin list`.

**Turning skill descriptions on.** According to the [Codex skills documentation](https://learn.chatgpt.com/docs/build-skills?surface=cli), from 0.176.0 the initial skill list carries only names and locations, and descriptions are left out by default. To include them, add the following to `~/.codex/config.toml` and restart Codex. If a `[features]` table already exists, add only the line to it. Descriptions of every installed skill are then included, so the initial input grows.

```toml
[features]
omit_skill_descriptions = false
```

Measurement scope: codex-cli 0.179.0, one Korean Windows PC, one run per condition. Across 13 positive requests, the expected skill's `SKILL.md` was opened 2 times with descriptions omitted and 13 times with them included. The measurement used the run option `--disable omit_skill_descriptions`; for the `config.toml` route, only the appearance of descriptions in the list was checked, on the same version. Opening a file does not mean its content arrived intact or that answers improved. On this PC, Korean text read through Windows PowerShell 5.1 was garbled. Long descriptions are still cut short.

**On Korean Windows without PowerShell 7.** To avoid Windows PowerShell 5.1 garbling Korean text files as it reads them, put the line below, exactly as written, in `~/.codex/AGENTS.md` and restart Codex. If the file already exists, append the line instead of overwriting it. If a non-empty `~/.codex/AGENTS.override.md` exists, Codex reads that file in place of `AGENTS.md`, so add the line there.

```text
On Windows PowerShell 5.1, always add -Encoding UTF8 to Get-Content when reading any text file.
```

In a single run with descriptions on and this line in place (codex-cli 0.179.0, one PC), the expected skill activated for all 13 positive requests (13/13) and no skill activated for any of the 6 negative requests (6/6). Every `SKILL.md` that was read arrived with its Korean text intact. The model runs used an `AGENTS.md` in the working folder; for the user-level file, only the line's presence in the model input was checked. Answer quality was not judged.

### Grok Build

Grok Build reads the Claude Code marketplace, plugin, and skill format as-is. If you installed the plugin in Claude Code, no extra step is needed.

```sh
grok plugin marketplace add yjj3019/skill-myway
grok plugin install myway@skill-myway --trust
```

When a local folder is added as a marketplace, its folder name becomes the marketplace name. In that case omit the name, `grok plugin install myway --trust`, or use `myway@<folder-name>`. Update with `grok plugin update`.

To use the skills without the plugin, copy them to `~/.grok/skills` with the install script below.

### Grok Bot

Instead of installing files, store the skill from a conversation. Paste the `SKILL.md` content in one go and ask, for example:

> Save these instructions as the `writing` skill. Include inputs, verification steps, and the approval boundary.

If the team feature is available you can publish the skill to share it. Storage behavior varies by account and app UI, so confirm in the list.

### Claude App and ChatGPT Skills

Package an upload ZIP, then install it from the app's Skills menu.

```sh
python3 scripts/package_skill.py --skill writing
```

This produces `dist/myway-writing-<version>.zip`; the ZIP contains `<skill-name>/SKILL.md`, the license text, and the skill's `references/`. Upload menus and limits vary by account and app version.

An existing ZIP is never overwritten. Choose a new output directory when rebuilding.

### Installing Skills Directly

```sh
python3 scripts/install_skills.py --target all          # Claude Code, Codex, and Grok Build
python3 scripts/install_skills.py --target claude       # ~/.claude/skills
python3 scripts/install_skills.py --target grok         # ~/.grok/skills
python3 scripts/install_skills.py --dest <path>         # any location
```

To update a copy installation, pull the repository, then run `python3 scripts/install_skills.py --target codex --force`. The default skips existing names. Force replaces each matching skill directory but first moves the previous installation (including local edits and added files) to `.myway-backups/<timestamp>/<skill>` (a hidden folder inside the install folder) and prints that path. Copy the preserved directory back to recover. A `--link` installation follows the checkout as it changes. To recover it, use the original revision and reconnect with `--link --force`.

Run `python3 scripts/doctor.py --platform codex` to check the CLI and skill files in the default direct installation (a marketplace plugin install record counts as installed; without `--platform`, a platform with neither CLI nor skills is reported as not applicable and skipped). For a custom `--dest`, check `<skill>/SKILL.md` in that directory. Restart the agent to load the updated skills.

## Paths Read per Platform

| Platform | Marketplace | Plugin manifest | Skill path |
| --- | --- | --- | --- |
| Claude Code | `.claude-plugin/marketplace.json` | `plugins/myway/.claude-plugin/plugin.json` | `plugins/myway/skills/<name>/SKILL.md` |
| Codex | `.agents/plugins/marketplace.json` | `plugins/myway/plugin.json` (canonical), `.codex-plugin/plugin.json` (compat) | `plugins/myway/skills/` |
| Grok Build | `.grok-plugin/marketplace.json` (Claude format also works) | `plugins/myway/plugin.json` (optional) | `~/.grok/skills`, `~/.agents/skills`, plugin `skills/` |

Full requirements and unverified items are in [platform support status](docs/PLATFORMS.md).

## RHEL CVE Reports

`rhel-cve` accepts one CVE ID or Red Hat CVE URL for a single Markdown report, and integrates multiple CVEs or an RHSB into one report. It preserves explicit batch-summary requests and answers simple impact questions without creating a file. A requested xlsx, table, or column layout takes priority over the default report format. The skill's own `scripts/check_report.py` (under `plugins/myway/skills/rhel-cve/`) checks report title, filename, fixed sections, and package-table structure. It does not verify the truth of Red Hat data or citations.

Examples and test inputs use reserved fictional identifiers. Current Red Hat, EPSS, and CISA KEV values must be checked against live sources for each real request. Report blocked sources, fallback data, reduced scope, and unknown fields explicitly.

## Evaluation and Artifact Checks

`python3 scripts/run_eval.py --help` shows evaluation options. Every live model evaluation requires a call or time budget. Codex `workspace-write` requests a workspace write boundary; it does not prove OS/VM isolation or network blocking. If the summary has no skill-load event, skill selection remains unverified.

The [cross-format production and evaluation guide](docs/archive/GROWTH-WORKFLOW-2026-11-11.md) records the scope and limits of the proposed workflow; external orchestration and automatic recovery are not implied.

The M-2 call and grading tools (`scripts/m2_run.py`, `scripts/m2_grade.py`) for execution-based coding evaluation are preparation for the [M-2 plan](docs/M2-PLAN.md) (Korean); there are no real cases and no model calls yet. The grader runs standalone on the grading machine and needs Python 3.9 or later; a wrapper (`scripts/m2_grade_container.py`) runs it in a disposable Podman container, and `scripts/m2_make_dummy.py` makes dummy cases to check that.

Python requirements: scripts bundled with the skills (`plugins/myway/skills/*/scripts`) need 3.9 or later; the repository tools (`scripts/`, `tests/`) need 3.11 or later (D-085). Install test dependencies with `python -m pip install -r requirements-test.txt`. Grok evaluation uses `--trust` only for the runner's own temporary workspace; this is not a sandbox. Claude and Codex traces and partial timeout artifacts can contain sensitive data, so protect the results directory.

Use `--inspect-artifacts` with Codex or Grok targeted evaluations to inspect generated Office files in the isolated work folder. The checker examines basic PPTX/DOCX/XLSX structure, archive paths, macro markers, and external relationships. XLSX formula-cache and error state are reported separately. Structural checks do not prove expected calculation values, rendering quality, accessibility, or Excel/PowerPoint compatibility.

## Brand Profile

`office-docs` looks for brand settings in this order: values given in the request, `brand-profile.md` in the working directory, `~/.claude/myway/brand-profile.md`, and neutral defaults. The profile template is [brand-profile.md](plugins/myway/skills/office-docs/references/brand-profile.md). Organization-specific values are never stored in the repository.

For new, substantial DOCX/PPTX/XLSX files and long manuals, it normally shows a compact HTML structure preview before generating the file, then waits for explicit confirmation. If the user clearly asks for file generation or provides a complete type, scope, and structure with no open choices, skip the extra confirmation. Read/review-only work, small edits, and follow-up generation of an approved design also skip it. The preview summarizes structure and key content; it does not duplicate the full document.

## Companion Skills

For proposals, RFPs, slide decks, and submission reviews, use [ProposalSkills](https://github.com/yjj3019/ProposalSkills) as a separate plugin. This repository covers everyday writing, documents, security, incident analysis, and code review; proposal-only content, PPTX builds, and the submission gate live in ProposalSkills. Files are never copied between the two repositories.

## Verification and Maintenance

```sh
python3 scripts/validate_repo.py                        # structure, versions, sensitive patterns
python3 scripts/run_tests.py                            # treats 0 tests or skipped tests as failure
python3 scripts/package_skill.py --skill all            # upload ZIPs
```

The validator checks manifests, version consistency, skill guidance and reference files, script syntax, and sensitive patterns. Terms that cannot live in the repository are passed with `--terms <file>` or the `MYWAY_BANNED_TERMS_FILE` environment variable and are never committed.

The improvement plan in progress and its stage-by-stage status are in [improvement plan](docs/IMPROVEMENT-PLAN.md) (Korean); an earlier assessment is in [improvement review](docs/archive/IMPROVEMENT-REVIEW-2026-11-08.md). Quality criteria are in [quality bar](docs/QUALITY-BAR.md) and the skill authoring process in [skill authoring guide](docs/SKILL-AUTHORING.md). Review severity and evidence criteria are in [review contract](docs/REVIEW-CONTRACT.md), and quality comparisons for skill changes in [skill evaluation](docs/EVALUATION.md). Run blind comparison packets with `python3 scripts/blind_review.py --help`; simulated and real evaluations with `python3 scripts/simulate_eval.py` and `python3 scripts/run_eval.py --help`. See [verification status](docs/VERIFICATION.md) for verified scope and remaining unverified items. Historical execution results are in [evaluation results](docs/archive/EVALUATION-RESULTS-2026-11-01.md).

The measurement method and current measured state for each quality area are in the [maturity criteria](docs/MATURITY.md) (Korean draft; scores are assigned only to measured items).

When changing a skill, bump `VERSION` and the version in every platform manifest, and update `CHANGELOG.md`, `README.md`, and `README.en.md`. Verified and unverified items are recorded in [verification status](docs/VERIFICATION.md).

## License and Sources

Repository content is licensed under [Apache License 2.0](LICENSE) unless otherwise marked. The `document-authoring` and `visual-design` skills are licensed under their included MIT licenses, except that the checker in `visual-design/scripts` is Apache-2.0 as stated in that directory. Prior rights and public history for historical RHEL-derived material remain unverified; see the [license and source review](docs/LICENSES.md) for provenance and dependency conditions.

Criteria live in `docs/DECISIONS.md` and regression-prevention lessons in `docs/compound-log.md`.
