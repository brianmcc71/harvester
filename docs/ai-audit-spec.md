# AI Audit – Project Brief for Claude Code

This is the spec for building the polished, shippable version of the AI Audit tool. The Python prototype in `tracker.py` and `report.py` is the reference implementation — it proves the core approach works. Your job is to productise it.

## Product summary

A downloadable Windows application that tracks a single user's PC activity for a week and produces a personalised AI opportunity audit report. Sold as a one-shot audit at ~€79. Target customer: individual knowledge workers, SME owners auditing themselves, anyone curious about where AI could help them.

**Positioning:** like Spotify Wrapped for your work week, with AI-specific recommendations. Delight-first, not surveillance.

## Non-goals (explicitly out of scope for v1)

- Multi-user / team / company features
- Real-time dashboards
- Continuous monitoring beyond the audit week
- macOS or Linux support (v1.1+)
- Phone app (iOS restrictions make this impractical as a seamless install)
- RPA execution or workflow automation
- Integrations with business software
- SOC 2 / ISO 27001 (address when team product exists)

## Success criteria for v1

1. A user can buy, download, install, and start tracking in under 5 minutes.
1. Installer does not get flagged by Windows SmartScreen or major antivirus.
1. Tracker runs unobtrusively for 7 days with negligible battery/performance impact.
1. Report generation produces a visually polished, personalised PDF within 2 minutes of clicking "Generate".
1. A first-time user can complete the entire flow without contacting support.

## Architecture

```
┌─────────────────────┐         ┌──────────────────────┐
│   Windows Desktop   │  HTTPS  │    Backend API       │
│      App (Tauri)    │◄───────►│  (Node/Fastify)      │
│                     │         │                      │
│  - Tracker service  │         │  - Auth (magic link) │
│  - Local SQLite     │         │  - Licence mgmt      │
│  - Report trigger   │         │  - Stripe webhook    │
│  - UI (web view)    │         │  - Report pipeline   │
└─────────────────────┘         │  - Claude API calls  │
                                │  - PDF generation    │
                                └──────────────────────┘
                                          │
                                          ▼
                                ┌──────────────────────┐
                                │ Landing + Checkout   │
                                │  (Next.js / Vercel)  │
                                └──────────────────────┘
```

**Why Tauri over Electron:** smaller binary (~5MB vs ~100MB), fewer AV false positives, Rust backend for the tracker, web frontend for UI. Matches the need for a trustworthy-feeling install.

**Why process-on-server not on-device:** keeps the Claude API key off user machines, enables you to improve the analysis pipeline without shipping updates, lets you build a dataset of patterns (fully anonymised) to improve future reports.

## Component specs

### 1. Windows desktop app (Tauri)

**Tracker service (Rust):**

- Port the logic from `tracker.py`: sample active window, app, browser URL, idle time every 30s
- Store in local SQLite at `%APPDATA%\AIAudit\tracker.db`
- Run as a background service/tray app; start on user login via scheduler
- CPU budget: < 0.5% average
- Memory budget: < 50MB
- Pause automatically when idle > 2 min
- Local encryption of the SQLite file (SQLCipher)

**UI (web view inside Tauri):**

