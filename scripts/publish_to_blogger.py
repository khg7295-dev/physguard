"""Auto-publisher for OnePrompt Build (Google Blogger API v3).

Authenticates via OAuth 2.0 Desktop InstalledAppFlow, caches credentials in
.secrets/blogger_token.json, resolves the OnePrompt Build blogId automatically,
and publishes the physguard technical article with embedded 300-DPI figures.

Usage:
    python scripts/publish_to_blogger.py           # Publish live (isDraft=False)
    python scripts/publish_to_blogger.py --draft   # Save as draft (isDraft=True)
"""

from __future__ import annotations

import argparse
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

ROOT = Path(__file__).resolve().parent.parent
CLIENT_SECRET_PATH = ROOT / ".secrets" / "blogger_client_secret.json"
TOKEN_PATH = ROOT / ".secrets" / "blogger_token.json"

SCOPES = ["https://www.googleapis.com/auth/blogger"]
BLOG_URL = "https://onepromptbuild.blogspot.com/"

POST_TITLE = (
    "Beyond Exit Code 0: Eliminating Silent Failures in LLM Engineering Pipelines "
    "with physguard"
)
POST_LABELS = ["AI Engineering", "Python", "Simulation", "Reliability", "Open Source"]

FIG1_URL = "https://raw.githubusercontent.com/khg7295-dev/physguard/main/docs/figures/fig1_detection_by_stage.png"
FIG2_URL = "https://raw.githubusercontent.com/khg7295-dev/physguard/main/docs/figures/fig2_root_of_root_pareto.png"
FIG3_URL = "https://raw.githubusercontent.com/khg7295-dev/physguard/main/docs/figures/fig3_latency_tradeoff.png"

REPO_URL = "https://github.com/khg7295-dev/physguard"
RELEASE_URL = "https://github.com/khg7295-dev/physguard/releases/tag/v0.3.1"
PREPRINT_URL = "https://github.com/khg7295-dev/physguard/blob/main/paper/physguard_preprint.md"
ZENODO_DOI_URL = "https://doi.org/10.5281/zenodo.25079708"


def get_blogger_service():
    """Authenticate via OAuth 2.0 Desktop flow and return Blogger API v3 service."""
    creds: Credentials | None = None
    if TOKEN_PATH.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CLIENT_SECRET_PATH.exists():
                raise FileNotFoundError(
                    f"Missing OAuth client secret: {CLIENT_SECRET_PATH}"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                str(CLIENT_SECRET_PATH), SCOPES
            )
            creds = flow.run_local_server(port=0)
        TOKEN_PATH.parent.mkdir(parents=True, exist_ok=True)
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")

    return build("blogger", "v3", credentials=creds)


def resolve_blog_id(service) -> tuple[str, str]:
    """Resolve OnePrompt Build blogId via getByUrl, falling back to listByUser."""
    try:
        blog = service.blogs().getByUrl(url=BLOG_URL).execute()
        return blog["id"], blog.get("name", "OnePrompt Build")
    except HttpError:
        blogs_resp = service.blogs().listByUser(userId="self").execute()
        items = blogs_resp.get("items", [])
        if not items:
            raise RuntimeError("No Blogger blogs found for the authenticated account.")
        for b in items:
            if "onepromptbuild" in b.get("url", "").lower() or "oneprompt" in b.get("name", "").lower():
                return b["id"], b.get("name", "OnePrompt Build")
        return items[0]["id"], items[0].get("name", items[0]["id"])


