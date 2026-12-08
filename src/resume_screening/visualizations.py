"""Reusable local visualization helpers for dashboard and evaluation output."""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


def score_distribution(results: list[dict]):
    frame = pd.DataFrame(results)
    figure, axis = plt.subplots(figsize=(8, 3.8))
    if not frame.empty:
        sns.histplot(
            data=frame,
            x="overall_score",
            bins=10,
            ax=axis,
            color="#7041C6",
            edgecolor="#FFFFFF",
            linewidth=1,
        )
    axis.set(
        title="Candidate match score distribution",
        xlabel="Match score (0-100)",
        ylabel="Candidates",
    )
    axis.set_facecolor("#FFFFFF")
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color("#EAE5F2")
    axis.tick_params(colors="#6B6480")
    axis.title.set_color("#30204F")
    figure.tight_layout()
    return figure


def skill_gap_chart(results: list[dict], limit: int = 10):
    gaps = [
        skill
        for result in results
        for skill in result["missing_required_skills"]
    ]
    counts = pd.Series(gaps).value_counts().head(limit)
    figure, axis = plt.subplots(figsize=(8, 3.8))
    if not counts.empty:
        sns.barplot(
            x=counts.values,
            y=counts.index,
            ax=axis,
            color="#E879B9",
            edgecolor="#FFFFFF",
            linewidth=1,
        )
    axis.set(
        title="Most common missing required skills",
        xlabel="Candidates missing skill",
        ylabel="Skill",
    )
    axis.set_facecolor("#FFFFFF")
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color("#EAE5F2")
    axis.tick_params(colors="#6B6480")
    axis.title.set_color("#30204F")
    figure.tight_layout()
    return figure


def applications_by_job_chart(applications: list[dict]):
    frame = pd.DataFrame(applications)
    figure, axis = plt.subplots(figsize=(8, 3.4))
    if not frame.empty and "job_title" in frame:
        counts = frame["job_title"].value_counts()
        sns.barplot(x=counts.values, y=counts.index, ax=axis, color="#8B5CF6")
    axis.set(title="Applications by job", xlabel="Applications", ylabel="")
    _style_axis(axis)
    figure.tight_layout()
    return figure


def job_status_chart(jobs: list[dict]):
    counts = pd.Series(
        [job["status"] for job in jobs], dtype="object"
    ).value_counts().reindex(["Open", "Closed"], fill_value=0)
    figure, axis = plt.subplots(figsize=(5, 3.4))
    colors = ["#8B5CF6", "#C9BED8"]
    axis.bar(counts.index, counts.values, color=colors[: len(counts)], width=0.58)
    axis.set(title="Open vs closed jobs", ylabel="Job postings")
    _style_axis(axis)
    figure.tight_layout()
    return figure


def application_status_chart(applications: list[dict]):
    frame = pd.DataFrame(applications)
    figure, axis = plt.subplots(figsize=(6, 3.4))
    if not frame.empty and "status" in frame:
        counts = frame["status"].value_counts()
        palette = {
            "Received": "#A78BFA",
            "Under Review": "#8B5CF6",
            "Shortlisted": "#16A34A",
            "Rejected": "#DC6B80",
            "Selected": "#2F855A",
        }
        colors = [palette.get(status, "#C9BED8") for status in counts.index]
        axis.pie(
            counts.values,
            labels=counts.index,
            colors=colors,
            startangle=90,
            counterclock=False,
            wedgeprops={"width": 0.38, "edgecolor": "white"},
            textprops={"color": "#51446B", "fontsize": 8},
        )
    else:
        axis.text(0.5, 0.5, "No applications yet", ha="center", va="center")
    axis.set_title("Candidate screening status", color="#30204F")
    figure.tight_layout()
    return figure


def applications_timeline_chart(applications: list[dict]):
    frame = pd.DataFrame(applications)
    figure, axis = plt.subplots(figsize=(8, 3.4))
    if not frame.empty and "applied_at" in frame:
        dates = pd.to_datetime(frame["applied_at"], errors="coerce", utc=True).dt.date
        counts = dates.value_counts().sort_index()
        axis.plot(
            [str(value) for value in counts.index],
            counts.values,
            color="#8B5CF6",
            marker="o",
            linewidth=2,
            markersize=4,
        )
        axis.tick_params(axis="x", labelrotation=35)
    else:
        axis.text(0.5, 0.5, "No applications yet", ha="center", va="center")
    axis.set(title="Applications received over time", xlabel="", ylabel="Applications")
    _style_axis(axis)
    figure.tight_layout()
    return figure


def _style_axis(axis) -> None:
    axis.set_facecolor("#FFFFFF")
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color("#EAE5F2")
    axis.tick_params(colors="#6B6480")
    axis.title.set_color("#30204F")
