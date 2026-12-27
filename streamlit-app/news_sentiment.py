"""
News & Social Sentiment — Nandamuri Alpha Terminal
==================================================

Dependency-free financial sentiment analyzer. Scores headlines/summaries on a
-1 (bearish) to +1 (bullish) polarity scale using a built-in lexicon of
earnings/M&A/guidance/legal/regulatory keywords. No external API keys or
pip packages required.

Wire into the dashboard by calling render_news_sentiment(df_news) inside the
"📰 News" tab.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Tuple

import pandas as pd


# ---------------------------------------------------------------------------
# Financial sentiment lexicon (weighted polarity: -1 bearish .. +1 bullish)
# ---------------------------------------------------------------------------
_POSITIVE = {
    # earnings / financials
    "beat": 0.35, "beats": 0.35, "outperform": 0.35, "outperformed": 0.35,
    "surge": 0.30, "surged": 0.30, "rally": 0.30, "rallied": 0.30,
    "gain": 0.25, "gained": 0.25, "gains": 0.25, "jump": 0.25, "jumped": 0.25,
    "soar": 0.30, "soared": 0.30, "rocket": 0.30, "rocketed": 0.30,
    "record": 0.30, "profit": 0.25, "profitable": 0.25, "profits": 0.25,
    "revenue beat": 0.40, "eps beat": 0.40, "earnings beat": 0.40,
    "upgrade": 0.30, "upgraded": 0.30, "bullish": 0.35, "buy": 0.20,
    "strong buy": 0.40, "outlook raised": 0.35, "raised guidance": 0.35,
    "guidance raised": 0.35, "beat estimates": 0.40, "beat expectations": 0.40,
    "acquisition": 0.25, "acquire": 0.25, "acquires": 0.25, "merger": 0.25,
    "mergers": 0.25, "buyout": 0.30, "takeover": 0.30, "partnership": 0.20,
    "deal": 0.15, "breakthrough": 0.30, "milestone": 0.20, "fda approved": 0.40,
    "approved": 0.25, "expansion": 0.20, "expands": 0.20, "growth": 0.20,
    "growing": 0.20, "record high": 0.35, "all-time high": 0.35,
    "upside": 0.25, "momentum": 0.20, "demand": 0.15, "strong demand": 0.30,
}

_NEGATIVE = {
    # earnings / financials
    "miss": -0.35, "misses": -0.35, "missed": -0.35, "underperform": -0.35,
    "plunge": -0.35, "plunged": -0.35, "slump": -0.30, "slumped": -0.30,
    "tumble": -0.30, "tumbled": -0.30, "crash": -0.40, "crashed": -0.40,
    "slide": -0.20, "slid": -0.20, "decline": -0.25, "declined": -0.25,
    "fall": -0.20, "fell": -0.20, "falls": -0.20, "drop": -0.25, "dropped": -0.25,
    "sink": -0.25, "sank": -0.25, "sunk": -0.25, "loss": -0.30, "losses": -0.30,
    "losing": -0.25, "unprofitable": -0.30, "downgrade": -0.30, "downgraded": -0.30,
    "bearish": -0.35, "sell": -0.20, "strong sell": -0.40, "cut guidance": -0.35,
    "guidance cut": -0.35, "lowered guidance": -0.35, "miss estimates": -0.40,
    "miss expectations": -0.40, "disappointing": -0.30, "disappointed": -0.30,
    "bankruptcy": -0.50, "bankrupt": -0.50, "chapter 11": -0.50, "default": -0.40,
    "defaults": -0.40, "lawsuit": -0.25, "lawsuits": -0.25, "sued": -0.25,
    "investigation": -0.30, "investigated": -0.30, "probe": -0.25, "fraud": -0.45,
    "scandal": -0.40, "recall": -0.25, "recalls": -0.25, "layoff": -0.25,
    "layoffs": -0.25, "job cuts": -0.25, "restructuring": -0.20, "cut jobs": -0.25,
    "fda rejected": -0.40, "rejected": -0.30, "delay": -0.20, "delayed": -0.20,
    "shortage": -0.20, "shortages": -0.20, "downside": -0.25, "risk": -0.15,
    "risks": -0.15, "concern": -0.20, "concerns": -0.20, "warning": -0.25,
    "warns": -0.25, "warned": -0.25,
}

# Multi-word phrases checked first (longer match wins)
_PHRASES = {
    "earnings beat": 0.40, "revenue beat": 0.40, "eps beat": 0.40,
    "beat estimates": 0.40, "beat expectations": 0.40, "raised guidance": 0.35,
    "guidance raised": 0.35, "outlook raised": 0.35, "strong buy": 0.40,
    "buyout": 0.30, "takeover": 0.30, "fda approved": 0.40, "record high": 0.35,
    "all-time high": 0.35, "strong demand": 0.30, "record low": -0.35,
    "miss estimates": -0.40, "miss expectations": -0.40, "cut guidance": -0.35,
    "guidance cut": -0.35, "lowered guidance": -0.35, "strong sell": -0.40,
    "bankruptcy": -0.50, "chapter 11": -0.50, "fda rejected": -0.40,
    "job cuts": -0.25, "layoffs": -0.25, "short squeeze": 0.30,
}


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-zA-Z0-9][a-zA-Z0-9 .&+-]{0,40}", text.lower())


def score_sentiment(text: str) -> float:
    """Return a polarity score in [-1, 1] for a headline/summary string."""
    if not text:
        return 0.0
    text_l = text.lower()
    score = 0.0
    matched = 0

    # Multi-word phrases first
    for phrase, weight in _PHRASES.items():
        if phrase in text_l:
            score += weight
            matched += 1
            # blank out matched phrase so single words don't double count
            text_l = text_l.replace(phrase, " ")

    # Single-word tokens
    for tok in _tokenize(text_l):
        w = _POSITIVE.get(tok) or _NEGATIVE.get(tok)
        if w is not None:
            score += w
            matched += 1

    if matched == 0:
        return 0.0
    # Clamp to [-1, 1]
    avg = score / matched
    return max(-1.0, min(1.0, avg))


def label_sentiment(score: float, threshold: float = 0.10) -> str:
    """Map polarity to Bullish / Bearish / Neutral."""
    if score >= threshold:
        return "Bullish"
    if score <= -threshold:
        return "Bearish"
    return "Neutral"


@dataclass
class SentimentResult:
    ticker: str
    title: str
    publisher: str
    link: str
    published: pd.Timestamp
    score: float
    label: str


def analyze_news_df(news_df: pd.DataFrame) -> pd.DataFrame:
    """Add `score` and `label` columns to a news DataFrame with title/summary."""
    df = news_df.copy()
    scores, labels = [], []
    for _, row in df.iterrows():
        text = " ".join(
            str(row.get("title", "") or ""),
            str(row.get("summary", "") or ""),
        )
        s = score_sentiment(text)
        scores.append(s)
        labels.append(label_sentiment(s))
    df["score"] = scores
    df["label"] = labels
    return df


def render_sentiment_chart(news_df: pd.DataFrame) -> None:
    """Bar chart of average sentiment by ticker."""
    import plotly.graph_objects as go

    if news_df.empty or "score" not in news_df.columns:
        return
    agg = (
        news_df.groupby("ticker")["score"]
        .mean()
        .sort_values(ascending=True)
        .tail(20)
    )
    if agg.empty:
        return
    colors = [
        "#3fb950" if v >= 0.1 else ("#f85149" if v <= -0.1 else "#8b949e")
        for v in agg.values
    ]
    fig = go.Figure(
        go.Bar(
            x=agg.values,
            y=agg.index,
            orientation="h",
            marker_color=colors,
            hovertemplate="%{y}: %{x:.2f}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Average Headline Sentiment by Ticker",
        xaxis_title="Sentiment (−1 bearish … +1 bullish)",
        yaxis_title="Ticker",
        height=420,
        margin=dict(l=80, r=20, t=40, b=40),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(size=11, color="#adbac7"),
        xaxis=dict(range=[-1, 1], gridcolor="#30363d"),
        yaxis=dict(autorange="reversed"),
    )
    st.plotly_chart(fig, use_container_width=True, key="news_sentiment_chart")


def render_news_sentiment(news_df: pd.DataFrame) -> None:
    """Full News & Sentiment render block. Call from the '📰 News' tab."""
    import streamlit as st

    if news_df.empty:
        st.info("No news available for selected tickers/timeframe.")
        return

    # Score if not already present
    if "score" not in news_df.columns:
        news_df = analyze_news_df(news_df)

    # Summary metrics
    c1, c2, c3, c4 = st.columns(4)
    bullish = (news_df["label"] == "Bullish").sum()
    bearish = (news_df["label"] == "Bearish").sum()
    neutral = (news_df["label"] == "Neutral").sum()
    avg_score = news_df["score"].mean()
    with c1:
        st.metric("Bullish headlines", int(bullish))
    with c2:
        st.metric("Bearish headlines", int(bearish))
    with c3:
        st.metric("Neutral headlines", int(neutral))
    with c4:
        st.metric("Avg sentiment", f"{avg_score:+.2f}")

    st.divider()

    # Sentiment distribution chart
    render_sentiment_chart(news_df)

    st.divider()

    # Headline list with sentiment tags
    label_color = {
        "Bullish": "#3fb950",
        "Bearish": "#f85149",
        "Neutral": "#8b949e",
    }
    for _, row in news_df.head(60).iterrows():
        lab = row.get("label", "Neutral")
        col = label_color.get(lab, "#8b949e")
        pub = row.get("publisher", "") or ""
        link = row.get("link", "") or "#"
        published = row.get("published")
        pub_str = (
            published.strftime("%Y-%m-%d %H:%M")
            if pd.notna(published)
            else ""
        )
        st.markdown(
            f"""
            <div style="background:var(--t-card);border:1px solid var(--t-border);
                border-left:3px solid {col};padding:10px;margin-bottom:8px;border-radius:4px;">
                <div style="display:flex;justify-content:space-between;align-items:center;">
                    <span style="font-weight:700;color:var(--t-bright);">{row['ticker']}</span>
                    <span style="font-size:0.6rem;color:{col};font-weight:700;">{lab}</span>
                    <span style="font-size:0.6rem;color:var(--t-text);">{pub_str}</span>
                </div>
                <div style="font-weight:600;margin-top:4px;color:var(--t-bright);">{row['title']}</div>
                <div style="font-size:0.7rem;color:var(--t-text);opacity:0.8;margin-top:2px;">
                    {row.get('summary','')[:200]}
                </div>
                <div style="font-size:0.6rem;color:var(--t-text);margin-top:4px;">
                    {pub} | <a href="{link}" target="_blank" style="color:var(--t-blue);">Read more</a>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
