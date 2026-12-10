"""Allow `python -m rag ...` as an alias of `python -m rag.cli ...`."""

from rag.cli import main

raise SystemExit(main())
