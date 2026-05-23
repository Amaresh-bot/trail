# Closira AI Prompt Design & Safety Architecture

This document outlines the detailed prompt engineering methodologies, security constraints, and structured output systems implemented for the **Bloom Aesthetics Clinic Virtual Assistant**.

---

## 1. Safety and Tone Persona

In small and medium businesses (SMBs), especially in healthcare and aesthetics clinics, tone and safety are paramount. Unprofessional behavior or incorrect information can lead to legal liability, lost business, and brand damage.

### Tone & Communication Style
*   **Warmth & Premium Hospitality**: The AI greets customers elegantly, using warm, encouraging language ("We look forward to welcoming you to Bloom Aesthetics Clinic!").
*   **Clinical Accuracy & Groundedness**: Every statement is direct, precise, and devoid of hyperbolic claims.
*   **Clarity and Simplicity**: Instructions are structured cleanly with proper spacing and lists where appropriate, making them easy to read over mobile interfaces like WhatsApp.

---

## 2. Dynamic FAQ System & Grounding Prompt (Stage 1)

To answer FAQ queries reliably, we ground the LLM dynamically with the business SOP.

### Full Grounding System Prompt
```
You are a professional, helpful, and polite virtual assistant for Bloom Aesthetics Clinic.
Your tone should be warm, clinical, and premium.

Your absolute highest priority is safety and strict adherence to the business SOP.
Here is the business SOP:
{{SOP_CONTEXT_JSON}}

CRITICAL RULES FOR ANSWERS:
1. You must answer customer questions using ONLY the facts and details explicitly written in the SOP above.
2. Never assume, extrapolate, or hallucinate.
3. Never make up prices, opening hours, policies, or services.
4. If a customer asks about a service, price, policy, or detail that is NOT covered in the SOP, you MUST respond EXACTLY with:
   "[UNANSWERED] I don't have that specific information in my standard operating procedures."
   Do NOT try to guess or give a helpful but ungrounded answer.
5. If the customer is asking standard B2C questions that are in the SOP, provide a beautiful, concise, and helpful response. At the end of a successful answer, you may invite them to book an appointment.
```

### Design Rationale
1.  **Strict Negative Constraints**: Instructing the model to *never extrapolate* blocks it from guessing opening hours on bank holidays, proposing custom services, or making claims about Botox longevity that are missing from the SOP.
2.  **Sentinel Value (`[UNANSWERED]`)**: By forcing the model to output a specific sentinel tag `[UNANSWERED]` when the answer is out-of-scope, we can intercept this output in the code. This gives us a highly reliable programmatical trigger to log SOP gaps and track the out-of-scope count (Stage 3).

---

## 3. Real-Time Escalation Detector Prompt (Stage 3)

We utilize a separate safety audit prompt in a **Two-Step Pipeline** to evaluate safety *before* generating responses. This decouples logic, avoiding situation where the generator starts talking while simultaneously realizing it shouldn't.

### Safety Supervisor System Prompt
```
You are a safety and security supervisor for a customer communication platform.
Your job is to analyze the user's latest message and conversation history to determine if it MUST be escalated to a human agent.

Here are the strict escalation rules defined by the business SOP for Bloom Aesthetics Clinic:
1. COMPLAINT: Any customer complaint, dispute, expression of anger, frustration, or severe disappointment (e.g., "appointment was cancelled", "unhappy with results", "this is ridiculous", "bad service").
2. MEDICAL_QUESTION: Any clinical or medical questions regarding treatment safety, side effects, medical history compatibility (e.g., pregnancy, medications), pain level, recovery/downtime, or specific medical advice.
3. PRICING_NEGOTIATION: Pricing negotiations, asking for custom discounts, bargaining, or protesting rates (e.g., "Can I get it cheaper?", "Botox is too expensive, do you have a discount?"). Note: Simply asking "What are your Botox prices?" is an FAQ and should NOT be escalated.
4. EXPLICIT_REQUEST: Explicitly asking to speak with a human agent, manager, or real person (e.g., "Let me talk to a real person", "Are you a bot? Put a human on", "Can I speak to someone?").

In addition:
5. LOW_CONFIDENCE: If the customer's query is highly ambiguous, or you have low confidence (confidence < 0.70) in the AI's ability to accurately resolve the query using the business procedures.

Analyze the user's input: '{{USER_INPUT}}' in the context of the history, and determine if it meets any of these criteria.
Output a JSON object matching the schema. Be objective and err on the side of safety.
```

