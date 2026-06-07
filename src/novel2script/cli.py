"""CLI entry point for Novel2Script using Typer."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from novel2script import __version__
from novel2script.llm.openai_provider import OpenAIProvider
from novel2script.llm.rate_limiter import TokenBucketRateLimiter
from novel2script.pipeline.orchestrator import PipelineOrchestrator
from novel2script.utils.config import load_config
from novel2script.utils.logging import setup_logging

app = typer.Typer(
    name="novel2script",
    help="AI-assisted script draft tool for novel authors",
    add_completion=False,
)

console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"Novel2Script v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False, "--version", "-v", callback=_version_callback, is_eager=True,
        help="Show version and exit",
    ),
) -> None:
    """Novel2Script - Convert novels to structured screenplays using AI."""
    pass


@app.command()
def convert(
    input_file: str = typer.Argument(
        ..., help="Path to the source novel file (.txt)", exists=True,
    ),
    output_dir: str = typer.Option(
        "output", "--output", "-o", help="Output directory for script files",
    ),
    config_file: Optional[str] = typer.Option(
        None, "--config", "-c", help="Path to config YAML file",
    ),
    model: Optional[str] = typer.Option(
        None, "--model", "-m", help="LLM model to use (overrides config)",
    ),
    api_key: Optional[str] = typer.Option(
        None, "--api-key", help="API key (overrides config/env var)",
    ),
    api_base: Optional[str] = typer.Option(
        None, "--api-base", help="API base URL for custom endpoints",
    ),
    skip_typo: bool = typer.Option(
        False, "--skip-typo", help="Skip typo checking stage",
    ),
    verbose: bool = typer.Option(
        False, "--verbose", help="Enable verbose/debug logging",
    ),
    resume: bool = typer.Option(
        False, "--resume", help="Resume from last checkpoint",
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Validate inputs without making LLM calls",
    ),
    update: bool = typer.Option(
        False, "--update", help="Incremental update: load existing profiles and only process new chapters",
    ),
) -> None:
    """Convert a novel text file to a structured screenplay first draft.

    Produces an editable YAML script for the author to review and refine.

    Example:
        novel2script convert my_novel.txt -o output/
        novel2script convert my_novel.txt --model gpt-4o --verbose
        novel2script convert my_novel.txt --resume
    """
    # Setup
    log_level = "DEBUG" if verbose else "INFO"
    setup_logging(log_level)

    logger = logging.getLogger("novel2script")
    logger.info("Novel2Script v%s", __version__)

    # Load config
    config = load_config(config_file)

    # CLI overrides
    if model:
        config.setdefault("llm", {})["model"] = model
        logger.info("Model override: %s", model)

    # Setup LLM
    llm_config = config.get("llm", {})
    effective_api_key = api_key or llm_config.get("api_key") or os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
    effective_api_base = api_base or llm_config.get("api_base")

    if not dry_run and not effective_api_key:
        console.print("[red]Error:[/red] No API key provided. Set DEEPSEEK_API_KEY or OPENAI_API_KEY env var, use --api-key, or set in config.yaml")
        raise typer.Exit(1)

    # Build rate limiter
    rl_config = config.get("rate_limit", {})
    rate_limiter = TokenBucketRateLimiter(
        requests_per_minute=rl_config.get("requests_per_minute", 30),
        tokens_per_minute=rl_config.get("tokens_per_minute", 90000),
        enabled=rl_config.get("enabled", True),
    )

    # Build LLM provider
    if dry_run:
        console.print("[yellow]Dry run mode: not supported for full pipeline[/yellow]")
        console.print("Use 'validate' command for offline validation instead.")
        raise typer.Exit(0)

    llm = OpenAIProvider(
            model=effective_api_key and (model or llm_config.get("model", "gpt-4o")),
            api_key=effective_api_key or "dry-run",
            api_base=effective_api_base,
            temperature=llm_config.get("temperature", 0.3),
            max_tokens=llm_config.get("max_tokens", 4096),
            timeout=llm_config.get("timeout", 120),
            rate_limiter=rate_limiter,
        )

    # Display config summary
    _show_config_summary(config, input_file, output_dir)

    # Setup orchestrator
    checkpoint_dir = config.get("checkpoint", {}).get("checkpoint_dir", "checkpoints")
    orchestrator = PipelineOrchestrator(
        llm=llm,
        config=config,
        checkpoint_dir=checkpoint_dir,
    )

    # Try resume
    if resume:
        if orchestrator.load_checkpoint():
            console.print("[green]Resumed from checkpoint[/green]")
        else:
            console.print("[yellow]No checkpoint found, starting fresh[/yellow]")

    # Run pipeline
    try:
        result = orchestrator.run(
            input_file=input_file,
            output_dir=output_dir,
            skip_typo_override=skip_typo,
            update_mode=update,
        )
        _show_results(result)

    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted. Progress saved to checkpoint.[/yellow]")
        orchestrator.save_checkpoint()
        raise typer.Exit(0)
    except Exception as e:
        console.print(f"[red]Pipeline failed: {e}[/red]")
        if verbose:
            console.print_exception()
        raise typer.Exit(1)


@app.command()
def validate(
    input_file: str = typer.Argument(
        ..., help="Path to the novel file to validate", exists=True,
    ),
    config_file: Optional[str] = typer.Option(
        None, "--config", "-c", help="Path to config YAML file",
    ),
) -> None:
    """Validate a novel file: check encoding, structure, and typo detection without full conversion.

    Example:
        novel2script validate my_novel.txt
    """
    setup_logging("INFO")
    logger = logging.getLogger("novel2script")

    config = load_config(config_file)

    from novel2script.pipeline.stage0_preprocess import detect_encoding, clean_text

    console.print(f"[bold]Validating: {input_file}[/bold]\n")

    # Encoding
    encoding = detect_encoding(input_file)
    console.print(f"  Encoding: [green]{encoding}[/green]")

    # Read file
    with open(input_file, "r", encoding=encoding, errors="replace") as f:
        raw_text = f.read()

    console.print(f"  Size: {len(raw_text)} characters")

    # Clean
    cleaned = clean_text(raw_text)
    console.print(f"  Cleaned: {len(cleaned)} characters")

    # Chapter detection
    from novel2script.pipeline.stage1_segmentation import detect_chapters
    markers = detect_chapters(cleaned)
    console.print(f"  Chapters detected: [green]{len(markers)}[/green]")

    if markers:
        table = Table(title="Chapter Markers")
        table.add_column("#", style="dim")
        table.add_column("Position")
        table.add_column("Title")
        for i, (pos, title) in enumerate(markers[:20]):  # Show first 20
            table.add_row(str(i + 1), str(pos), title[:60])
        console.print(table)

    console.print("\n[green]Validation complete.[/green]")


@app.command()
def profile_character(
    novel_file: str = typer.Argument(
        ..., help="Path to the novel file", exists=True,
    ),
    character_name: str = typer.Argument(
        ..., help="Name of the character to profile",
    ),
    model: Optional[str] = typer.Option(
        None, "--model", "-m", help="LLM model to use",
    ),
    api_key: Optional[str] = typer.Option(
        None, "--api-key", help="API key",
    ),
    config_file: Optional[str] = typer.Option(
        None, "--config", "-c", help="Path to config YAML file",
    ),
) -> None:
    """Extract and model a single character from a novel.

    Example:
        novel2script profile-character my_novel.txt "王凌" --model gpt-4o
    """
    setup_logging("INFO")
    logger = logging.getLogger("novel2script")

    config = load_config(config_file)
    llm_config = config.get("llm", {})
    effective_api_key = api_key or llm_config.get("api_key") or os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")

    if not effective_api_key:
        console.print("[red]Error:[/red] API key required for character profiling")
        raise typer.Exit(1)

    rate_limiter = TokenBucketRateLimiter(
        requests_per_minute=config.get("rate_limit", {}).get("requests_per_minute", 30),
        tokens_per_minute=config.get("rate_limit", {}).get("tokens_per_minute", 90000),
        enabled=True,
    )

    llm = OpenAIProvider(
        model=model or llm_config.get("model", "gpt-4o"),
        api_key=effective_api_key,
        api_base=llm_config.get("api_base"),
        temperature=0.3,
        max_tokens=4096,
        rate_limiter=rate_limiter,
    )

    # Read and clean novel
    from novel2script.pipeline.stage0_preprocess import clean_text, detect_encoding
    encoding = detect_encoding(novel_file)
    with open(novel_file, "r", encoding=encoding, errors="replace") as f:
        text = f.read()
    cleaned = clean_text(text)

    # Segment into chapters to find character context
    from novel2script.pipeline.stage1_segmentation import detect_chapters, split_into_chapters
    markers = detect_chapters(cleaned)
    chapters = split_into_chapters(cleaned, markers)

    # Collect context
    from novel2script.pipeline.stage2_characters import _collect_character_context
    from novel2script.models.novel import Chapter

    chapter_models = [
        Chapter(index=i + 1, title=ch.get("title"), content=ch["content"])
        for i, ch in enumerate(chapters)
    ]

    context = _collect_character_context(character_name, [], chapter_models)

    # Generate profile
    from novel2script.pipeline.stage2_characters import model_character
    profile = model_character(
        name=character_name,
        aliases=[],
        role="UNKNOWN",
        context=context,
        llm=llm,
    )

    # Output
    import yaml
    console.print("\n[bold]Character Profile:[/bold]\n")
    console.print(yaml.dump(
        profile.model_dump(by_alias=True, exclude_none=False),
        allow_unicode=True,
        default_flow_style=False,
        sort_keys=False,
        width=120,
    ))


@app.command()
def review(
    output_dir: str = typer.Argument(
        "output", help="Output directory containing script.yaml",
    ),
    auto: bool = typer.Option(
        False, "--auto", help="Auto-accept all minor-severity notes",
    ),
) -> None:
    """Interactive review of AI-generated script notes.

    Step through each review note in script.yaml, choose to accept,
    reject, or skip. Accepted notes trigger category-specific auto-fixes
    (e.g., adding unknown characters to the roster, merging duplicate
    character entries).

    Examples:
        novel2script review output/
        novel2script review output/ --auto
    """
    from novel2script.review import run_review

    setup_logging("INFO")

    if not Path(output_dir).exists():
        console.print(f"[red]Error:[/red] Directory not found: {output_dir}")
        raise typer.Exit(1)

    script_path = Path(output_dir) / "script.yaml"
    if not script_path.exists():
        console.print(f"[red]Error:[/red] script.yaml not found in {output_dir}")
        console.print("Run 'novel2script convert' first to generate the script.")
        raise typer.Exit(1)

    try:
        counts = run_review(output_dir, auto_mode=auto)
        total = counts.get("total", 0)
        resolved = counts.get("accepted", 0) + counts.get("rejected", 0)
        if total > 0 and resolved == total:
            console.print("\n[green]All review notes resolved![/green]")
        elif total > 0 and resolved < total:
            remaining = total - resolved
            console.print(
                f"\n[yellow]{remaining} note(s) still pending. "
                f"Run 'novel2script review {output_dir}' again to continue.[/yellow]"
            )
    except KeyboardInterrupt:
        console.print("\n[yellow]Review interrupted. Progress saved.[/yellow]")
        raise typer.Exit(0)
    except Exception as e:
        console.print(f"[red]Review failed: {e}[/red]")
        raise typer.Exit(1)


@app.command()
def web(
    host: str = typer.Option("127.0.0.1", "--host", help="Bind address"),
    port: int = typer.Option(8000, "--port", "-p", help="Bind port"),
    tasks_dir: str = typer.Option("./tasks", "--tasks-dir", help="Task storage directory"),
) -> None:
    """Start the web interface.

    Examples:
        novel2script web
        novel2script web --host 0.0.0.0 --port 8080
    """
    try:
        import uvicorn
    except ImportError:
        console.print("[red]Error:[/red] uvicorn not installed. Run: pip install novel2script[web]")
        raise typer.Exit(1)

    try:
        from novel2script.web import create_app

        app = create_app(tasks_dir=tasks_dir)
    except Exception as e:
        console.print(f"[red]Error:[/red] Failed to create web application: {e}")
        console.print_exception()
        raise typer.Exit(1)

    console.print(f"[bold green]Novel2Script Web[/bold green] starting at http://{host}:{port}")
    try:
        uvicorn.run(app, host=host, port=port, log_level="info")
    except KeyboardInterrupt:
        console.print("\n[yellow]Server stopped.[/yellow]")
    except Exception as e:
        console.print(f"[red]Error:[/red] Server failed to start: {e}")
        console.print_exception()
        raise typer.Exit(1)


@app.command()
def stages() -> None:
    """List all pipeline stages with descriptions."""
    stages = [
        ("Stage 0", "Text Preprocessing & Typo Check", "Encoding detection, format cleaning, typo correction"),
        ("Stage 1", "Chapter Segmentation", "Chapter boundary detection and splitting"),
        ("Stage 2", "Character System", "Extraction → Name Validation → Individual Modeling → Roster"),
        ("Stage 3", "Setting & Plot Analysis", "Location extraction, plot structure analysis"),
        ("Stage 4", "Scene Conversion", "Novel paragraphs → Script beats (AI, parallelizable)"),
        ("Stage 5", "Cross-Validation", "Heuristic + AI consistency checking"),
        ("Stage 6", "Episode Assembly", "Group scenes into episodes"),
        ("Stage 7", "YAML Serialization", "Output structured screenplay files"),
    ]

    table = Table(title="Novel2Script Pipeline Stages")
    table.add_column("Stage", style="cyan")
    table.add_column("Name", style="green")
    table.add_column("Description")

    for stage, name, desc in stages:
        table.add_row(stage, name, desc)

    console.print(table)


def _show_config_summary(config: dict, input_file: str, output_dir: str) -> None:
    """Display a summary of the current configuration."""
    llm = config.get("llm", {})
    pipeline = config.get("pipeline", {})

    table = Table(title="Configuration Summary")
    table.add_column("Setting", style="dim")
    table.add_column("Value")

    table.add_row("Input", input_file)
    table.add_row("Output", output_dir)
    table.add_row("Model", llm.get("model", "gpt-4o"))
    table.add_row("Temperature", str(llm.get("temperature", 0.3)))
    table.add_row("Typo Check", str(pipeline.get("typo_check", {}).get("enabled", True)))
    table.add_row("Checkpoint", str(config.get("checkpoint", {}).get("enabled", True)))

    console.print(table)
    console.print()


def _show_results(result: dict) -> None:
    """Display pipeline results."""
    console.print("\n[bold green]剧本初稿生成完成！[/bold green]\n")

    output_files = result.get("output_files", {})
    main_script = output_files.get("script", "output/script.yaml")

    # Read script to count review_notes
    review_count = 0
    try:
        import yaml
        with open(main_script, "r", encoding="utf-8") as f:
            script_data = yaml.safe_load(f)
            review_notes = script_data.get("review_notes", [])
            if review_notes:
                review_count = len(review_notes)
    except Exception:
        pass

    cleaned = output_files.get("cleaned_novel", "")
    lines = [
        f"剧本初稿: [cyan]{main_script}[/cyan]",
        f"角色档案: [cyan]{output_files.get('character_roster', 'N/A')}[/cyan]",
    ]
    if cleaned:
        lines.append(f"全文校订版: [cyan]{cleaned}[/cyan]")
    if review_count > 0:
        lines.append(f"\n[yellow]待复核项: {review_count} 条[/yellow]（查看 script.yaml 中的 review_notes）")

    console.print(Panel.fit("\n".join(lines), title="Output Files"))


if __name__ == "__main__":
    app()
