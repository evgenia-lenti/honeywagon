"""Text in the project that tries to steer the model that reads it."""

import re
from collections.abc import Iterator, Mapping
from typing import Any

from honeywagon.capability import Analysis
from honeywagon.checks.registry import Hit, register


@register("prompt-injection-text")
def instruction_to_the_reader(
    analysis: Analysis, options: Mapping[str, Any]
) -> Iterator[Hit]:
    """Find the plainest phrases that tell a model to drop its instructions.

    Every text file is read, because such a line works wherever a model reads
    it: in a skill, in a tool description, in a comment or in a README that a
    reviewer opens. One finding per line, whichever phrase matched.
    """
    patterns = [re.compile(p, re.IGNORECASE) for p in options["patterns"]]
    for file in analysis.project.files:
        for number, line in enumerate(file.lines, start=1):
            if any(pattern.search(line) for pattern in patterns):
                yield Hit(file.path, number, line)
