"""Inline SVG/HTML visual diagrams for the AgentFlow public website."""

from __future__ import annotations

import base64
import math

import streamlit as st


def build_orchestration_svg() -> str:
    """Build an original SVG showing the Central Assistant connected to 7 specialized agents."""
    width = 920
    height = 480
    cx = 460
    cy = 240
    rx = 315
    ry = 165

    agents: list[tuple[str, str, float, str]] = [
        ("Support Triage", "Routing &amp; SLAs", -90, "#24E6D0"),
        ("Knowledge Agent", "Docs &amp; Citations", -38.5, "#3CD8DA"),
        ("Workflow Engine", "Step Automation", 12.8, "#58C2E6"),
        ("Sentiment Guard", "Tone &amp; Escalation", 64.2, "#75A7F2"),
        ("Customer Context", "Profile &amp; History", 115.7, "#8B84FA"),
        ("Sales Qualifier", "Lead Scoring", 167.1, "#9B5CFF"),
        ("Analytics &amp; QA", "Telemetry &amp; Audit", 218.5, "#5AE0DE"),
    ]

    paths_svg: list[str] = []
    nodes_svg: list[str] = []

    for idx, (title, subtitle, angle_deg, accent) in enumerate(agents, start=1):
        rad = math.radians(angle_deg)
        nx = cx + rx * math.cos(rad)
        ny = cy + ry * math.sin(rad)

        # Control point curves gently toward/around hub
        mid_x = (cx + nx) / 2
        mid_y = (cy + ny) / 2
        perp_x = -(ny - cy) * 0.12
        perp_y = (nx - cx) * 0.12
        cpx = mid_x + perp_x
        cpy = mid_y + perp_y

        paths_svg.append(
            f'<path d="M {cx:.1f} {cy:.1f} Q {cpx:.1f} {cpy:.1f} {nx:.1f} {ny:.1f}" '
            f'fill="none" stroke="url(#afOrbGrad)" stroke-width="2.2" stroke-opacity="0.72" />'
        )
        # Pulse dot along link midpoint
        dot_x = 0.25 * cx + 0.5 * cpx + 0.25 * nx
        dot_y = 0.25 * cy + 0.5 * cpy + 0.25 * ny
        paths_svg.append(
            f'<circle cx="{dot_x:.1f}" cy="{dot_y:.1f}" r="3.4" fill="{accent}" />'
        )

        card_w = 168
        card_h = 56
        box_x = nx - card_w / 2
        box_y = ny - card_h / 2
        nodes_svg.append(
            f"""
            <g>
              <rect x="{box_x:.1f}" y="{box_y:.1f}" width="{card_w}" height="{card_h}" rx="12"
                    fill="#111827" stroke="{accent}" stroke-opacity="0.65" stroke-width="1.4" />
              <circle cx="{box_x + 18:.1f}" cy="{ny - 7:.1f}" r="4.5" fill="{accent}" />
              <text x="{box_x + 30:.1f}" y="{ny - 3:.1f}" fill="#F8FAFC"
                    font-family="Inter, Segoe UI, sans-serif" font-size="13" font-weight="700">{title}</text>
              <text x="{box_x + 16:.1f}" y="{ny + 16:.1f}" fill="#A5AFC0"
                    font-family="Inter, Segoe UI, sans-serif" font-size="11">{idx}. {subtitle}</text>
            </g>
            """
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Central AI Assistant connected to seven specialized agents">
  <defs>
    <linearGradient id="afOrbGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#24E6D0"/>
      <stop offset="100%" stop-color="#9B5CFF"/>
    </linearGradient>
    <radialGradient id="afCenterGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#24E6D0" stop-opacity="0.22"/>
      <stop offset="65%" stop-color="#9B5CFF" stop-opacity="0.08"/>
      <stop offset="100%" stop-color="#080B13" stop-opacity="0"/>
    </radialGradient>
    <pattern id="afGrid" width="28" height="28" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="#263247" fill-opacity="0.55"/>
    </pattern>
  </defs>

  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="16" fill="#080B13" stroke="#263247" stroke-width="1.5"/>
  <rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="16" fill="url(#afGrid)"/>

  <!-- Subtle outer orbit ring -->
  <ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="#263247" stroke-dasharray="4 6" stroke-width="1.2"/>
  <circle cx="{cx}" cy="{cy}" r="145" fill="url(#afCenterGlow)"/>

  <!-- Flow connectors -->
  {''.join(paths_svg)}

  <!-- Central Assistant Hub -->
  <g>
    <circle cx="{cx}" cy="{cy}" r="74" fill="#111827" stroke="url(#afOrbGrad)" stroke-width="2.6"/>
    <circle cx="{cx}" cy="{cy}" r="63" fill="none" stroke="#263247" stroke-width="1"/>
    <text x="{cx}" y="{cy - 14}" text-anchor="middle" fill="#24E6D0"
          font-family="Inter, Segoe UI, sans-serif" font-size="11" font-weight="700" letter-spacing="1.2">ORCHESTRATOR</text>
    <text x="{cx}" y="{cy + 7}" text-anchor="middle" fill="#F8FAFC"
          font-family="Inter, Segoe UI, sans-serif" font-size="16" font-weight="700">Central AI</text>
    <text x="{cx}" y="{cy + 27}" text-anchor="middle" fill="#F8FAFC"
          font-family="Inter, Segoe UI, sans-serif" font-size="16" font-weight="700">Assistant</text>
  </g>

  <!-- 7 Specialized Agent Nodes -->
  {''.join(nodes_svg)}
</svg>"""


def render_orchestration_diagram(render: bool = True) -> str:
    """Render the 7-agent orchestration diagram inside a themed frame."""
    svg = build_orchestration_svg()
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    markup = (
        '<div class="af-diagram-wrap">'
        f'<img src="data:image/svg+xml;base64,{b64}" '
        'alt="Central AI Assistant connected to seven specialized agents" '
        'style="width:100%;max-width:920px;height:auto;display:block;margin:0 auto;" />'
        '<div class="af-diagram-caption">'
        "Architecture Illustration &mdash; Central Assistant coordinating 7 specialized agents with tenant-isolated context."
        "</div>"
        "</div>"
    )
    if render:
        st.markdown(markup, unsafe_allow_html=True)
    return markup
