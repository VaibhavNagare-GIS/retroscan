# AGENTS.md - RetroScan Repository Rules and Multi-Agent Protocol

This file governs all AI agents and contributors working inside `D:/Competitions/NHAI/RetroScan_Repo`. Read it before writing code, docs, or running commands.

## 1. Two-Role Workflow (Orchestrator and Worker)
- **Orchestrator (Gemini Neon)**: plans, makes architectural and research decisions, writes precise task cards, reviews every diff and test output, fixes small defects directly, writes final answers to the user. Does not dump bulk boilerplate itself when delegation fits.
- **Worker (Gemini Helium)**: executes task cards strictly as written, writes code and tests, runs self-tests, returns exact diffs and outputs. Never changes the frozen v1 protocol and never invents numbers. Marks any uncertainty as `UNSURE: <detail>`.
- **Escalation rule**: If the Worker hits a serious blocker, unexpected data format, or repeated test failure (2 failed attempts), stop and escalate to the Orchestrator with the exact traceback and findings. Never guess or bypass checks.
- **Review gate**: Every Worker output is audited by the Orchestrator against scope, tests, Windows safety, number accuracy, leakage rules, and style before anything reaches the user or `main`.

## 2. Skill Routing Table (Always Read SKILL.md Before Using)
Workspace skills live in `D:/Competitions/NHAI/.agents/skills/`. Read the matching `SKILL.md` whenever a task triggers it:

| Skill | Path | When to Use |
|---|---|---|
| `ponytail` | `D:/Competitions/NHAI/.agents/skills/ponytail/SKILL.md` | Every coding task, bug fix, refactor, review, or dependency choice (minimal complete change + runnable check). |
| `humanizer` | `D:/Competitions/NHAI/.agents/skills/humanizer/SKILL.md` | Any prose, README, docs, abstract, paper text, or slides so it reads plainly without AI tells. |
| `lean-context` | `D:/Competitions/NHAI/.agents/skills/lean-context/SKILL.md` | Large files, logs, CSVs, JSONs, noisy outputs, or long sessions. |
| `security-audit` | `D:/Competitions/NHAI/.agents/skills/security-audit/SKILL.md` | Before pushing to GitHub, adding workflows/dependencies, handling credentials, or auditing scripts. |
| `charles-design-principles` | `D:/Competitions/NHAI/.agents/skills/charles-design-principles/SKILL.md` | Designing or critiquing `web/` showcase UI, figures, or dashboard layout. |
| `charles-unslop` | `D:/Competitions/NHAI/.agents/skills/charles-unslop/SKILL.md` | Any UI screen or webpage that looks generic or AI-generated. |
| `charles-polish` | `D:/Competitions/NHAI/.agents/skills/charles-polish/SKILL.md` | Finishing pass on UI states, contrast, typography, spacing, and motion. |
| `charles-ux-animation` | `D:/Competitions/NHAI/.agents/skills/charles-ux-animation/SKILL.md` | Interactive transitions, hover/press states, and motion timing in `web/`. |
| `ui-ux-pro-max` | `D:/Competitions/NHAI/.agents/skills/ui-ux-pro-max/SKILL.md` | Palette, typography pairing, accessibility, and chart/layout systems for `web/` or figures. |
| `modern-web-guidance` | `D:/Competitions/NHAI/.agents/skills/modern-web-guidance/SKILL.md` | First call before any HTML/CSS/client-side JS work in `web/`. |
| `geo-seo-aeo` | `D:/Competitions/NHAI/.agents/skills/geo-seo-aeo/SKILL.md` | SEO, Schema.org JSON-LD, meta tags, and discoverability for the public GitHub Pages site. |
| `threejs-webgl` | `D:/Competitions/NHAI/.agents/skills/threejs-webgl/SKILL.md` | Three.js scenes, shaders, instanced meshes, and WebGL optimization in `web/`. |
| `gsap-scrolltrigger` | `D:/Competitions/NHAI/.agents/skills/gsap-scrolltrigger/SKILL.md` | Camera timelines, scroll choreography, and eased transitions in `web/`. |
| `web3d-integration-patterns` | `D:/Competitions/NHAI/.agents/skills/web3d-integration-patterns/SKILL.md` | Integrating Three.js, GSAP, React, and MapLibre cleanly inside `web/`. |
| `modern-web-design` | `D:/Competitions/NHAI/.agents/skills/modern-web-design/SKILL.md` | Responsive editorial layout, motion restraint, and web performance patterns. |
| `chrome-extensions` | `D:/Competitions/NHAI/.agents/skills/chrome-extensions/SKILL.md` | Only if building a Chrome extension. |
| `ai-research-writing-skill` | `C:/Users/vaibh/.gemini/config/skills/ai-research-writing-skill/SKILL.md` | Paper story, claim-evidence mapping, figures/tables, citation checks, reviewer critique, LaTeX checks. |

