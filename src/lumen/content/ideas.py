"""Trends and video ideas from Claude, through the Claude Code CLI in headless mode (ADR 0009).

Two calls: the first searches the web for this week's short-video trends in beauty; the second crosses those
trends with the studio's brief and writes the video ideas. Both answers are validated against a JSON Schema
by the CLI itself. The brief carries aggregates only: no client keys, no money (see ``brief.py``).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from typing import Any

# (prompt, json schema, allowed tools) -> the structured answer.
Runner = Callable[[str, dict[str, Any], tuple[str, ...]], dict[str, Any]]

IDEAS_PER_WEEK = 5
TIMEOUT_SECONDS = 900

TRENDS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "trends": {
            "type": "array",
            "minItems": 3,
            "maxItems": 8,
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "format": {"type": "string"},
                    "why_now": {"type": "string"},
                    "example_hook": {"type": "string"},
                    "audio_hint": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                },
                "required": ["name", "format", "why_now", "example_hook", "audio_hint", "sources"],
            },
        }
    },
    "required": ["trends"],
}

IDEAS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "ideas": {
            "type": "array",
            "minItems": IDEAS_PER_WEEK,
            "maxItems": IDEAS_PER_WEEK,
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "trend": {"type": "string"},
                    "format": {"type": "string"},
                    "hook": {"type": "string"},
                    "scenes": {
                        "type": "array",
                        "minItems": 2,
                        "items": {
                            "type": "object",
                            "properties": {
                                "shot": {"type": "string"},
                                "on_screen_text": {"type": "string"},
                                "voiceover": {"type": "string"},
                            },
                            "required": ["shot", "on_screen_text", "voiceover"],
                        },
                    },
                    "audio": {"type": "string"},
                    "cta": {"type": "string"},
                    "service": {"type": "string"},
                    "audience": {"type": "string"},
                    "publish_day": {"type": "string"},
                    "why": {"type": "string"},
                },
                "required": [
                    "title",
                    "trend",
                    "format",
                    "hook",
                    "scenes",
                    "audio",
                    "cta",
                    "service",
                    "audience",
                    "publish_day",
                    "why",
                ],
            },
        }
    },
    "required": ["ideas"],
}


class ClaudeError(RuntimeError):
    """The Claude CLI is missing, failed, or did not return the expected structure."""


def claude_cli_runner(model: str) -> Runner:
    """A runner that calls ``claude -p`` (the user's Claude subscription; no API key in Lumen)."""
    executable = shutil.which("claude")
    if executable is None:
        raise ClaudeError("The `claude` CLI is not on PATH. Install Claude Code and log in first.")

    def run(prompt: str, schema: dict[str, Any], tools: tuple[str, ...]) -> dict[str, Any]:
        args = [
            executable,
            "-p",
            prompt,
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema),
            "--model",
            model,
            "--permission-mode",
            "dontAsk",
            "--no-session-persistence",
            "--strict-mcp-config",
            # Only the listed tools are available; with none, Claude answers from the prompt alone.
            "--tools",
            ",".join(tools) if tools else "",
        ]
        if tools:
            # dontAsk denies every tool that is not pre-approved, so the listed ones are approved here.
            args += ["--allowed-tools", ",".join(tools)]
        # An empty working dir: no project instructions or files are loaded into the session.
        with tempfile.TemporaryDirectory(prefix="lumen-content-") as cwd:
            try:
                done = subprocess.run(  # noqa: S603 - fixed executable, arguments built here
                    args, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False
                )
            except subprocess.TimeoutExpired:
                raise ClaudeError(f"Claude did not answer within {TIMEOUT_SECONDS} s.") from None
        if done.returncode != 0:
            raise ClaudeError(f"claude exited with {done.returncode}: {done.stderr.strip()[:500]}")
        try:
            answer = json.loads(done.stdout)
        except json.JSONDecodeError:
            raise ClaudeError("claude did not return JSON.") from None
        if answer.get("is_error") or not isinstance(answer.get("structured_output"), dict):
            raise ClaudeError(f"claude returned no structured answer ({answer.get('subtype')}).")
        result: dict[str, Any] = answer["structured_output"]
        return result

    return run


def trends_prompt(brief: dict[str, Any]) -> str:
    return f"""Eres analista de contenido para un estudio de pestañas, cejas y micropigmentación en
{brief["city"]}, Colombia. Busca en la web qué está funcionando ESTA semana ({brief["week_of"]}) en videos
cortos de belleza (Instagram Reels y TikTok) en Colombia y Latinoamérica: formatos, ganchos, tipos de
edición y audios. Prioriza fuentes de los últimos 30 días y descarta lo que ya pasó de moda.

Devuelve entre 3 y 8 tendencias aplicables a un estudio de belleza pequeño que graba con celular. En cada una:
nombre, formato, por qué funciona ahora, un gancho de ejemplo, una pista de audio (indica si suele estar en la
biblioteca comercial de Instagram, apta para cuentas de empresa) y las URL que abriste como fuente.
Escribe en español de Colombia."""


def ideas_prompt(brief: dict[str, Any], trends: dict[str, Any]) -> str:
    rules = "\n".join(f"- {rule}" for rule in brief["rules"])
    return f"""Eres guionista de videos cortos para un estudio de pestañas, cejas y micropigmentación en
{brief["city"]}, Colombia. Con las tendencias y los datos del estudio de abajo, propone exactamente
{IDEAS_PER_WEEK} ideas de video para la semana del {brief["week_of"]}.

Cada idea:
- se apoya en una tendencia de la lista (nómbrala) y en al menos un dato del brief, explicado en "why";
- tiene un gancho para los primeros 3 segundos (lo que se ve y lo que se dice);
- trae un guion por escenas (toma, texto en pantalla, voz) que se graba con celular en menos de 30 minutos;
- dice qué servicio empuja, a qué público (edad) le habla, el llamado a la acción y el mejor día para
  publicar, usando "timing" (días flojos para promociones, días antes de la quincena para ofertas)
  y "upcoming".
Reparte las ideas: al menos una de venta cruzada ("cross_sell_gaps"), una para clientas que les toca retoque
o que no han vuelto, sin ofertas personales ("clients_by_cycle"), y una educativa o de confianza.
Prioriza los servicios de "push.best_value_per_hour"; nunca propongas descuentos en "push.do_not_discount".

Reglas que ninguna idea puede romper:
{rules}

Brief del estudio (JSON, solo cifras agregadas):
{json.dumps(brief, ensure_ascii=False, indent=1)}

Tendencias de esta semana (JSON):
{json.dumps(trends, ensure_ascii=False, indent=1)}

Escribe en español de Colombia."""


def _is_url(value: str) -> bool:
    return value.startswith(("https://", "http://"))


def generate(brief: dict[str, Any], run: Runner) -> tuple[dict[str, Any], dict[str, Any]]:
    """Trends (with web search), then ideas (no tools). Returns ``(trends, ideas)``."""
    trends = run(trends_prompt(brief), TRENDS_SCHEMA, ("WebSearch", "WebFetch"))
    sourced = [t for t in trends.get("trends", []) if any(_is_url(u) for u in t.get("sources", []))]
    if not sourced:
        raise ClaudeError("No trend came back with a web source; the web search probably did not run.")
    ideas = run(ideas_prompt(brief, trends), IDEAS_SCHEMA, ())
    if len(ideas.get("ideas", [])) != IDEAS_PER_WEEK:
        raise ClaudeError(f"Expected {IDEAS_PER_WEEK} ideas, got {len(ideas.get('ideas', []))}.")
    return trends, ideas
