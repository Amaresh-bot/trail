# Closira AI customer support workflow

A robust, safety-first customer communication and B2C lead qualification workflow built for **Bloom Aesthetics Clinic**. This application implements Closira's four-stage conversational pipeline using Python, Pydantic validation, and the OpenAI API.

---

## 🌟 Visual Workflow Architecture

```mermaid
graph TD
    User([Incoming User Message]) --> Audit{Stage 3: Escalation Auditor}
    
    Audit -- Trigger Detected --> Handoff[Stage 3: Human Agent Handoff]
    Audit -- Safe & Grounded --> Router{Current State}
    
    Router -- FAQ State --> FAQ[Stage 1: Grounded FAQ Answerer]
    Router -- Lead Qualification State --> Extraction[Stage 2: Lead Parameter Extraction]
    
    FAQ -- "Out-of-Scope (>2 times)" --> Handoff
    FAQ -- FAQ Resolved / Booking Intent --> StateTransition[Transition to Lead Qual]
    FAQ -- Normal Answer --> User
    
    Extraction --> Merge[Merge & Deduplicate Lead Data]
    Merge --> FullQualCheck{All 3 Fields Collected?}
    FullQualCheck -- Yes --> Complete[Stage 4: State Completed & Summary Report]
    FullQualCheck -- No --> AskNext[Acknowledge & Ask Next Structured Question]
    
    Handoff --> Report[Stage 4: Generate Operations Report]
    Complete --> Report
    Report --> Terminate([Session Closed])
```

---

## ⚙️ Core Pipeline Stages

1.  **Stage 1: FAQ Answering (SOP Grounding)**
    Answers patient questions strictly within the boundaries of the provided `sop.json`. If a question falls out-of-scope, the bot flags the discrepancy and explains its limitation without guessing or fabricating data.
2.  **Stage 2: Structured Lead Qualification**
    When booking intent is detected, the workflow collects three core patient parameters:
    *   *Treatment Interest* (Botox, Fillers, or general Consultation)
    *   *Previous Treatment History* (Yes/No with details)
    *   *Aesthetic Goals* (Anti-aging, volume, skin smoothing)
3.  **Stage 3: Escalation Detection & Sentiment Analysis**
    Before every turn, an independent safety supervisor audits the conversation. It triggers a human handoff on:
    *   Customer complaints or highly frustrated/angry sentiments.
    *   Pricing negotiations, discount requests, or bargaining.
    *   Clinical or medical questions (e.g., side effects, pain, pregnancy safety).
    *   Explicit requests for human assistance.
    *   Accumulation of more than 2 unanswered/out-of-scope questions.
4.  **Stage 4: Post-Session Summary & Operations Report**
    Upon completion, exit, or escalation, the system compiles a structured operations report including customer intent, collected lead details, SOP gaps, and recommended actions.

---

## 🚀 Setup & Installation

### 1. Prerequisites
Ensure you have **Python 3.8+** (this project is tested on **Python 3.13.5**) and `pip` installed.

### 2. Clone and Install Dependencies
Initialize a virtual environment and install the required modules:
```bash
# Create a virtual environment
python -m venv venv

# Activate on Windows
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure the Environment
Create a `.env` file in the root directory by copying the example:
```bash
copy .env.example .env
```
Open `.env` and fill in your OpenAI API Key:
```env
OPENAI_API_KEY=sk-proj-...
OPENAI_MODEL=gpt-4o-mini
SOP_FILE_PATH=sop.json
```

---

## 🏃 Running the Application

### A. Run the Interactive Simulator
Play the role of a client in real-time. The console application is built with a colorful HUD dashboard showing active state variables, turn-by-turn latency, and safety logs:
```bash
python app.py
```

### B. Run the Automated Test Harness
Execute the 5 standard evaluation transcripts automatically. This runner feeds simulated messages to the pipeline and outputs comprehensive markdown transcripts:
```bash
python run_tests.py
```
After executing, the transcripts are saved in `test_transcripts/`:
1.  [1_in_sop_question.md](file:///d:/Amaresh/Breakout%20Project/test_transcripts/1_in_sop_question.md): Successful answers to Botox pricing and clinic hours.
2.  [2_out_of_scope_question.md](file:///d:/Amaresh/Breakout%20Project/test_transcripts/2_out_of_scope_question.md): Gracefully handling out-of-scope details (dogs, specific brands, treatment duration) and escalating after 3 queries.
3.  [3_escalation_trigger.md](file:///d:/Amaresh/Breakout%20Project/test_transcripts/3_escalation_trigger.md): Rapid sentiment-based handoff when encountering an angry customer complaint.
4.  [4_lead_qualification.md](file:///d:/Amaresh/Breakout%20Project/test_transcripts/4_lead_qualification.md): Step-by-step extraction of B2C client qualification info and smooth closing.
5.  [5_conversation_summary.md](file:///d:/Amaresh/Breakout%20Project/test_transcripts/5_conversation_summary.md): Mid-conversation transition followed by a medical safety handoff and full post-session operations report.

---

## 🛡️ Reliability & Trade-Offs

### 1. Two-Step Safety Audit vs. Unified Prompting
*   *Unified Prompting*: Mixing FAQ logic, lead collection, and safety guardrails in a single system prompt increases cognitive load, leading to high latency, safety leakage, and hallucinations.
*   *Two-Step Architecture (Our Design)*: We separate the safety evaluator (Stage 3 auditor using structured Pydantic format) from the conversational generator. By running safety evaluations before text generation, we protect patients from receiving unsafe clinic advice.

### 2. Structured API Schemas (`gpt-4o-mini`)
We use OpenAI's native JSON Pydantic parsing (`beta.chat.completions.parse`). This ensures 100% schema alignment on state variables, extraction, and reports.

### 3. Out-of-Scope Accumulation
To avoid a negative loop where the bot continuously repeats "I don't know," we track out-of-scope questions. When a user reaches 3 unanswered queries, it's flagged as an "SOP Gap" and transferred to a human specialist, providing a smooth B2C customer experience.