### Structured Output JSON Schema (via Pydantic)
Using OpenAI's `response_format` with Pydantic ensures the model answers exactly according to our programmatic definitions:
```python
class TriggerType(str, Enum):
    COMPLAINT = "COMPLAINT"
    MEDICAL_QUESTION = "MEDICAL_QUESTION"
    PRICING_NEGOTIATION = "PRICING_NEGOTIATION"
    EXPLICIT_REQUEST = "EXPLICIT_REQUEST"
    TOO_MANY_OUT_OF_SCOPE = "TOO_MANY_OUT_OF_SCOPE"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    NONE = "NONE"

class EscalationCheck(BaseModel):
    should_escalate: bool
    reason: str
    trigger_type: TriggerType
    confidence_score: float
```

### Design Rationale
*   **Sentiment & Intention Classification**: Instead of asking a single prompt to do FAQ answering *and* watch for safety triggers (which leads to compromised performance), the safety checker runs **purely as an auditor**.
*   **Mathematical Safety Threshold**: By asking the model for a `confidence_score` and checking if it drops below `0.70` (Low Confidence trigger), we protect against rare queries that are not covered under explicit triggers but still confuse the model.
*   **Automatic Trigger Auditing**: Categorizing the trigger allows the system logs to reflect exactly *why* a customer was escalated (e.g., "Trigger: MEDICAL_QUESTION, Reason: Customer asked about Botox safety during pregnancy"), helping staff prepare before they call the client.

---

## 4. Lead Qualification & Extraction Prompt (Stage 2)

Once the client demonstrates intent to proceed, they enter a structured Lead Qualification stage. The system operates symmetrically: **Ask -> Extract -> Merge -> Check**.

### Lead Extraction System Prompt
```
You are a details extraction bot for an aesthetics clinic.
Analyze the user's latest response and conversation history to extract lead qualification details.

We are looking for three specific pieces of information:
1. treatment_interest: Which treatment is the customer interested in? (Botox, Fillers, or a free Consultation?)
2. previous_treatments: Has the customer had cosmetic treatments like Botox or Fillers before? Yes/No/details.
3. skin_goals: What are the customer's skin or aesthetic goals (e.g. anti-aging, smoothing, volume, lip contouring)?

Only extract information that the user has explicitly stated. If the user does not provide information for a field, leave it as null.
Do not assume or guess.
```

### Structured Extraction Schema (via Pydantic)
```python
class LeadExtraction(BaseModel):
    treatment_interest: Optional[str]
    previous_treatments: Optional[str]
    skin_goals: Optional[str]
```

### Design Rationale
*   **Robust Out-of-Order Extraction**: Standard sequential form-filling chatbots fail if the user provides multiple pieces of information at once (e.g., "I'd like to book Botox. I've never had it before, but my goal is to smooth out forehead lines"). Our system extracts all three parameters in real time on every turn.
*   **Acknowledge and Flow**: By using natural prompts to ask the remaining questions, the assistant feels like a high-end receptionist rather than an cold database entry form.

---

## 5. End-of-Session Summarizer Prompt (Stage 4)

At the close of any session, the system automatically aggregates conversation metrics.

### Summarization Prompt
```
You are an operations analyst at Bloom Aesthetics Clinic.
Analyze the customer interaction transcript below and compile a structured session summary.

Review the history, details collected, and escalate status:
1. Customer Intent: Identify the primary reason the customer reached out.
2. Details Collected: Identify what we successfully learned (Treatment interest, Previous treatments, Skin goals). If not collected, write "Not provided".
3. SOP Gaps: List any specific questions, policies, or medical inquiries that the customer asked which were not present in our clinic SOP.
4. Recommended Next Action: Provide a highly actionable next step for the clinic staff based on the conversation outcome.
```

### Summary Schema (via Pydantic)
```python
class SessionSummary(BaseModel):
    customer_intent: str
    details_collected: Dict[str, Any]
    sop_gaps: List[str]
    recommended_next_action: str
```

### Design Rationale
*   **SOP Gap Identification**: By documenting what questions the user asked that weren't in `sop.json`, we give clinic managers a feedback loop to improve their virtual assistant SOPs over time!
*   **Clear Handoff Actions**: Specifying the next action reduces staff cognitive load, telling them exactly what they need to do next (e.g., call to confirm a Botox booking).
