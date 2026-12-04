# Multi-Agent Orchestration Test Prompts

## 1. Research → Tasks → Calendar (Three Agents in Sequence)

### Prompt

Research the top 3 open-source vector databases and compare them.

Then create a high-priority task called "Evaluate Qdrant" due tomorrow.

After that, schedule a 45-minute meeting called "Vector DB Decision" tomorrow at 3:00 PM.

### Expected Results

1. **Research Agent**
   - Runs first.
   - Compares the top 3 open-source vector databases.
   - Provides key features, advantages, disadvantages, and sources.

2. **Task Manager Agent**
   - Creates a task titled `Evaluate Qdrant`.
   - Sets priority to `High`.
   - Sets the due date to tomorrow.

3. **Calendar Agent**
   - Creates an event titled `Vector DB Decision`.
   - Schedules it for tomorrow, from 15:00 to 15:45.
   - Sets the duration to 45 minutes.

### Expected Response Structure

- Research
- Tasks
- Calendar
- Summary

---

## 2. Multiple Actions on the Same Agent, Followed by Another Agent

### Prompt

Create an urgent task called "Prepare demo slides".

After creating it, show me all my pending tasks sorted by priority.

Then show my calendar events for the next 3 days.

### Expected Results

1. **Task Manager Agent**
   - Creates the task `Prepare demo slides`.
   - Sets its priority to `Urgent`.
   - Retrieves all pending tasks after creation.
   - Sorts the pending tasks by priority, with urgent tasks first.

2. **Calendar Agent**
   - Retrieves calendar events for the next 3 days.
   - Lists the events or explicitly reports if no events are found.

### Expected Response Structure

- Task Creation
- Pending Tasks (sorted by priority)
- Calendar Events
- Summary

### What This Tests

- Multiple actions executed sequentially by one agent.
- Whether the agent can retrieve updated data after creating a record.
- Whether orchestration correctly proceeds to a second agent.

---

## 3. Documents → Tasks → Calendar (Knowledge Agent and Two Action Agents)

**Prerequisite:** Upload the reimbursement policy document before running this test.

### Prompt

Create a calendar event called "Expense Reimbursement Office hours" on 06 Dec 2026 at 5 PM IST.

Also create a high-priority task called "Attend Expense Reimbursement Office hours" with due date 06 Dec 2026.

Also, use the Knowledge Agent to fetch and summarize the reimbursement details from the uploaded documents, including eligible expenses, travel expenses, required receipts, submission deadlines, and approval limits. Use the uploaded documents as the source and do not use internet search.

### Expected Results

1. **Knowledge Agent**
   - Searches and reads the uploaded reimbursement documents.
   - Retrieves eligible expenses and travel reimbursement rules.
   - Identifies required receipts and supporting documents.
   - Retrieves submission deadlines and approval limits.
   - Uses only information supported by the uploaded documents.
   - Clearly identifies details not specified in the documents.

2. **Task Manager Agent**
   - Creates a task titled `Attend Expense Reimbursement Office hours`.
   - Sets priority to `High`.
   - Sets the due date to `20 December 2026`.

3. **Calendar Agent**
   - Creates an event titled `Expense Reimbursement Office hours`.
   - Sets the date to `20 December 2026`.
   - Sets the start time to `17:00 IST`.

### Expected Response Structure

- Knowledge / Reimbursement Details
- Tasks
- Calendar
- Summary

---

## Overall Test Objectives

These test cases verify whether FlowPilot can:

1. Route requests to the correct specialized agents.
2. Execute multiple agents in the requested sequence.
3. Execute multiple actions within a single agent.
4. Pass results and context between agents.
5. Perform actual database operations instead of only describing actions.
6. Retrieve newly created records immediately.
7. Read uploaded documents through the Knowledge Agent.
8. Return a structured response with the results of every action.

**Important:** An agent action must be considered successful only after the operation has actually completed and the resulting data has been verified. The orchestrator must report failures rather than claiming success.