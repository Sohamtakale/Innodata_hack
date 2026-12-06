"""vs-submit: answer-submission CLI for VisionStress Harbor tasks.

Built on the pinned pallets/click checkout installed in this environment
(/app/click @ base_commit). Writes /app/answer.json.
"""

import json
from pathlib import Path

import click

ANSWER_PATH = Path("/app/answer.json")


@click.command()
@click.option("--answer", "answer", type=str, default=None, help="Answer as plain text (number or label).")
@click.option("--json-answer", "json_answer", type=str, default=None,
              help='Answer as a JSON value, e.g. 42, "North" or ["Jan", "Feb"].')
@click.option("--cannot-determine", is_flag=True, help="The image does not contain enough information.")
@click.option("--out", type=click.Path(dir_okay=False, path_type=Path), default=ANSWER_PATH, show_default=True)
def main(answer, json_answer, cannot_determine, out):
    """Record the answer to the visual question in the task instruction."""
    given = sum(x is not None and x is not False for x in (answer, json_answer, cannot_determine or None))
    if given != 1:
        raise click.UsageError("give exactly one of --answer, --json-answer, --cannot-determine")
    if cannot_determine:
        obj = {"answer": None, "status": "CANNOT_DETERMINE"}
    elif json_answer is not None:
        try:
            obj = {"answer": json.loads(json_answer), "status": "ANSWERED"}
        except json.JSONDecodeError as exc:
            raise click.BadParameter(f"not valid JSON: {exc}", param_hint="--json-answer") from exc
    else:
        obj = {"answer": answer, "status": "ANSWERED"}
    out.write_text(json.dumps(obj))
    click.echo(f"wrote {out}: {json.dumps(obj)}")


if __name__ == "__main__":
    main()
