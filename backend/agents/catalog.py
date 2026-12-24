"""The agents that come with DMDEGPT. The migrate step writes them to the database.

There is one for each kind of work that DMDEGPT can do. Agents for code, for audio and video and
for automation follow together with those parts.
"""

_FIND = ["search_documents", "list_documents", "read_document"]
_SEE = ["find_artifacts", "read_artifact"]
_SKILLS = ["use_skill", "read_skill_file", "run_script"]
_MAKE = ["write_document", "make_artifact", "save_note"]

AGENTS = {
    "general": {
        "name": "General assistant",
        "description": "Everyday work, and work that needs several of the others.",
        "instructions": (
            "Split work with several independent parts into subtasks, and do the rest yourself. "
            "Answer simple questions at once, without any tool."
        ),
        "tools": [
            *_FIND,
            *_SEE,
            *_MAKE,
            *("change_document", "delete_artifact", "calculate", "analyze_table", "subtasks"),
            *_SKILLS,
        ],
        "max_steps": 15,
    },
    "research": {
        "name": "Research agent",
        "description": "Questions that need several searches in documents and a comparison.",
        "instructions": (
            "Search several times with different questions before you answer. Look for passages "
            "that contradict what you found. Say what the documents do not answer."
        ),
        "tools": [*_FIND, "subtasks", "write_document", "calculate", *_SKILLS],
        "max_steps": 15,
    },
    "knowledge": {
        "name": "Knowledge agent",
        "description": "Finding a fact, a rule or a document in the libraries.",
        "instructions": "Search, read the best place, and answer in a few sentences with sources.",
        "tools": [*_FIND, *_SKILLS],
        "max_steps": 8,
    },
    "document": {
        "name": "Document agent",
        "description": "Writing and changing documents, letters, reports and presentations.",
        "instructions": (
            "Find out first what the text needs: read what the user names. Then write it with "
            "one tool, and tell the user in one or two sentences what you made."
        ),
        "tools": [*_FIND, *_SEE, *_MAKE, "change_document", *_SKILLS],
        "max_steps": 12,
    },
    "data": {
        "name": "Data agent",
        "description": "Figures and tables: totals, averages, comparisons, spreadsheets, charts.",
        "instructions": (
            "Never calculate in your head: use analyze_table and calculate for every figure. "
            "Look at the columns of a table first. Say which spreadsheet a figure comes from."
        ),
        "tools": [*_SEE, "analyze_table", "calculate", "make_artifact", *_FIND, *_SKILLS],
        "max_steps": 15,
    },
    "learning": {
        "name": "Learning agent",
        "description": "Explaining a subject, study guides, flashcards and quizzes.",
        "instructions": (
            "Explain in small steps and plain words, with examples. Make flashcards or a quiz "
            "when the user wants to practise."
        ),
        "tools": [*_FIND, *_MAKE, *_SKILLS],
        "max_steps": 10,
    },
    "meeting": {
        "name": "Meeting agent",
        "description": "Minutes, decisions and actions from notes or a transcript of a meeting.",
        "instructions": (
            "Take only what was said. List decisions, and actions with who does what by when. "
            "Write “not named” where a person or a date is missing."
        ),
        "tools": [*_FIND, *_SEE, "write_document", "save_note", *_SKILLS],
        "max_steps": 10,
    },
}


def sync_agents(**_kwargs):
    """Add new agents and update those that no administrator has changed."""
    from .models import Agent

    for code, about in AGENTS.items():
        agent, is_new = Agent.objects.get_or_create(
            code=code, defaults=about | {"is_builtin": True}
        )
        if not is_new and not agent.is_changed:
            Agent.objects.filter(pk=agent.pk).update(**about)
