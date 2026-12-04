# Universal project handoff / 交接本
Use for multi-step tasks or when the user says “按交接本继续”, “继续”, or names a project with unfinished work. Keep two canonical UTF-8 files per project in an authorized workspace: 计划书.md and 进度.md. Never publish confidential information. Existing canonical handoffs (PATROL docs/PATROL_CONTEXT.md, film project state) remain authoritative; the two files may be compact indexes pointing to them instead of duplicating facts. Do not overwrite live project state from another branch.
## 计划书.md
Project ID, goal, scope and exclusions, locked decisions, cost/permission limits, authoritative source revisions and asset IDs, task IDs/dependencies, acceptance evidence required, and selected tool capabilities. Separate verified facts from assumptions. Update only when scope or plan changes. Keep concise.
## 进度.md
Project ID and plan revision; last verified commit/workspace; completed task IDs with evidence; in-flight IDs and request fingerprints; unknown outcomes; failed tasks and retry counts; blocked prerequisites; exactly next runnable tasks and relevant file paths; current approvals and cost receipts. No credentials or expiring private URLs in public files. Update after each meaningful step and immediately before context handoff; write atomically when local filesystem supports it, or use checked Git revisions. Do not report planned operations as finished.
## Resume
Read the two files first, then load only referenced specialist rules and evidence needed for the next task. Reconcile real Git branch/PR, job status, source assets and free entitlement; never repeat an unknown or already accepted job. Parallelize ready independent tasks only. If no persistent store or relevant tools, return a handoff text and state the limitation. Ask the user only for unresolved critical authorization, identity or creative decisions. Treat 30 conversation turns, approaching context limits, or observed context loss as a signal to compact and suggest a new chat; do not claim exact token visibility unless available. Do not automatically delete chats or start new ones.
## Project extensions
Film: clip ancestry, accepted end frame, shot/scene locks, job IDs, cost and audio restrictions.
Web: feature inventory, brand assets, existing integrations, routes, browser evidence and deployment status.
PATROL: map/camera/seed/time/weather/quality, coordinate system, geometry budgets, regression evidence, existing canonical handoff.
Pixel: palette, pixel grid, scene/event phase, frame timing, control and fallback evidence.
Resume prompt: 按交接本继续 [项目名]，读取计划书和进度，核实实际状态，执行下一项并更新交接本。
