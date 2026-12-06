#!/usr/bin/env python3
"""Export pydantic model_json_schema of every model in an AI checkout's app/schemas.

  python3 ai_schema_export.py <ai-checkout> <out.json>

Imports only app.schemas.* of the given checkout (pydantic models; the job installs the AI-pinned pydantic).
Same method that produced BE src/main/resources/ai/schemas.json; the planning step compares the names BE pins.
"""
import importlib
import inspect
import json
import pkgutil
import sys
from pathlib import Path


def export(root):
    sys.path.insert(0, str(Path(root).resolve()))
    import pydantic
    import app.schemas as package
    models = {}
    for info in pkgutil.iter_modules(package.__path__):
        module = importlib.import_module('app.schemas.' + info.name)
        for name, value in vars(module).items():
            if inspect.isclass(value) and issubclass(value, pydantic.BaseModel) and value.__module__ == module.__name__:
                models.setdefault(name, value)
    return {name: model.model_json_schema() for name, model in models.items()}


if __name__ == '__main__':
    root, out = sys.argv[1:3]
    Path(out).write_text(json.dumps(export(root), sort_keys=True, indent=2, ensure_ascii=False) + '\n')
