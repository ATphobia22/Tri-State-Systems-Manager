from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


def compile_ce_c_typst_packet(
    payload: dict[str, Any],
    template_path: Path = Path("reporting_typst/ce_c_packet.typ"),
    output_pdf_path: Path = Path("reports/ce_c_packet.pdf"),
) -> Path:
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    input_json_path = template_path.parent / "packet_input.json"
    input_json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    subprocess.run(
        ["typst", "compile", str(template_path), str(output_pdf_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return output_pdf_path