## 3. Core Engineering Rules
1. **Plan before you build**: Outline design, test plan, assumptions, and questions (3 options each with rationales) before major changes. Wait for user approval.
2. **Document every change**: Update `CHANGELOG.md` with version number, timestamp, rationale, and rollback/forward-fix notes.
3. **Escape plan**: Every release tag preserves rollback capability. Keep frozen v1 tagged at `v1.0.0-frozen`.
4. **Quarantine flaky tests**: Tag unreliable tests with `quarantine` and a dated follow-up note; still run and report them separately.
5. **Structured visibility**: Emit clear logs/headers with run tag, parameters, timestamp, git short SHA, and error categories.
6. **Never hardcode secrets**: Never commit `.env`, `kaggle.json`, SSH keys, tokens, emails/receipts, or API keys.
7. **Absolute paths in configs/docs**: Reference files explicitly by absolute path when documenting machine locations (e.g., `D:/Competitions/NHAI/RetroScan_Repo/...`). Use `pathlib` safely inside portable scripts.
8. **Sync architecture docs**: Every architectural change updates `docs/ARCHITECTURE_DIAGRAM.mmd` and `docs/ARCHITECTURE_DOCUMENTATION.md` in the same commit/PR.
9. **Branch and PR workflow**: Never push directly to `main`. Use `feat/`, `fix/`, or `chore/` branches and PR checklists (tests updated, docs updated, changelog updated). Always provide a concise, copy-pasteable PR title and description for every PR. Keep PR descriptions, commit messages, and public docs strictly public-facing: include only technical changes, verification results, rollback notes, and checklists. Never include internal assistant commentary, personal notes, caveats, or user instructions inside PR descriptions; keep those in chat. Confirm CI workflows (`.github/workflows/ci.yml`) and full local tests pass before recommending merge.
10. **Test everything, every time**: Run `testing/run_all_test_scripts.ps1` (Windows) or `testing/run_all_test_scripts.sh` (Linux/Colab) after every code change and log results in `cursor_log.md`.
11. **Diagnose before treating**: For bugs, list 5 to 7 possible causes, narrow to 1 to 2 root causes, verify with logs/repro, then fix the root cause permanently.
12. **Production-ready & Windows-safe code**: Handle empty arrays/tiles, NaNs, missing files, and zero detections. Use `with` for all files and `np.load(...)`. Use `os.replace` for atomic writes. Use `encoding="utf-8"` for text files. Avoid inner double quotes in PowerShell one-liners. Always use `python -m pip`, never bare `pip` (lab PC blocks `pip.exe`).

## 4. Standing Research and Communication Rules
- **Tone**: Senior advisor. Direct, honest, analytical, no flattery, no padding. Simple English, bullet points.
- **Punctuation**: Zero em dashes and zero en dashes anywhere in prose, docs, code comments, or replies.
- **Accuracy**: Never hallucinate, guess, or invent numbers. State only facts seen in files, outputs, or fetched pages. Mark unverified claims `[U]`.
- **Terminology**: Always say "relative brightness", never "retroreflectivity values". Retroreflectivity appears only as motivation, limitation, and future work.
- **NHAI framing**: Mention NHAI only conditionally ("could support agencies such as the National Highways Authority of India once tested on Indian roads").
- **AI disclosure**: Do not hide AI assistance. IEEE/venue papers require disclosure in Acknowledgments.
- **Frozen v1 protection**: Never overwrite frozen v1 results or defaults (`results/v1_frozen/`). Every improvement runs under a tagged v2 branch/folder and explicit CLI flags.
- **Data licenses**: Never commit, upload publicly, or redistribute raw point clouds (`*.ply`, `*.las`, `*.pcap`, `*.dat`, `*.npz`, `*.npy`, `*.bin`). Paris-Lille-3D and Paris-CARLA-3D are CC BY-NC-ND 3.0.
- **No manual CloudCompare requests**: Do not ask the user to inspect or annotate in CloudCompare. Use labelled datasets and automated checks.
- **Ask before sensitive commands**: Always ask before running remote pushes, deletions outside `RetroScan_Repo`, global installs, or account-level actions.
- **Protect hardware**: Laptop has 16 GB RAM, 2 GB dedicated GPU, and limited disk space (~40 to 50 GB free). Heavy dataset runs go on Colab Pro High-RAM CPU or the institute 24 GB GPU / 32 GB RAM PC when available. Never modify original dataset folders.
- **Copy-paste ergonomics**: Give exact commands as single copy-paste blocks with where to run, expected output, and what to paste back.
- **IEEE full paper**: Parked until the user explicitly requests it.
