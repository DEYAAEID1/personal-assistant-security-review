#!/usr/bin/env python3
"""Preview or safely backfill default titles using each conversation's first user message."""
from __future__ import annotations
import argparse
from personal_assistant.db import connect
from personal_assistant.conversation_titles import build_conversation_title


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write proposed titles; default is preview only")
    args = parser.parse_args()
    with connect() as db:
        conversations = db.execute(
            "SELECT id,title FROM assistant_conversations WHERE title='محادثة جديدة' ORDER BY id"
        ).fetchall()
        rows = []
        for conversation in conversations:
            messages = db.execute(
                "SELECT content FROM assistant_messages WHERE conversation_id=? AND sender='user' ORDER BY id",
                (conversation["id"],),
            ).fetchall()
            # Skip greetings and choose the first message that contains an actual topic.
            first_message = next(
                (message["content"] for message in messages
                 if build_conversation_title(message["content"]) != "محادثة جديدة"),
                None,
            )
            if first_message:
                rows.append((conversation["id"], conversation["title"], first_message))
        for conversation_id, old_title, first_message in rows:
            title = build_conversation_title(first_message)
            print(f"{'UPDATED' if args.apply else 'PREVIEW'} id={conversation_id}: {old_title} -> {title}")
            if args.apply:
                db.execute(
                    "UPDATE assistant_conversations SET title=? WHERE id=? AND title='محادثة جديدة'",
                    (title, conversation_id),
                )
    if not rows:
        print("No default-titled conversations with user messages found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
