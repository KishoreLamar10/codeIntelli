---
phase: 01-infrastructure-foundation
plan: 02
type: execute
wave: 1
depends_on: []
files_modified:
  - frontend/package.json
  - frontend/vite.config.ts
  - frontend/tsconfig.json
  - frontend/tsconfig.node.json
  - frontend/index.html
  - frontend/postcss.config.js
  - frontend/tailwind.config.js
  - frontend/src/main.tsx
  - frontend/src/App.tsx
  - frontend/src/index.css
  - frontend/Dockerfile
  - frontend/.dockerignore
autonomous: true
requirements: [INFRA-01]
user_setup: []

must_haves:
  truths:
    - "Vite dev server serves the React app and is reachable on host port 5173 from outside the container"
    - "The app renders a real (non-placeholder) shell that reports backend connectivity rather than blank space"
    - "TypeScript and Tailwind v3.4 are configured and the project type-checks"
  artifacts:
    - frontend/package.json
    - frontend/vite.config.ts
    - frontend/src/App.tsx
    - frontend/Dockerfile
    - frontend/tailwind.config.js
  key_links:
    - "vite.config.ts server.host=true and server.port=5173 so the container-bound dev server is reachable on the published host port"
    - "App.tsx fetches the backend /health endpoint to prove end-to-end wiring instead of showing mock data"
---

<objective>
Scaffold the React 18 + TypeScript 5 + Vite 5 + Tailwind v3.4 frontend and its development container so `docker compose up` brings up a reachable dev server at localhost:5173.

Purpose: Deliver the 6th service of INFRA-01 (React dev server) and prove end-to-end connectivity by having the shell query the backend /health endpoint — honoring the project's no-placeholder / real-data constraint.
Output: A type-checking Vite React app and its dev Dockerfile.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@./.claude/CLAUDE.md
</context>

<artifacts_this_phase_produces>
This plan contributes the following symbols (full phase list aggregated in Plan 04):
- Files: frontend/package.json, frontend/vite.config.ts, frontend/tsconfig.json, frontend/tsconfig.node.json, frontend/index.html, frontend/postcss.config.js, frontend/tailwind.config.js, frontend/src/main.tsx, frontend/src/App.tsx, frontend/src/index.css, frontend/Dockerfile, frontend/.dockerignore
- Docker service (consumed by Plan 04): frontend dev server on host port 5173
- Dev server binding: vite host 0.0.0.0 / port 5173
</artifacts_this_phase_produces>

<tasks>

<task type="auto">
  <name>Task 1: Vite + React + TypeScript + Tailwind project files</name>
  <read_first>
    - ./.claude/CLAUDE.md (Frontend stack table — React 18, TypeScript 5, Vite 5, Tailwind v3.4 versions and the "stay on v3.4" note)
    - .planning/REQUIREMENTS.md (UI-01/UI-02/UI-03 dark theme tokens — used here only to seed Tailwind theme, full UI work is Phase 3+)
  </read_first>
  <files>frontend/package.json, frontend/vite.config.ts, frontend/tsconfig.json, frontend/tsconfig.node.json, frontend/index.html, frontend/postcss.config.js, frontend/tailwind.config.js, frontend/src/index.css</files>
  <action>
    Create frontend/package.json with name "codeintelli-frontend", type "module", scripts dev ("vite"), build ("tsc -b && vite build"), preview ("vite preview"), typecheck ("tsc --noEmit"). dependencies: react ^18, react-dom ^18. devDependencies: typescript ^5, vite ^5, @vitejs/plugin-react (latest v5-compatible), @types/react ^18, @types/react-dom ^18, tailwindcss ^3.4, postcss ^8, autoprefixer ^10. Do NOT add D3, Framer Motion, Tanstack Query, or React Router here — those are pulled in by their owning phases (4/3/6) to keep the Phase 1 image build lean.
    Create frontend/vite.config.ts using @vitejs/plugin-react, with server: { host: true, port: 5173, strictPort: true } and a watch poll option (usePolling true) so file watching works inside Docker on Windows hosts.
    Create frontend/tsconfig.json (strict true, target ES2020, lib DOM + ES2020, jsx react-jsx, moduleResolution bundler, noEmit true) and frontend/tsconfig.node.json referencing vite.config.ts.
    Create frontend/index.html with a #root div and a module script importing /src/main.tsx; set the document title to "CodeIntelli".
    Create frontend/postcss.config.js wiring tailwindcss and autoprefixer plugins.
    Create frontend/tailwind.config.js with content globs ["./index.html","./src/**/*.{ts,tsx}"] and a theme.extend.colors map seeding the project dark tokens: bg #0A0A0F, surface #13131A, border #1E1E2E, indigo #6366F1, cyan #06B6D4 (per UI-01/UI-02; consumed fully in later phases).
    Create frontend/src/index.css with the three Tailwind layer directives (base, components, utilities) and a body background of the bg token.
  </action>
  <verify>
    <automated>grep -q "\"vite\"" frontend/package.json && grep -q "tailwindcss" frontend/package.json && grep -q "5173" frontend/vite.config.ts && grep -q "host: true" frontend/vite.config.ts && grep -q "react-jsx" frontend/tsconfig.json && grep -q "@tailwind" frontend/src/index.css</automated>
  </verify>
  <acceptance_criteria>
    - frontend/package.json declares react ^18 and react-dom ^18 in dependencies and tailwindcss ^3.4 in devDependencies
    - frontend/vite.config.ts sets server.host true and server.port 5173 (assert: `grep -c "5173" frontend/vite.config.ts` >= 1)
    - frontend/tailwind.config.js content globs include ./src/**/*.{ts,tsx}
    - frontend/tsconfig — tsconfig.json has jsx react-jsx and strict true
    - frontend/src/index.css contains all three @tailwind directives
  </acceptance_criteria>
  <done>All config files exist; package.json declares the pinned stack; vite is bound to 0.0.0.0:5173.</done>
