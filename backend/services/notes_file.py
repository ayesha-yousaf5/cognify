"""Puts everything about a paper into one Markdown file."""


def make_notes(paper: dict, analysis: dict, chat: list[dict], highlights: list[dict]) -> str:
    out = [f"# {paper['title']}", ""]
    if paper.get("authors"):
        out += [paper["authors"], ""]

    def section(name: str, text: str):
        if text:
            out.extend([f"## {name}", "", text, ""])

    def listed(items: list[dict]) -> str:
        rows = []
        for item in items:
            source = item.get("source")
            rows.append(f"- {item['text']}" + (f" (page {source['page']})" if source else " (no matching sentence found, please check)"))
            if source:
                rows.append(f"  > {source['quote']}")
        return "\n".join(rows)

    section("Summary", analysis["summary"])
    section("In simple words", analysis["simple"])
    section("Findings", listed(analysis["findings"]))
    section("Method", listed(analysis["method"]))
    section("Limitations", listed(analysis["limitations"]))
    section("What could come next", analysis["future_work"])

    mine = []
    for h in highlights:
        mine += [f"> {h['source']['quote']} (page {h['source']['page']})", ""] + ([h["note"], ""] if h["note"] else [])
    section("My highlights and notes", "\n".join(mine).strip())

    answers = []
    for message in chat:
        if message["role"] == "user":
            answers += [f"**{message['message']}**", ""]
        else:
            pages = sorted({s["page"] for s in message["sources"]})
            answers += [message["message"] + (f" (page {', '.join(map(str, pages))})" if pages else ""), ""]
    section("My questions", "\n".join(answers).strip())
    section("References", "\n".join(f"{i}. {r['text']}" for i, r in enumerate(analysis["references"], start=1)))
    out.append("Made with Cognify. AI can be wrong, so check important points in the paper.")
    return "\n".join(out) + "\n"
