"""
AI Audit Report Generator

Reads tracker.db, aggregates the last 7 days of activity, sends the patterns
to the Claude API, and produces a personalised HTML report.

Setup:
    pip install anthropic
    Set environment variable ANTHROPIC_API_KEY=sk-ant-...

Run:
    python report.py

Output:
    report.html (open in browser)
"""

import sqlite3
import os
import sys
import json
from datetime import datetime, timedelta
from collections import Counter, defaultdict

try:
    from anthropic import Anthropic
except ImportError:
    print("Missing anthropic SDK. Run: pip install anthropic")
    sys.exit(1)

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.db")
REPORT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "report.html")
SAMPLE_INTERVAL_SECONDS = 30  # must match tracker.py

# App name -> friendly category mapping. Extend as needed.
APP_CATEGORIES = {
    "chrome.exe": "Browser",
    "firefox.exe": "Browser",
    "msedge.exe": "Browser",
    "brave.exe": "Browser",
    "arc.exe": "Browser",
    "outlook.exe": "Email",
    "thunderbird.exe": "Email",
    "excel.exe": "Spreadsheet",
    "winword.exe": "Word Processing",
    "powerpnt.exe": "Presentation",
    "teams.exe": "Communication",
    "slack.exe": "Communication",
    "zoom.exe": "Video Meeting",
    "discord.exe": "Communication",
    "code.exe": "Development",
    "cursor.exe": "Development",
    "windowsterminal.exe": "Development",
    "notion.exe": "Notes/Docs",
    "obsidian.exe": "Notes/Docs",
    "explorer.exe": "File Management",
    "spotify.exe": "Media",
}


def load_events(days=7):
    """Load events from the last N days."""
    if not os.path.exists(DB_PATH):
        print(f"No tracker database found at {DB_PATH}")
        print("Run tracker.py first for at least a few days.")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat()
    c.execute("""
        SELECT timestamp, app_name, window_title, browser_domain, idle_seconds
        FROM events
        WHERE timestamp > ?
        ORDER BY timestamp
    """, (cutoff,))
    rows = c.fetchall()
    conn.close()
    return rows


def aggregate(events):
    """Turn raw samples into summary statistics for the LLM."""
    if not events:
        return None

    total_samples = len(events)
    total_minutes = (total_samples * SAMPLE_INTERVAL_SECONDS) / 60

    app_time = Counter()
    domain_time = Counter()
    window_titles_by_app = defaultdict(Counter)
    hourly_activity = Counter()
    category_time = Counter()

    context_switches = 0
    last_app = None

    for ts, app, title, domain, idle in events:
        app_time[app] += SAMPLE_INTERVAL_SECONDS
        category = APP_CATEGORIES.get(app, "Other")
        category_time[category] += SAMPLE_INTERVAL_SECONDS

        if domain:
            domain_time[domain] += SAMPLE_INTERVAL_SECONDS

        if title:
            window_titles_by_app[app][title] += 1

        hour = datetime.fromisoformat(ts).hour
        hourly_activity[hour] += 1

        if last_app and app != last_app:
            context_switches += 1
        last_app = app

    # Convert seconds to minutes for the summary
    top_apps = [(a, round(s / 60, 1)) for a, s in app_time.most_common(15)]
    top_domains = [(d, round(s / 60, 1)) for d, s in domain_time.most_common(20)]
    top_categories = [(c, round(s / 60, 1)) for c, s in category_time.most_common()]

    # Top window titles per app (these are the golden signal for pattern detection)
    top_titles_per_app = {}
    for app, titles in window_titles_by_app.items():
        if app_time[app] > 300:  # only include apps with >5min total usage
            top_titles_per_app[app] = titles.most_common(10)

    return {
        "total_hours_tracked": round(total_minutes / 60, 1),
        "total_samples": total_samples,
        "date_range": {
            "start": events[0][0],
            "end": events[-1][0],
        },
        "top_apps_minutes": top_apps,
        "top_domains_minutes": top_domains,
        "top_categories_minutes": top_categories,
        "top_window_titles_per_app": top_titles_per_app,
        "context_switches": context_switches,
        "hourly_activity_distribution": dict(sorted(hourly_activity.items())),
    }


