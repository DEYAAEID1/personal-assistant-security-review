# Security Review Snapshot

This is a sanitized, single-snapshot copy of the Personal Assistant source code prepared for an independent security review.

## Review rules
- Review code only. Do not execute destructive actions, migrations, deployments, or commands against a live database.
- Do not modify files in this repository. Report findings only.
- For each finding include severity, exact file and line, preconditions, a reproducible safe test, impact, and confidence.
- Separate confirmed vulnerabilities from hypotheses and hardening recommendations.
- Do not infer exploitability from a static pattern alone; trace the complete call path and authorization checks.
- Do not request, generate, or expose credentials, private data, or local machine identifiers.

## Scope exclusions
- Personal project-context notes, phone companion implementation, phone-monitor script, local databases, local environment files, logs, backups, and runtime data are intentionally excluded.
- The original working repository remains private and unchanged.

## Important
This snapshot may not include local uncommitted work. Review only the committed source snapshot and explicitly note any missing context.
