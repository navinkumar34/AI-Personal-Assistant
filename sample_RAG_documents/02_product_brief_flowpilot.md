# Product Brief — FlowPilot
Version: 2.0
Owner: Product Team
Last updated: 1 December 2026

## Product overview
FlowPilot is NovaTech Labs' workflow automation platform. It helps small teams manage recurring work, approvals, reminders, and shared process documentation.

## Core capabilities
1. Workflow templates: Create reusable checklists for recurring processes.
2. Task assignment: Assign tasks to a person, set a due date, and track status.
3. Approval steps: Route selected tasks to a manager for approval.
4. Knowledge library: Upload PDF, TXT, and Markdown documents and search their contents.
5. Activity history: View task changes, approvals, and workflow events.

## User roles
- Admin: Manages workspace settings, users, and integrations.
- Manager: Creates workflows, assigns tasks, and approves requests.
- Member: Completes assigned tasks and adds comments.
- Viewer: Can read workflows and reports but cannot edit them.

## Plans and limits
- Starter: Up to 5 users and 10 active workflows.
- Team: Up to 25 users and 100 active workflows.
- Business: Up to 100 users and 500 active workflows.
- A workspace can upgrade at any time. Downgrades take effect at the next billing renewal.

## Security
- Access is controlled by workspace role.
- Uploaded documents are visible only to members of the workspace, subject to their role.
- API keys must be stored in environment variables or a secrets manager, never committed to source control.
- FlowPilot does not use customer documents to train public models.

## Known limitations
- The current beta does not support offline task editing.
- Workflow templates cannot be shared across separate workspaces.
- Email notifications may be delayed by up to 5 minutes.
- The beta knowledge library supports PDF, TXT, and Markdown files only.

Note: FlowPilot is a fictional product for testing RAG retrieval and chatbot responses.
