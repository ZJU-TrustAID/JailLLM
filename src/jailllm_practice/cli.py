"""Also used by console scripts installed before the package migration."""

from jailllm.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