- First-run wizard: welcome, consent screen (explicit list of what's captured), role selection (optional, improves report quality), start tracking button
- Dashboard: days tracked so far, simple chart of daily activity, "Generate Report" button (disabled until 3+ days of data)
- Settings: pause/resume, excluded apps list (user can exclude e.g. banking apps), delete all data
- After report generation: download PDF, option to share AI Readiness Score graphic

**Browser URL capture:**

- Use UI Automation on Windows for Chrome, Edge, Firefox, Brave, Arc
- Capture domain only, never query strings or path
- Fallback to parsing window title if UI Automation fails

### 2. Backend API (Node.js / Fastify or similar)

**Endpoints:**

- `POST /auth/magic-link` – send login email
- `POST /auth/verify` – verify magic link token, return session
- `GET /licence/status` – check if user has paid for an audit
- `POST /audit/submit` – receive aggregated data (not raw samples), queue analysis
- `GET /audit/status/:id` – poll for report completion
- `GET /audit/report/:id` – download PDF

**Data handling:**

- Desktop app aggregates locally before sending (same logic as `aggregate()` in `report.py`)
- Never receives raw window titles containing potentially sensitive info — titles are hashed into pattern signatures on-device
- Data retention: 90 days, then auto-delete from server

**Analysis pipeline:**

- Takes aggregated summary
- Runs the prompt from `report.py` against Claude Opus
- Matches top pattern to a "quick win" from a curated library (see below)
- Renders PDF via Puppeteer from HTML template
- Stores PDF in S3-compatible storage with signed URL

### 3. Quick win library

A versioned collection of pre-built deliverables, each mapped to one or more detected patterns. Each quick win has:

- `id` (e.g. `email-responder-v1`)
- `pattern_matchers` (rules like "outlook.exe > 5h/week AND similar reply patterns detected")
- `deliverable_type` (claude_project | prompt_pack | sheets_template | etc.)
- `template_content` (with variables like `{{user_role}}`, `{{top_domain}}`)
- `render_function` (fills the template based on user data)

Start with these 10 for v1:

1. Heavy email responder → Claude Project system prompt
1. Meeting-heavy schedule → Meeting notes template + summarisation prompt
1. Research-heavy work → Research agent prompt pack
1. Spreadsheet-heavy → Excel/Sheets AI formula cheat sheet
1. Content creation → Writing voice-matching Claude Project
1. Customer support patterns → Response template pack
1. Sales/CRM patterns → Sales follow-up prompt pack
1. Developer patterns → Claude Code setup guide + MCP recommendations
1. Social media-heavy → Content calendar + caption prompt pack
1. Generic / unclear pattern → "Start here" AI toolkit

### 4. Landing page + checkout (Next.js / Vercel)

- Hero: "Find out where AI can save you 10+ hours a week"
- How it works (3 steps)
- Sample report preview (anonymised)
- Privacy section (what we capture, what we don't)
- FAQ
- Stripe checkout, €79 one-time
- Post-purchase: email with download link + licence key

## Build phases

**Phase 1 (week 1-2): Core desktop app**

- Port tracker to Rust
- Tauri shell with basic UI
- SQLite with encryption
- Installer (MSI) with code signing
- Test on Windows 10/11, fresh VMs, various AV configs

**Phase 2 (week 3): Backend + auth**

- Magic link auth
- Licence management
- Upload endpoint
- Analysis pipeline with Claude API
- PDF generation

**Phase 3 (week 4): Landing + payments**

- Landing page
- Stripe integration
- Post-purchase email flow
- Licence key delivery

**Phase 4 (week 5): Quick win library + polish**

- Build 10 starter quick wins
- Matching logic
- End-to-end testing with real data (Brian's own week)
- Refine analysis prompts based on report quality

**Phase 5 (week 6): Beta + ship**

- 5-10 friendly beta users at €29
- Iterate on report quality feedback
- Public launch

## Legal / compliance (Ireland / EU)

- Privacy policy (GDPR compliant) — user is data controller of their own data, you are processor
- Data processing agreement template
- Cookie policy for landing page
- Terms of service
- Explicit consent flow in first-run wizard
- Right to deletion: "Delete all my data" button wipes server and local
- Budget €1,500-2,000 for solicitor-reviewed templates

## Costs to run (per audit)

- Claude Opus analysis: ~€0.20
- Pattern matching / PDF generation: ~€0.05
- Email (magic link + delivery): ~€0.01
- Storage: negligible
- Stripe fees: ~€2.50
- **Total COGS: ~€3, gross margin ~96% at €79**

## Brand / design direction

- Visual: editorial, like a smart newsletter (think The Browser, Readwise)
- Not corporate SaaS, not techy — feels like something a thoughtful individual designed
- Colour: one accent colour (amber or deep green), otherwise black/white/grey
- Typography: a serif for headlines, sans for body
- Report is the hero artefact — spend real design time here

## Reference implementation

The Python prototype in this repo demonstrates:

- The exact capture scope and sampling approach (`tracker.py`)
- The aggregation logic that keeps token usage low (`report.py::aggregate`)
- The analysis prompt that produces good reports (`report.py::ANALYSIS_PROMPT`)
- The HTML report template (`report.py::HTML_TEMPLATE`)

These should be treated as proven patterns to port, not starting points to reinvent.

## Open questions for Brian

1. Sole trader / Ltd company structure for the product entity?
1. Pricing tiers — only €79 v1, or also €149 "deluxe" with human review?
1. Affiliate tracking for when users buy recommended tools?
1. White-label option for consultants later?
