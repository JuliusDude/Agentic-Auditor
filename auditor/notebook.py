"""Extract the Python code of a Jupyter notebook for static analysis."""

import json

PYTHON_SUFFIXES = (".py", ".pyw", ".ipynb")


def is_python(file: str) -> bool:
    """Files analyzed as Python: modules, windowed scripts and notebook code cells."""
    return file.lower().endswith(PYTHON_SUFFIXES)


def notebook_source(text: str) -> str:
    """Join nbformat 4 code cells into one script.

    Each cell starts with an `# In[n]:` header line, so reported line numbers
    count through the extracted script in cell order. IPython magics and shell
    escapes are commented out to keep the line count. Outputs are ignored.
    Raises ValueError for anything that is not a version 4 notebook.
    """
    document = json.loads(text)
    if not isinstance(document, dict) or document.get("nbformat") != 4 or not isinstance(document.get("cells"), list):
        raise ValueError("unsupported notebook format")
    lines = []
    number = 0
    for cell in document["cells"]:
        if not isinstance(cell, dict) or cell.get("cell_type") != "code":
            continue
        source = cell.get("source", "")
        if isinstance(source, list):
            source = "".join(part for part in source if isinstance(part, str))
        if not isinstance(source, str):
            raise ValueError("unsupported notebook cell")
        number += 1
        lines.append(f"# In[{number}]:")
        cell_lines = source.splitlines()
        cell_magic = bool(cell_lines) and cell_lines[0].lstrip().startswith("%%")
        for line in cell_lines:
            stripped = line.lstrip()
            if cell_magic or stripped.startswith(("%", "!")):
                lines.append("# " + line)
            else:
                lines.append(line)
    return "\n".join(lines) + "\n"