ANALYSIS_PROMPT = """You are an expert AI productivity consultant analysing a week of someone's actual computer usage data to produce a personalised AI audit report. The user has paid for this report and expects genuinely useful, specific, actionable recommendations.

Here is their usage data for the past week:

{summary_json}

Produce a JSON response with this exact structure:

{{
  "week_in_numbers": {{
    "headline_stat": "A single striking stat, e.g. 'You spent 14.2 hours in email this week'",
    "supporting_stats": ["3-5 short interesting observations, each one sentence"]
  }},
  "time_breakdown_commentary": "2-3 sentences commenting on how they spend their time, tone should be observational and non-judgemental, like a thoughtful friend who noticed something.",
  "top_opportunities": [
    {{
      "title": "Short catchy title for the opportunity",
      "pattern_detected": "Specific pattern you saw in the data with actual numbers",
      "estimated_hours_saved_per_week": 2.5,
      "difficulty": 2,
      "recommended_tool": "Specific tool name, e.g. 'Claude Projects' or 'Superhuman AI'",
      "how_to_start": "One paragraph with concrete first step",
      "why_this_matters": "One sentence on the ROI or career angle"
    }}
  ],
  "free_quick_win": {{
    "title": "What we built for you",
    "description": "2-3 sentence description of a specific AI tool/prompt/template tailored to their #1 pattern",
    "deliverable_type": "One of: claude_project, prompt_pack, sheets_template, browser_bookmarklet, custom_gpt",
    "deliverable_content": "The actual content - if it's a prompt pack, include the prompts. If it's a Claude Project setup, include the system prompt. Make it real and usable, not a placeholder."
  }},
  "skills_to_learn": [
    {{
      "skill": "Name of the skill",
      "why_relevant_to_you": "One sentence tying it to their observed behaviour",
      "resource": "Specific starting resource"
    }}
  ],
  "ai_readiness_score": {{
    "overall": 62,
    "tool_adoption": 70,
    "workflow_efficiency": 55,
    "ai_native_tasks": 45,
    "automation_potential": 78,
    "commentary": "One sentence explaining the score"
  }},
  "whats_next": "2-3 sentences closing the report with a forward-looking note"
}}

Rules:
- Provide EXACTLY 5 top_opportunities, ranked by (hours_saved / difficulty).
- Provide EXACTLY 3 skills_to_learn.
- Be specific. Generic advice like "use ChatGPT more" is a failure mode. Reference actual apps and domains from their data.
- If you see patterns suggesting a specific profession (lots of coding apps = developer, lots of Excel + Outlook = analyst/finance, lots of design tools = designer), tailor recommendations to that.
- The free_quick_win MUST be something concrete they can copy-paste and use today. A real system prompt, real template, real prompts. Not a description.
- Tone: like a smart, slightly irreverent friend. Not corporate. Not sycophantic.
- Return ONLY valid JSON, no preamble, no markdown fences.
"""


