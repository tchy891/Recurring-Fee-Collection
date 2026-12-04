"""Shared look and feel, matched to the RFC flow diagrams."""

ACCENT = "#5b3f94"
ACCENT_SOFT = "#e4daf5"
TRACE = "#047857"
CHIP = "#b45309"

CSS = """
<style>
  :root {
    --rfc-accent: #5b3f94;
    --rfc-accent-soft: #e4daf5;
    --rfc-trace: #047857;
    --rfc-chip: #b45309;
  }
  .block-container { padding-top: 2.2rem; max-width: 1500px; }

  /* line-height and padding keep descenders (g, y) from being clipped */
  .rfc-title {
    font-size: 1.9rem; font-weight: 700; letter-spacing: -0.02em;
    margin: 0; line-height: 1.3; padding-bottom: 0.12em;
    overflow: visible; white-space: normal; overflow-wrap: break-word;
  }
  .rfc-sub {
    color: #6b7280; margin: 0.25rem 0 1.2rem; font-size: 0.95rem;
    line-height: 1.5; overflow-wrap: break-word;
  }
  .rfc-login-head .rfc-title { font-size: 1.65rem; }

  .rfc-eyebrow {
    font-size: 0.72rem; letter-spacing: 0.14em; text-transform: uppercase;
    color: var(--rfc-accent); font-weight: 600; margin-bottom: 0.2rem;
  }

  .rfc-card {
    border: 1px solid rgba(91,63,148,0.22); border-radius: 12px;
    padding: 1rem 1.15rem; background: rgba(91,63,148,0.045); margin-bottom: 0.8rem;
  }
  .rfc-card h4 { margin: 0 0 0.35rem; font-size: 1rem; }
  .rfc-card p { margin: 0; color: #4b5563; font-size: 0.88rem; line-height: 1.5; }

  .rfc-step {
    border-left: 3px solid var(--rfc-trace); padding: 0.45rem 0 0.45rem 0.8rem;
    margin-bottom: 0.35rem; background: rgba(4,120,87,0.05); border-radius: 0 6px 6px 0;
  }
  .rfc-step b { font-size: 0.88rem; }
  .rfc-step span { display: block; color: #4b5563; font-size: 0.83rem; }

  .rfc-step-skip { border-left-color: #9ca3af; background: rgba(156,163,175,0.1); }

  .rfc-pill {
    display: inline-block; padding: 3px 11px; border-radius: 999px;
    font-size: 0.74rem; font-weight: 600; letter-spacing: 0.03em;
  }
  .pill-ok   { background: #d1fae5; color: #065f46; }
  .pill-skip { background: #e5e7eb; color: #374151; }
  .pill-fail { background: #fee2e2; color: #991b1b; }
  .pill-note { background: var(--rfc-accent-soft); color: var(--rfc-accent); }

  .rfc-note {
    border-left: 3px solid var(--rfc-chip); background: rgba(180,83,9,0.07);
    padding: 0.7rem 0.9rem; border-radius: 0 8px 8px 0; margin-bottom: 0.6rem;
    font-size: 0.85rem; line-height: 1.55; color: #374151;
  }

  div[data-testid="stMetricValue"] { font-size: 1.5rem; }
  section[data-testid="stSidebar"] { background: #faf8fd; }
</style>
"""


def pill(text: str, kind: str = "note") -> str:
    return f'<span class="rfc-pill pill-{kind}">{text}</span>'


def header(title: str, subtitle: str = "", eyebrow: str = "") -> str:
    out = ""
    if eyebrow:
        out += f'<div class="rfc-eyebrow">{eyebrow}</div>'
    out += f'<p class="rfc-title">{title}</p>'
    if subtitle:
        out += f'<p class="rfc-sub">{subtitle}</p>'
    return out
