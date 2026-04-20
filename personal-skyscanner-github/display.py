from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text

console = Console()


def print_header(args):
    lines = [
        f"  Origin       : {args.origin} ({args.origin_iata.upper()})",
        f"  Dates        : {args.depart} → {args.return_date}",
        f"  Travelers    : {args.adults} adult(s), "
        f"{len(args.children_ages)} child(ren) {('ages ' + ','.join(str(a) for a in args.children_ages)) if args.children_ages else ''}, "
        f"{args.infants} infant(s)",
        f"  Interests    : {args.interests}",
        f"  Budget       : {'$' + str(int(args.budget)) if args.budget else 'flexible'}",
        f"  Hotel Stars  : {'⭐' * args.hotel_stars if args.hotel_stars else 'any'}",
        f"  Max Stops    : {args.max_stops if args.max_stops is not None else 'any'}",
        f"  Max Layover  : {str(args.max_layover_hrs) + ' hrs' if args.max_layover_hrs else 'any'}",
        f"  Snow OK      : {args.snow}",
        f"  Destinations : evaluating {args.destinations} candidates",
        f"  Model        : {args.model}",
    ]
    console.print(Panel("\n".join(lines), title="[bold cyan]Travel Finder[/bold cyan]",
                         border_style="cyan"))
    console.print()


def print_progress(msg: str):
    console.print(f"[dim]  ▸ {msg}[/dim]")


def print_results(markdown_text: str):
    console.print()
    console.print(Panel(
        Markdown(markdown_text),
        title="[bold green]Results[/bold green]",
        border_style="green",
        padding=(1, 2),
    ))