def build_post_html() -> str:
    """Build clean, responsive HTML article body with embedded GitHub-hosted figures."""
    img_style = (
        "display:block;max-width:100%;height:auto;margin:20px auto;"
        "border:1px solid #e2e8f0;border-radius:8px;"
    )
    cap_style = "text-align:center;font-size:0.9em;color:#475569;margin-top:-10px;margin-bottom:24px;"
    code_style = (
        "background:#0f172a;color:#f8fafc;padding:14px 16px;border-radius:8px;"
        "overflow-x:auto;font-family:Consolas,Monaco,monospace;font-size:0.9em;line-height:1.5;"
    )
    table_style = "width:100%;border-collapse:collapse;margin:18px 0;font-size:0.93em;"
    th_style = "border-bottom:2px solid #cbd5e1;text-align:left;padding:8px 10px;background:#f8fafc;"
    td_style = "border-bottom:1px solid #e2e8f0;padding:8px 10px;"
    callout_style = (
        "background:#f8fafc;border-left:4px solid #0072B2;padding:12px 16px;"
        "margin:18px 0;border-radius:0 6px 6px 0;"
    )

    return f"""
<p><strong>By Hyeongi Kim</strong> — Department of Mechanical Engineering (Smart Manufacturing Convergence), National Changwon University</p>

<div style="{callout_style}">
  <strong>Exit Code 0 is a Lie.</strong> In LLM-driven scientific, simulation, and backend engineering pipelines, the most dangerous failures rarely crash. They terminate with <code>returncode == 0</code>, valid JSON, and <code>status="OK"</code> while silently violating conservation laws, physical units, or data provenance.
</div>

<p>
  <a href="{REPO_URL}" target="_blank" rel="noopener"><strong>GitHub Repository (physguard v0.3.1)</strong></a> &nbsp;|&nbsp;
  <a href="{RELEASE_URL}" target="_blank" rel="noopener"><strong>Release v0.3.1</strong></a> &nbsp;|&nbsp;
  <a href="{ZENODO_DOI_URL}" target="_blank" rel="noopener"><strong>Zenodo DOI: 10.5281/zenodo.25079708</strong></a> &nbsp;|&nbsp;
  <a href="{PREPRINT_URL}" target="_blank" rel="noopener"><strong>Preprint (Markdown)</strong></a>
</p>

<h2>1. The Problem: Why Smarter LLMs Can Make Silent Failures Worse</h2>
<p>Most AI guardrails (Pydantic schemas, NeMo Guardrails, Guardrails AI, Instructor) check <em>syntax</em>, <em>types</em>, or <em>prompt security</em>. They do not verify physical or domain truth at execution boundaries. Across an empirical forensic study of <strong>2,039 execution cases</strong> (<strong>1,634 silent failures</strong> and 405 benign controls), we observed a counterintuitive phenomenon we call the <strong>LLM Scaling Paradox</strong>:</p>
<ul>
  <li><strong>Syntactic Mastery Masks Semantic Corruption:</strong> Stronger LLMs make fewer loud syntax errors, yet write cleaner defensive boilerplate (<code>except: pass</code>, <code>dict.get(k, 0.0)</code>, <code>.fillna(0)</code>, <code>sys.exit(0)</code>) that actively suppresses failure signals.</li>
  <li><strong>Boundary Metadata Erasure:</strong> Every silent failure strips units, reference datums, domain bounds, and solver diagnostics at <code>Input &rarr; Execution &rarr; Output</code> boundaries, passing naked scalars (<code>float</code>, <code>0.0</code>, <code>returncode=0</code>) downstream as trusted truth.</li>
</ul>

<h2>2. Root-of-Root Structural Diagnosis (R1, R2, R3)</h2>
<p>Rule-based root-cause reduction across all 1,634 silent failure cases reveals three co-occurring structural mechanisms (multi-label; shares sum to 185.3%):</p>
<ul>
  <li><strong>R1 — Semantic-to-Scalar Dimensional Collapse (38.9%, 635/1,634):</strong> Collapses 4D physical/domain quantities <code>(value, unit, datum, domain)</code> into 1D raw <code>float</code> (e.g., <code>kW + W</code>, <code>degC**4</code>).</li>
  <li><strong>R2 — Decoupled Objective &amp; Epistemic Blindness (61.3%, 1,002/1,634):</strong> Optimizes syntactic completion and <code>Exit Code 0</code> independently of physical truth.</li>
  <li><strong>R3 — Stateless Boundary Transition &amp; Implicit Trust (85.1%, 1,390/1,634):</strong> Acts as the pipeline amplifier, promoting unverified upstream scalars to trusted downstream inputs.</li>
</ul>

<img src="{FIG2_URL}" alt="Root-of-Root Structural Defect Distribution (N = 1,634)" style="{img_style}" />
<p style="{cap_style}"><strong>Figure 1.</strong> Root-of-Root structural defect prevalence across 1,634 silent failures (multi-label attribution; 97.9% synthetic holdout perturbations, 2.1% real/literature incidents).</p>

<h2>3. Proof-Tag Enforcement: <code>physguard v0.3.1</code> &amp; <code>v0.4.0</code> Structural Kernel PoC</h2>
<p>Rather than adding slow, stochastic LLM-as-a-Judge calls (500–2,000 ms), <strong>physguard</strong> enforces a single deterministic Fail-Closed axiom at every execution boundary: an output <code>y</code> is accepted if and only if all four proof tags hold—<strong>Unit (U)</strong>, <strong>Domain (&Phi;)</strong>, <strong>Provenance (P)</strong>, and <strong>DiagnosticClean (D)</strong>.</p>

<table style="{table_style}">
  <thead>
    <tr>
      <th style="{th_style}">Benchmark Suite</th>
      <th style="{th_style}">Engine</th>
      <th style="{th_style}">Recall (Blocked)</th>
      <th style="{th_style}">Observed FPR</th>
      <th style="{th_style}">Mean Latency</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td style="{td_style}">Real &amp; Literature 39-Case (<code>FA</code>, <code>A0~D3</code>, <code>LIT-01~16</code>)</td>
      <td style="{td_style}"><code>v0.3.1</code></td>
      <td style="{td_style}"><strong>100.00%</strong> (34/34)</td>
      <td style="{td_style}">0.00% (0/5)</td>
      <td style="{td_style}">&lt; 0.20 ms</td>
    </tr>
    <tr>
      <td style="{td_style}">Unseen Holdout <code>seed=9999</code> (1,000 cases)</td>
      <td style="{td_style}"><strong><code>v0.3.0</code></strong></td>
      <td style="{td_style}"><strong>95.50%</strong> (764/800)</td>
      <td style="{td_style}">0.00% (0/200)</td>
      <td style="{td_style}">0.1961 ms</td>
    </tr>
    <tr>
      <td style="{td_style}">Unseen Holdout <code>seed=7777</code> (1,000 cases)</td>
      <td style="{td_style}"><strong><code>v0.3.1</code></strong></td>
      <td style="{td_style}"><strong>94.25%</strong> (754/800; <strong>STAGE_2 100.0%</strong>)</td>
      <td style="{td_style}">0.00% (0/200)</td>
      <td style="{td_style}">0.2392 ms</td>
    </tr>
    <tr>
      <td style="{td_style}"><code>v0.4.0</code> Structural Kernel PoC (4 domains, 2,000 runs)</td>
      <td style="{td_style}"><code>v0.4.0-poc</code></td>
      <td style="{td_style}"><strong>100.00%</strong> (1,000/1,000)</td>
      <td style="{td_style}">0.00% (0/1,000)</td>
      <td style="{td_style}"><strong>0.04~0.05 ms</strong></td>
    </tr>
  </tbody>
</table>

<img src="{FIG1_URL}" alt="Silent Failure Recall and Observed FPR by Execution Stage" style="{img_style}" />
<p style="{cap_style}"><strong>Figure 2.</strong> Overall and stage-wise recall on unseen holdout suites (<code>v0.3.0 @ seed=9999</code> and <code>v0.3.1 @ seed=7777</code>). Observed FPR is 0/200 (95% Rule-of-Three upper bound &approx; 1.5%).</p>

<p>To go beyond external AST inspection and eliminate R1–R3 <em>by construction</em>, we prototyped the zero-dependency <strong><code>v0.4.0</code> Structural Kernel PoC</strong> (<code>experiments/v04_kernel_poc.py</code>) built on three pure-Python primitives: <code>ProofEnvelope[T]</code> (seals value, unit, datum, and HMAC), <code>ContractCoupledExecutor</code> (mints HMAC-SHA256 <code>ProofToken</code> only after pre/diagnostic/post contracts pass), and <code>StatefulProvenanceLedger</code> (<code>contextvars</code> taint propagation). Across CAE thermal/solver, Finance FX, Data Engineering ETL, and Multi-Agent timeout scenarios (2,000 runs), it blocks 100% of traps with 0.00% FPR in <strong>0.04~0.05 ms</strong>.</p>

<img src="{FIG3_URL}" alt="Verification Recall vs Runtime Latency Trade-Off (Log Scale)" style="{img_style}" />
<p style="{cap_style}"><strong>Figure 3.</strong> Verification recall vs. mean runtime latency (log scale), comparing <code>v0.4.0</code> PoC (0.04~0.05 ms), <code>physguard v0.3.0/v0.3.1</code> (~0.20–0.24 ms), AST-only filtering, and typical LLM-as-a-Judge loops (500–2,000 ms).</p>

<h2>4. 5-Line Quickstart (<code>@physics_guard</code>)</h2>
<pre style="{code_style}"><code>from physguard import BoundRule, carnot_cop_limit, physics_guard

@physics_guard(bounds=[BoundRule.absolute_temperature("T_cold_K")], invariants=[carnot_cop_limit("cop", "T_cold_K", "T_hot_K")])
def propose_cooling(T_cold_K: float, T_hot_K: float, cop: float, physics_feedback: str | None = None) -&gt; dict:
    return {{"T_cold_K": T_cold_K, "T_hot_K": T_hot_K, "cop": cop}}  # Fail-closed on T&lt;=0 K or Carnot violation</code></pre>
<p>Install locally and verify all <strong>55 unit and literature tests</strong> in under two seconds:</p>
<pre style="{code_style}"><code>git clone {REPO_URL}.git
cd physguard
pip install -e ".[dev]"
pytest -v
python experiments/v04_kernel_poc.py</code></pre>

<h2>5. Threats to Validity &amp; Honest Limitations</h2>
<p>Good engineering reports its boundaries as clearly as its wins. Key methodological caveats documented in our audit and preprint include:</p>
<ul>
  <li><strong>Synthetic Holdout Share (97.9%):</strong> 1,600 of the 1,634 silent failures come from perturbation suites, while 34 are real-world/literature incidents (where R1=55.9%, R2=52.9%, R3=64.7%). Root attribution is rule-based without multi-rater &kappa;.</li>
  <li><strong>Cross-Model Session Contamination &amp; Asymmetric Audit (<code>n=6</code>):</strong> While deterministic gate verification (<code>Cond 2</code>: 300/300 blocked) is identical across models by construction, our small-sample (<code>n=6</code>) self-generated pipeline audit ran models sequentially in a shared session and tested trap inputs only on Claude. No cross-model ranking is claimed.</li>
  <li><strong>Version–Seed Coupling &amp; FPR Upper Bound:</strong> <code>seed=9999</code> was measured with <code>v0.3.0</code> and <code>seed=7777</code> with <code>v0.3.1</code>; observing <code>0/200</code> false positives corresponds to a 95% Rule-of-Three upper bound of &approx;1.5%.</li>
  <li><strong>PoC Scope:</strong> <code>v0.4.0</code> is currently a standalone prototype in <code>experiments/</code> and is not yet packaged inside <code>src/physguard/</code>.</li>
</ul>

<hr />
<p><strong>Explore the code, Zenodo archive, and full preprint:</strong> <a href="{REPO_URL}" target="_blank" rel="noopener">{REPO_URL}</a> &nbsp;|&nbsp; <a href="{ZENODO_DOI_URL}" target="_blank" rel="noopener">{ZENODO_DOI_URL}</a> (MIT License, Copyright &copy; 2026 Hyeongi Kim).</p>
""".strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish or update physguard post on OnePrompt Build via Blogger API v3.")
    parser.add_argument("--draft", action="store_true", help="Save as draft instead of publishing live.")
    parser.add_argument("--update-post-id", default="", help="Patch an existing Blogger postId in place.")
    args = parser.parse_args()

    service = get_blogger_service()
    blog_id, blog_name = resolve_blog_id(service)

    body = {
        "kind": "blogger#post",
        "title": POST_TITLE,
        "labels": POST_LABELS,
        "content": build_post_html(),
    }
    if args.update_post_id:
        post = service.posts().patch(blogId=blog_id, postId=args.update_post_id, body=body).execute()
    else:
        post = service.posts().insert(blogId=blog_id, body=body, isDraft=args.draft).execute()
    print(f"BLOG_NAME={blog_name}")
    print(f"BLOG_ID={blog_id}")
    print(f"POST_ID={post.get('id')}")
    print(f"POST_STATUS={post.get('status')}")
    print(f"POST_URL={post.get('url')}")
    print(f"POST_LABELS={post.get('labels')}")


if __name__ == "__main__":
    main()