</task>

<task type="auto">
  <name>Task 2: App shell with live backend health probe and dev Dockerfile</name>
  <read_first>
    - frontend/package.json (scripts + deps from Task 1)
    - frontend/vite.config.ts (server binding from Task 1)
    - ./.claude/CLAUDE.md (Infrastructure — frontend service node:20-alpine dev, port 5173)
  </read_first>
  <files>frontend/src/main.tsx, frontend/src/App.tsx, frontend/Dockerfile, frontend/.dockerignore</files>
  <action>
    Create frontend/src/main.tsx mounting React.StrictMode + App into #root and importing ./index.css.
    Create frontend/src/App.tsx as a real shell (no placeholder/mock data, per project constraint): on mount, fetch the backend health endpoint at the URL from import.meta.env.VITE_API_URL with a fallback of http://localhost:8000, read /health, and render one of three real states — a skeleton/"Checking services..." state while the request is in flight, a "All services healthy" state showing the per-dependency booleans returned by /health, and an error state showing the actual fetch/HTTP error message (never a generic message, per the project's real-error constraint). Use the seeded Tailwind dark tokens for layout. Do not fabricate any status — only render what /health actually returns.
    Create frontend/Dockerfile: base node:20-alpine, WORKDIR /app, copy package.json (and lockfile if present) then run npm install, copy the rest, expose 5173, default CMD npm run dev -- --host 0.0.0.0. This is a dev image (HMR), not a production nginx build.
    Create frontend/.dockerignore excluding node_modules, dist, .env, .vite.
  </action>
  <verify>
    <automated>grep -q "createRoot" frontend/src/main.tsx && grep -q "/health" frontend/src/App.tsx && grep -q "VITE_API_URL" frontend/src/App.tsx && grep -q "node:20-alpine" frontend/Dockerfile && grep -q "5173" frontend/Dockerfile && grep -q "node_modules" frontend/.dockerignore</automated>
  </verify>
  <acceptance_criteria>
    - frontend/src/App.tsx fetches the backend /health endpoint and renders loading, healthy, and error states from real response data (assert: `grep -c "/health" frontend/src/App.tsx` >= 1)
    - frontend/src/App.tsx contains no hardcoded fake status values — it derives display from the fetched response
    - frontend/Dockerfile uses node:20-alpine and a CMD that binds the dev server to host 0.0.0.0
    - frontend/.dockerignore excludes node_modules and .env
  </acceptance_criteria>
  <done>App shell renders real /health-driven states; dev Dockerfile builds a HMR-capable container exposing 5173.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| browser → backend API | Frontend issues cross-origin fetches to the FastAPI /health endpoint |
| build image → npm registry | npm install pulls dependencies during image build |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-01-04 | Information Disclosure | VITE_API_URL / build env | medium | mitigate | Only the non-secret API base URL is exposed to the client bundle; no API keys or secrets are referenced in frontend code (Vite inlines VITE_* vars into the client) |
| T-01-05 | Tampering | npm install (Dockerfile) | high | mitigate | Stack pinned from vetted CLAUDE.md frontend table; supply-chain review checkpoint enforced in Plan 04 before image build |
| T-01-06 | Spoofing | dev server bound 0.0.0.0 | low | accept | Local-demo scope; dev server reachable only on the developer host network per portfolio constraint |
</threat_model>

<verification>
- All frontend config and source files exist and contain the asserted identifiers
- vite is bound to 0.0.0.0:5173 (host: true)
- App.tsx queries the real backend /health endpoint (no mock data)
- Full runtime reachability of localhost:5173 is verified in Plan 04 after Compose brings the stack up
</verification>

<success_criteria>
- INFRA-01 (React dev server portion): a Vite React TypeScript app with a dev Dockerfile that Compose can run as the 6th service
- App shell honors the no-placeholder / real-data project constraint by rendering live backend health status
</success_criteria>

<output>
Create `.planning/phases/01-infrastructure-foundation/01-02-SUMMARY.md` when done
</output>
