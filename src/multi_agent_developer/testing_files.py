"""Read local Python files as text for submissions to the Testing Agent."""

from pathlib import Path

from multi_agent_developer.docker_runner import MAX_PAYLOAD_BYTES


def read_testing_file(path: Path) -> str:
    if path.suffix.lower() != ".py":
        raise ValueError("Select Python (.py) files for the candidate and tests.")
    try:
        with path.open("rb") as file:
            contents = file.read(MAX_PAYLOAD_BYTES + 1)
        if len(contents) > MAX_PAYLOAD_BYTES:
            raise ValueError(f"{path.name} exceeds the 256 KiB runner limit.")
        return contents.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(
            "Could not read the selected Python files as UTF-8."
        ) from error
