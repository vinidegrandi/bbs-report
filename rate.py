import json
from benchmark import OUT, write_scores
write_scores(json.loads((OUT / "characters.json").read_text()), json.loads((OUT / "gq_rank.json").read_text())["lists"])