def analyse_with_claude(summary):
    client = Anthropic()
    prompt = ANALYSIS_PROMPT.format(summary_json=json.dumps(summary, indent=2))

    print("Sending data to Claude for analysis...")
    response = client.messages.create(
        model="claude-opus-4-7",
        max_tokens=8000,
        messages=[{"role": "user", "content": prompt}],
    )

    text = response.content[0].text.strip()
    # Strip markdown fences if the model added them despite instructions
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        if text.startswith("json"):
            text = text[4:].strip()

    return json.loads(text)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Your AI Audit</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    max-width: 780px; margin: 0 auto; padding: 40px 20px;
    color: #1a1a1a; background: #fafafa; line-height: 1.6;
  }}
  h1 {{ font-size: 42px; margin: 0 0 8px; letter-spacing: -1px; }}
  h2 {{ font-size: 24px; margin: 48px 0 16px; border-bottom: 2px solid #1a1a1a; padding-bottom: 8px; }}
  h3 {{ font-size: 18px; margin: 24px 0 8px; }}
  .subtitle {{ color: #666; margin-bottom: 32px; }}
  .hero {{ background: #1a1a1a; color: #fff; padding: 32px; border-radius: 12px; margin-bottom: 24px; }}
  .hero .big-stat {{ font-size: 32px; font-weight: 700; margin-bottom: 16px; }}
  .hero ul {{ list-style: none; padding: 0; margin: 0; }}
  .hero li {{ padding: 6px 0; border-bottom: 1px solid #333; }}
  .hero li:last-child {{ border-bottom: none; }}
  .opp {{ background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; padding: 20px; margin-bottom: 16px; }}
  .opp-header {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }}
  .opp-title {{ font-size: 18px; font-weight: 700; margin: 0; }}
  .opp-meta {{ font-size: 13px; color: #666; white-space: nowrap; }}
  .opp-meta .saved {{ color: #0a7b3f; font-weight: 700; }}
  .quick-win {{ background: #fff8e1; border: 2px solid #f59e0b; border-radius: 12px; padding: 24px; margin: 16px 0; }}
  .quick-win pre {{ background: #fff; padding: 16px; border-radius: 6px; overflow-x: auto; font-size: 13px; white-space: pre-wrap; }}
  .score-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin: 16px 0; }}
  .score {{ background: #fff; border: 1px solid #e0e0e0; border-radius: 8px; padding: 16px; text-align: center; }}
  .score .num {{ font-size: 32px; font-weight: 700; }}
  .score .label {{ font-size: 12px; color: #666; text-transform: uppercase; letter-spacing: 0.5px; }}
  .score.overall {{ background: #1a1a1a; color: #fff; }}
  .score.overall .label {{ color: #aaa; }}
  .footer {{ margin-top: 64px; padding-top: 24px; border-top: 1px solid #ccc; color: #999; font-size: 13px; }}
</style>
</head>
<body>

<h1>Your AI Audit</h1>
<p class="subtitle">{date_range} &middot; {hours_tracked} hours tracked</p>

<section class="hero">
  <div class="big-stat">{headline_stat}</div>
  <ul>
    {supporting_stats_html}
  </ul>
</section>

<h2>How you spent your week</h2>
<p>{time_breakdown_commentary}</p>
<p><strong>Top categories:</strong> {top_categories_list}</p>

<h2>Your top 5 AI opportunities</h2>
{opportunities_html}

<h2>Your free quick win</h2>
<div class="quick-win">
  <h3 style="margin-top:0">{quick_win_title}</h3>
  <p>{quick_win_description}</p>
  <pre>{quick_win_content}</pre>
</div>

<h2>Skills to learn</h2>
{skills_html}

<h2>Your AI Readiness Score</h2>
<div class="score-grid">
  <div class="score overall"><div class="num">{score_overall}</div><div class="label">Overall</div></div>
  <div class="score"><div class="num">{score_tool}</div><div class="label">Tool Adoption</div></div>
  <div class="score"><div class="num">{score_workflow}</div><div class="label">Workflow</div></div>
  <div class="score"><div class="num">{score_ai}</div><div class="label">AI-Native</div></div>
  <div class="score"><div class="num">{score_auto}</div><div class="label">Automation</div></div>
</div>
<p><em>{score_commentary}</em></p>

<h2>What's next</h2>
<p>{whats_next}</p>

<div class="footer">
  Generated {generated_at}. All data processed locally from your tracker.db.
  Delete that file any time to erase your history.
</div>

</body>
</html>"""


def render_html(analysis, summary):
    # Hero supporting stats
    supporting_stats_html = "\n".join(
        f"    <li>{s}</li>" for s in analysis["week_in_numbers"]["supporting_stats"]
    )

    # Top categories
    top_cats = summary["top_categories_minutes"][:5]
    top_categories_list = ", ".join(f"{c} ({round(m/60, 1)}h)" for c, m in top_cats)

    # Opportunities
    opps_html_parts = []
    for i, opp in enumerate(analysis["top_opportunities"], 1):
        opps_html_parts.append(f"""
<div class="opp">
  <div class="opp-header">
    <h3 class="opp-title">{i}. {opp['title']}</h3>
    <div class="opp-meta">
      <span class="saved">~{opp['estimated_hours_saved_per_week']}h/wk saved</span>
      &middot; difficulty {opp['difficulty']}/5
    </div>
  </div>
  <p><strong>What we saw:</strong> {opp['pattern_detected']}</p>
  <p><strong>Recommended tool:</strong> {opp['recommended_tool']}</p>
  <p><strong>How to start:</strong> {opp['how_to_start']}</p>
  <p><em>{opp['why_this_matters']}</em></p>
</div>""")
    opportunities_html = "\n".join(opps_html_parts)

    # Skills
    skills_html_parts = []
    for skill in analysis["skills_to_learn"]:
        skills_html_parts.append(f"""
<div class="opp">
  <h3 style="margin-top:0">{skill['skill']}</h3>
  <p>{skill['why_relevant_to_you']}</p>
  <p><strong>Start here:</strong> {skill['resource']}</p>
</div>""")
    skills_html = "\n".join(skills_html_parts)

    # Quick win - escape angle brackets in content
    qw = analysis["free_quick_win"]
    qw_content = qw["deliverable_content"].replace("<", "&lt;").replace(">", "&gt;")

    # Score
    score = analysis["ai_readiness_score"]

    # Date range
    start = datetime.fromisoformat(summary["date_range"]["start"]).strftime("%d %b")
    end = datetime.fromisoformat(summary["date_range"]["end"]).strftime("%d %b %Y")

    return HTML_TEMPLATE.format(
        date_range=f"{start} – {end}",
        hours_tracked=summary["total_hours_tracked"],
        headline_stat=analysis["week_in_numbers"]["headline_stat"],
        supporting_stats_html=supporting_stats_html,
        time_breakdown_commentary=analysis["time_breakdown_commentary"],
        top_categories_list=top_categories_list,
        opportunities_html=opportunities_html,
        quick_win_title=qw["title"],
        quick_win_description=qw["description"],
        quick_win_content=qw_content,
        skills_html=skills_html,
        score_overall=score["overall"],
        score_tool=score["tool_adoption"],
        score_workflow=score["workflow_efficiency"],
        score_ai=score["ai_native_tasks"],
        score_auto=score["automation_potential"],
        score_commentary=score["commentary"],
        whats_next=analysis["whats_next"],
        generated_at=datetime.now().strftime("%d %b %Y %H:%M"),
    )


def main():
    print("Loading tracker data...")
    events = load_events(days=7)
    if not events:
        print("No events found in the last 7 days. Run tracker.py for a while first.")
        sys.exit(1)

    print(f"Loaded {len(events)} samples. Aggregating...")
    summary = aggregate(events)

    if summary["total_hours_tracked"] < 2:
        print(f"Only {summary['total_hours_tracked']}h of data tracked.")
        print("Recommend at least 2-3 days of tracking before generating a report.")
        print("(Continuing anyway for testing purposes.)\n")

    analysis = analyse_with_claude(summary)

    print("Rendering HTML report...")
    html = render_html(analysis, summary)

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"\nReport generated: {REPORT_PATH}")
    print("Open it in your browser to view.")


if __name__ == "__main__":
    main()
