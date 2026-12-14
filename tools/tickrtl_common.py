"""Shared helpers for the TickRTL evaluation kit."""
import re

# One fixed prompt wrapper, used for training rows AND for every evaluation run
# (base model and fine-tuned model), so the comparison is like for like.
PROMPT_PREFIX = (
    "You are an expert hardware designer. Generate synthesizable Verilog. "
    "Output only the complete module in ```verilog fences with no explanations.\n\n"
    "Implement the following hardware design in Verilog:\n\n"
)

_FENCE = re.compile(r"```[ \t]*(?:verilog|systemverilog|sv|v)?[ \t]*\r?\n(.*?)```", re.S | re.I)
_THINK = re.compile(r"<think>.*?</think>", re.S)


def build_prompt(description: str) -> str:
    return PROMPT_PREFIX + description.strip() + "\n"


def extract_verilog(text: str):
    """Pull the Verilog out of a model reply. Returns None if there is no module."""
    if not text:
        return None
    text = _THINK.sub("", text)
    for block in _FENCE.findall(text):
        if "module" in block and "endmodule" in block:
            return block.strip() + "\n"
    if "module" in text and "endmodule" in text:
        start = text.index("module")
        end = text.rindex("endmodule") + len("endmodule")
        return text[start:end].strip() + "\n"
    return None


# Model-written Verilog is run in a simulator. Refuse code that can touch the
# host through system tasks.
FORBIDDEN = ("$system", "$fopen", "$fwrite", "$fdisplay", "$fscanf", "$readmem")


def is_forbidden(code: str) -> bool:
    low = code.lower()
    return any(tok in low for tok in FORBIDDEN)
