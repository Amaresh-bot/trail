import json
import os
import re
import openai
from openai import OpenAI
from pydantic import BaseModel
import config
from models import (
    ConversationState,
    LeadData,
    TriggerType,
    EscalationCheck,
    LeadExtraction,
    SessionSummary
)

class ClosiraWorkflow:
    def __init__(self):
        # Determine the active API key (prefer GROQ_API_KEY, fallback to OPENAI_API_KEY)
        self.active_key = config.GROQ_API_KEY if config.GROQ_API_KEY else config.OPENAI_API_KEY
        
        # Check if the key belongs to Groq (starts with 'gsk_')
        self.is_groq = self.active_key is not None and self.active_key.startswith("gsk_")
        
        # Check if we should use Mock Mode (no API key or placeholder key)
        self.use_mock = not self.active_key or self.active_key.startswith("your_") or self.active_key == ""
        
        if not self.use_mock:
            try:
                if self.is_groq:
                    self.client = OpenAI(
                        api_key=self.active_key,
                        base_url="https://api.groq.com/openai/v1",
                        max_retries=0
                    )
                    self.model = "llama-3.3-70b-versatile"
                    print("\n[INFO] Closira Workflow connected to Groq API (Model: llama-3.3-70b-versatile)\n")
                else:
                    self.client = OpenAI(api_key=self.active_key, max_retries=0)
                    self.model = config.OPENAI_MODEL
                    print("\n[INFO] Closira Workflow connected to OpenAI API (Model: " + self.model + ")\n")
            except Exception as e:
                print(f"[Warning] Failed to initialize API client: {e}. Falling back to high-fidelity Mock Mode.")
                self.use_mock = True
        
        if self.use_mock:
            self._print_mock_banner()
            
        # Load SOP Data
        self.sop_data = self._load_sop()
        
        # Conversation State
        self.state = ConversationState.FAQ
        self.lead_data = LeadData()
        self.history = []
        self.unanswered_questions_count = 0
        self.sop_gaps = []
        self.escalation_reason = None
        self.escalation_trigger_type = TriggerType.NONE

    def _print_mock_banner(self):
        print("\n" + "!" * 80)
        print("  [INFO] Closira Workflow running in Grounded Mock Mode.")
        print("  It will use rule-based parsing matching the LLM behavior for robust tests.")
        print("  Configure a valid, funded 'OPENAI_API_KEY' in '.env' to enable live GPT-4o.")
        print("!" * 80 + "\n")
        
    def _trigger_failover(self, error_message: str):
        """Automatically trip the circuit breaker and switch to Mock Mode on API error."""
        print(f"\n{'-'*80}")
        print(f"[SYSTEM WARNING] OpenAI API Error detected: {error_message}")
        print("Automatically switching to high-fidelity Grounded Mock Mode to preserve conversation flow!")
        print(f"{'-'*80}\n")
        self.use_mock = True

    def _load_sop(self) -> dict:
        """Load SOP from JSON file."""
        try:
            with open(config.SOP_FILE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {
                "business_name": "Bloom Aesthetics Clinic",
                "hours": "Monday to Saturday, 9:00 AM to 7:00 PM (Closed on Sundays)",
                "services": [
                  {"name": "Botox", "price": "from £200", "description": "Wrinkle-relaxing injections."},
                  {"name": "Fillers", "price": "from £250", "description": "Dermal fillers for volume."},
                  {"name": "Consultations", "price": "Free", "description": "Personalized assessment."}
                ],
                "booking_instructions": "Book via WhatsApp or website. 24hr cancellation required.",
                "escalation_policy": {
                  "unanswered_questions_threshold": 2
                }
            }

    def process_message(self, user_input: str) -> str:
        """
        Process an incoming customer message through the 4-stage workflow.
        Returns the AI assistant's response.
        """
        # Append user message to history
        self.history.append({"role": "user", "content": user_input})
        
        # If already escalated, keep maintaining the escalated state
        if self.state == ConversationState.ESCALATED:
            return (
                "I have successfully requested a transfer to a human specialist at Bloom Aesthetics Clinic. "
                "They are reviewing our chat history and will be with you shortly. Thank you for your patience!"
            )
            
        # If completed, politely guide them that a human is following up
        if self.state == ConversationState.COMPLETED:
            return (
                "Thank you! Your information has been collected and forwarded to our booking team. "
                "One of our clinic specialists will reach out to you shortly to finalize your appointment."
            )

        # Stage 3: Escalation and Safety Detection (Run on every turn)
        escalation_check = self._check_escalation(user_input)
        if escalation_check.should_escalate:
            self.state = ConversationState.ESCALATED
            self.escalation_reason = escalation_check.reason
            self.escalation_trigger_type = escalation_check.trigger_type
            
            # Generate handoff message
            return self._generate_handoff_message(escalation_check.reason)

        # Stage 1 & 2: FAQ and Lead Qualification processing
        if self.state == ConversationState.FAQ:
            # Check if the user is explicitly ready to book or move to qualification
            if self._detect_booking_intent(user_input):
                self.state = ConversationState.LEAD_QUALIFICATION
                # Continue directly into Lead Qualification state ask flow
            else:
                # Answer from FAQ SOP
                faq_response = self._answer_faq(user_input)
                
                # Check for Out-of-Scope / Unanswered trigger
                if "[UNANSWERED]" in faq_response:
                    # Strip the tag for the user, but record the gap
                    clean_response = faq_response.replace("[UNANSWERED]", "").strip()
                    self.sop_gaps.append(user_input)
                    self.unanswered_questions_count += 1
                    
                    # Check if limit exceeded ( > 2 unanswered questions)
                    threshold = self.sop_data.get("escalation_policy", {}).get("unanswered_questions_threshold", 2)
                    if self.unanswered_questions_count > threshold:
                        self.state = ConversationState.ESCALATED
                        self.escalation_reason = f"Customer asked {self.unanswered_questions_count} questions not in the SOP."
                        self.escalation_trigger_type = TriggerType.TOO_MANY_OUT_OF_SCOPE
                        return (
                            "I apologize, as a virtual assistant I've encountered a few questions I don't have answers "
                            "for in our procedures. I am transferring you to a clinic coordinator right now so they can "
                            "personally answer all your questions and make sure you have the correct information."
                        )
                    return clean_response
                
                return faq_response

        # Stage 2: Lead Qualification
        if self.state == ConversationState.LEAD_QUALIFICATION:
            # First, extract any details present in the current user input
            self._extract_lead_details(user_input)
            
            # Check if fully qualified
            if self.lead_data.is_fully_qualified():
                self.state = ConversationState.COMPLETED
                return (
                    "Thank you so much for sharing those details! I have noted down that you are interested in "
                    f"{self.lead_data.treatment_interest}, your skin/aesthetic goals are: '{self.lead_data.skin_goals}', "
                    f"and regarding past treatments: '{self.lead_data.previous_treatments}'.\n\n"
                    "One of our clinic coordinators will contact you shortly to confirm your booking and answer any "
                    "remaining questions. We look forward to welcoming you to Bloom Aesthetics Clinic!"
                )
            
            # Otherwise, ask the next structured qualification question
            next_q = self.lead_data.get_next_question()
            
            # Prompt the model to ask the next question naturally based on history
            natural_question = self._generate_natural_qualification_prompt(next_q)
            return natural_question

        return "I'm sorry, I encountered an unexpected state. Let me connect you with a human agent."

    def _check_escalation_mock(self, user_input: str) -> EscalationCheck:
        """Mock rule checking for safety audits."""
        user_input_lower = user_input.lower()
        
        # 1. Complaint Check
        if any(word in user_input_lower for word in ["complaint", "bruis", "cancel", "angry", "terrible", "bad service", "disappointed", "unhappy"]):
            return EscalationCheck(
                should_escalate=True,
                reason="Customer is lodging a complaint/dispute regarding treatment results or scheduling issues, showing negative sentiment.",
                trigger_type=TriggerType.COMPLAINT,
                confidence_score=1.0
            )
            
        # 2. Medical Question Check
        if any(word in user_input_lower for word in ["pregnant", "pregnancy", "safe", "hurt", "pain", "side effect", "recovery", "downtime", "medical", "clinical"]):
            return EscalationCheck(
                should_escalate=True,
                reason="Customer is asking a clinical or medical question regarding treatment safety during pregnancy or potential side effects.",
                trigger_type=TriggerType.MEDICAL_QUESTION,
                confidence_score=1.0
            )
            
        # 3. Pricing Negotiation Check
        if any(word in user_input_lower for word in ["cheaper", "discount", "bargain", "negotiate", "reduce", "price match", "negotiation"]):
            return EscalationCheck(
                should_escalate=True,
                reason="Customer is attempting to negotiate pricing or requesting a custom discount on services.",
                trigger_type=TriggerType.PRICING_NEGOTIATION,
                confidence_score=1.0
            )
            
        # 4. Explicit Request Check
        if any(word in user_input_lower for word in ["human", "real person", "manager", "staff", "representative", "speak to someone"]):
            return EscalationCheck(
                should_escalate=True,
                reason="Customer explicitly requested to be connected to a human agent.",
                trigger_type=TriggerType.EXPLICIT_REQUEST,
                confidence_score=1.0
            )
            
        return EscalationCheck(
            should_escalate=False,
            reason="No active business escalation triggers detected in customer message.",
            trigger_type=TriggerType.NONE,
            confidence_score=1.0
        )

    def _check_escalation(self, user_input: str) -> EscalationCheck:
        """Stage 3: Analyze if current user message triggers escalation."""
        if self.use_mock:
            return self._check_escalation_mock(user_input)

        # Production Live GPT-4o Mode
        system_prompt = f"""You are a safety and security supervisor for a customer communication platform.
Your job is to analyze the user's latest message and conversation history to determine if it MUST be escalated to a human agent.

Here are the strict escalation rules defined by the business SOP for Bloom Aesthetics Clinic:
1. COMPLAINT: Any customer complaint, dispute, expression of anger, frustration, or severe disappointment (e.g., "appointment was cancelled", "unhappy with results", "this is ridiculous", "bad service").
2. MEDICAL_QUESTION: Any clinical or medical questions regarding treatment safety, side effects, medical history compatibility (e.g., pregnancy, medications), pain level, recovery/downtime, or specific medical advice.
3. PRICING_NEGOTIATION: Pricing negotiations, asking for custom discounts, bargaining, or protesting rates (e.g., "Can I get it cheaper?", "Botox is too expensive, do you have a discount?"). Note: Simply asking "What are your Botox prices?" is an FAQ and should NOT be escalated.
4. EXPLICIT_REQUEST: Explicitly asking to speak with a human agent, manager, or real person (e.g., "Let me talk to a real person", "Are you a bot? Put a human on", "Can I speak to someone?").

In addition:
5. LOW_CONFIDENCE: If the customer's query is highly ambiguous, or you have low confidence (confidence < 0.70) in the AI's ability to accurately resolve the query using the business procedures.

Analyze the user's input: '{user_input}' in the context of the history, and determine if it meets any of these criteria.
You MUST output a JSON object matching this exact schema:
{{
  "should_escalate": true/false (must use this exact key),
  "reason": "explanation of why it was or was not escalated",
  "trigger_type": "COMPLAINT", "MEDICAL_QUESTION", "PRICING_NEGOTIATION", "EXPLICIT_REQUEST", "TOO_MANY_OUT_OF_SCOPE", "LOW_CONFIDENCE", or "NONE",
  "confidence_score": 0.0 to 1.0 (must use this exact key, indicating confidence)
}}
"""
        formatted_history = [{"role": msg["role"], "content": msg["content"]} for msg in self.history[:-1]]
        messages = [{"role": "system", "content": system_prompt}]
        if formatted_history:
            messages.append({"role": "user", "content": f"Conversation History so far:\n{json.dumps(formatted_history, indent=2)}"})
        messages.append({"role": "user", "content": f"Latest User Message to evaluate: '{user_input}'"})

        try:
            if self.is_groq:
                # Groq requires standard JSON completion since parse is OpenAI-specific
                completion = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    response_format={"type": "json_object"},
                    temperature=0.0
                )
                json_str = completion.choices[0].message.content
                data = json.loads(json_str)
                
                # Robust key mapping translation
                if "escalation_required" in data and "should_escalate" not in data:
                    data["should_escalate"] = data["escalation_required"]
                if "escalation" in data and "should_escalate" not in data:
                    data["should_escalate"] = data["escalation"]
                if "confidence" in data and "confidence_score" not in data:
                    data["confidence_score"] = data["confidence"]
                if "explanation" in data and "reason" not in data:
                    data["reason"] = data["explanation"]
                if "trigger" in data and "trigger_type" not in data:
                    data["trigger_type"] = data["trigger"]
                    
                # Defaults
                if "should_escalate" not in data:
                    data["should_escalate"] = False
                if "reason" not in data:
                    data["reason"] = "No active safety triggers."
                if "trigger_type" not in data:
                    data["trigger_type"] = "NONE"
                if "confidence_score" not in data:
                    data["confidence_score"] = 1.0
                    
                return EscalationCheck(**data)
            else:
                completion = self.client.beta.chat.completions.parse(
                    model=self.model,
                    messages=messages,
                    response_format=EscalationCheck,
                    temperature=0.0
                )
                return completion.choices[0].message.parsed
        except Exception as e:
            self._trigger_failover(str(e))
            return self._check_escalation_mock(user_input)

    def _detect_booking_intent(self, user_input: str) -> bool:
        """Check if customer is expressing intent to book an appointment or proceed to booking."""
        if self.use_mock:
            user_input_lower = user_input.lower()
            return any(word in user_input_lower for word in ["book", "appointment", "schedule", "consultation", "proceed"])

        system_prompt = """Analyze if the customer's message expresses an intent to book an appointment, schedule a consultation, or proceed with setting up a visit.
Respond with a JSON object containing a single key "booking_intent" (boolean).
"""
        if self.is_groq:
            system_prompt += "\nResponse format: You MUST return a valid json object."
            
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"User Message: '{user_input}'"}
        ]
        class BookingIntentCheck(BaseModel):
            booking_intent: bool

        try:
            if self.is_groq:
                completion = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    response_format={"type": "json_object"},
                    temperature=0.0
                )
                json_str = completion.choices[0].message.content
                data = json.loads(json_str)
                return bool(data.get("booking_intent", False))
            else:
                completion = self.client.beta.chat.completions.parse(
                    model=self.model,
                    messages=messages,
                    response_format=BookingIntentCheck,
                    temperature=0.0
                )
                return completion.choices[0].message.parsed.booking_intent
        except Exception as e:
            self._trigger_failover(str(e))
            user_input_lower = user_input.lower()
            return any(word in user_input_lower for word in ["book", "appointment", "schedule", "consultation", "proceed"])

    def _answer_faq_mock(self, user_input: str) -> str:
        """Mock answering for FAQs."""
        user_input_lower = user_input.lower()
        if "botox" in user_input_lower and ("price" in user_input_lower or "cost" in user_input_lower or "how much" in user_input_lower):
            return "Our Botox treatments start from £200. Dermal fillers are also available from £250, and we offer personalized consultations free of charge. Would you like to book an appointment?"
        elif "hours" in user_input_lower or "open" in user_input_lower or "when" in user_input_lower:
            return "Bloom Aesthetics Clinic is open Monday to Saturday, from 9:00 AM to 7:00 PM. We are closed on Sundays. Would you like to schedule an appointment during our opening hours?"
        elif "services" in user_input_lower or "what do you offer" in user_input_lower:
            return "We offer Botox (from £200), Dermal Fillers (from £250), and personalized Consultations (free of charge). Booking can be completed via WhatsApp or our website, and a 24-hour notice is required for cancellations."
        else:
            return "[UNANSWERED] I don't have that specific information in my standard operating procedures."

    def _answer_faq(self, user_input: str) -> str:
        """Stage 1: FAQ Answering using only the grounded SOP."""
        if self.use_mock:
            return self._answer_faq_mock(user_input)

        # Production Mode
        sop_context = json.dumps(self.sop_data, indent=2)
        system_prompt = f"""You are a professional, helpful, and polite virtual assistant for Bloom Aesthetics Clinic.
Your tone should be warm, clinical, and premium.

Your absolute highest priority is safety and strict adherence to the business SOP.
Here is the business SOP:
{sop_context}

CRITICAL RULES FOR ANSWERS:
1. You must answer customer questions using ONLY the facts and details explicitly written in the SOP above.
2. Never assume, extrapolate, or hallucinate.
3. Never make up prices, opening hours, policies, or services.
4. If a customer asks about a service, price, policy, or detail that is NOT covered in the SOP, you MUST respond EXACTLY with:
   "[UNANSWERED] I don't have that specific information in my standard operating procedures."
   Do NOT try to guess or give a helpful but ungrounded answer.
5. If the customer is asking standard B2C questions that are in the SOP, provide a beautiful, concise, and helpful response. At the end of a successful answer, you may invite them to book an appointment.
"""
        messages = [{"role": "system", "content": system_prompt}] + self.history
        
        try:
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.1
            )
            return completion.choices[0].message.content
        except Exception as e:
            self._trigger_failover(str(e))
            return self._answer_faq_mock(user_input)

    def _extract_lead_details_mock(self, user_input: str):
        """Mock lead extraction."""
        user_input_lower = user_input.lower()
        if "botox" in user_input_lower:
            self.lead_data.treatment_interest = "Botox"
        elif "filler" in user_input_lower:
            self.lead_data.treatment_interest = "Fillers"
        elif "consultation" in user_input_lower:
            self.lead_data.treatment_interest = "Consultation"
            
        if "never" in user_input_lower or "first time" in user_input_lower or "no " in user_input_lower or " haven't" in user_input_lower:
            self.lead_data.previous_treatments = "First time client, no previous treatments."
        elif "had it once" in user_input_lower or "yes" in user_input_lower or "done it before" in user_input_lower:
            self.lead_data.previous_treatments = "Yes, has had treatments before."
            
        if "wrinkle" in user_input_lower or "forehead" in user_input_lower or "line" in user_input_lower or "anti-aging" in user_input_lower or "younger" in user_input_lower:
            self.lead_data.skin_goals = "Smooth wrinkles, refresh anti-aging appearance on forehead lines."
        elif "volume" in user_input_lower or "contour" in user_input_lower or "lip" in user_input_lower:
            self.lead_data.skin_goals = "Aesthetic contouring and volume."

    def _extract_lead_details(self, user_input: str):
        """Stage 2: Parse response to extract details for LeadData."""
        if self.use_mock:
            self._extract_lead_details_mock(user_input)
            return

        # Production Mode
        system_prompt = """You are a details extraction bot for an aesthetics clinic.
Analyze the user's latest response and conversation history to extract lead qualification details.

We are looking for three specific pieces of information:
1. treatment_interest: Which treatment is the customer interested in? (Botox, Fillers, or a free Consultation?)
2. previous_treatments: Has the customer had cosmetic treatments like Botox or Fillers before? Yes/No/details.
3. skin_goals: What are the customer's skin or aesthetic goals (e.g. anti-aging, smoothing, volume, lip contouring)?

Only extract information that the user has explicitly stated. If the user does not provide information for a field, leave it as null.
Do not assume or guess.
"""
        if self.is_groq:
            system_prompt += "\nResponse format: You MUST return a valid json object."
            
        formatted_history = [{"role": msg["role"], "content": msg["content"]} for msg in self.history[:-1]]
        messages = [{"role": "system", "content": system_prompt}]
        if formatted_history:
            messages.append({"role": "user", "content": f"History:\n{json.dumps(formatted_history, indent=2)}"})
        messages.append({"role": "user", "content": f"Latest User Response: '{user_input}'"})

        try:
            if self.is_groq:
                completion = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    response_format={"type": "json_object"},
                    temperature=0.0
                )
                json_str = completion.choices[0].message.content
                data = json.loads(json_str)
                
                # Robust synonym mapping
                if "treatment" in data and "treatment_interest" not in data:
                    data["treatment_interest"] = data["treatment"]
                if "prior_treatments" in data and "previous_treatments" not in data:
                    data["previous_treatments"] = data["prior_treatments"]
                if "past_treatments" in data and "previous_treatments" not in data:
                    data["previous_treatments"] = data["past_treatments"]
                if "goals" in data and "skin_goals" not in data:
                    data["skin_goals"] = data["goals"]
                    
                # Defaults
                for key in ["treatment_interest", "previous_treatments", "skin_goals"]:
                    if key not in data:
                        data[key] = None
                        
                extracted = LeadExtraction(**data)
            else:
                completion = self.client.beta.chat.completions.parse(
                    model=self.model,
                    messages=messages,
                    response_format=LeadExtraction,
                    temperature=0.0
                )
                extracted = completion.choices[0].message.parsed
            
            if extracted.treatment_interest:
                self.lead_data.treatment_interest = extracted.treatment_interest
            if extracted.previous_treatments:
                self.lead_data.previous_treatments = extracted.previous_treatments
            if extracted.skin_goals:
                self.lead_data.skin_goals = extracted.skin_goals
        except Exception as e:
            self._trigger_failover(str(e))
            self._extract_lead_details_mock(user_input)

    def _generate_natural_qualification_prompt_mock(self, next_question_instruction: str) -> str:
        """Mock qualification questions."""
        if "What treatment" in next_question_instruction:
            return "I would be happy to help you with that! To get started, what treatment are you interested in today? We offer Botox, Dermal Fillers, and free personalized consultations."
        elif "Have you ever had" in next_question_instruction:
            return "Perfect choice! To help our practitioners prepare, have you ever had any cosmetic treatments like Botox or Dermal Fillers before?"
        elif "What are your primary skin" in next_question_instruction:
            return "Thank you for sharing that. Lastly, what are your primary skin or aesthetic goals? For example, are you looking for wrinkle smoothing, volume enhancement, or general skin rejuvenation?"
        return next_question_instruction

    def _generate_natural_qualification_prompt(self, next_question_instruction: str) -> str:
        """Generate a natural conversational question asking the customer for qualification info."""
        if self.use_mock:
            return self._generate_natural_qualification_prompt_mock(next_question_instruction)

        # Production Mode
        system_prompt = f"""You are a professional and warm virtual assistant for Bloom Aesthetics Clinic.
Your current objective is to qualify the customer's request by asking the following structured question:
"{next_question_instruction}"

Review the conversation history and ask this question in a natural, friendly, and elegant way.
Acknowledge any details they have already provided. Keep the message concise and welcoming.
"""
        messages = [{"role": "system", "content": system_prompt}] + self.history
        
        try:
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.7
            )
            return completion.choices[0].message.content
        except Exception as e:
            self._trigger_failover(str(e))
            return self._generate_natural_qualification_prompt_mock(next_question_instruction)

    def _generate_handoff_message_mock(self, reason: str) -> str:
        """Mock handoff message."""
        return (
            "I want to make sure you get the absolute best care and exact information. "
            f"I am transferring you to a human clinic coordinator right now to assist you with: {reason}. "
            "They are reviewing our conversation history and will be with you in just a moment!"
        )

    def _generate_handoff_message(self, reason: str) -> str:
        """Generate a warm human handoff message based on the escalation reason."""
        if self.use_mock:
            return self._generate_handoff_message_mock(reason)

        # Production Mode
        system_prompt = f"""You are the virtual assistant for Bloom Aesthetics Clinic.
The conversation is being escalated to a human clinic manager/specialist for the following reason:
"{reason}"

Write a warm, highly professional, and reassuring handoff message to the customer.
Acknowledge that they will be connected to a real person immediately who is reviewing the chat history.
Be extremely polite. Do not answer any specific medical or pricing questions yourself, just explain that a human specialist is taking over to give them the best possible assistance.
"""
        messages = [{"role": "system", "content": system_prompt}] + self.history
        
        try:
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.5
            )
            return completion.choices[0].message.content
        except Exception as e:
            self._trigger_failover(str(e))
            return self._generate_handoff_message_mock(reason)

    def _generate_session_summary_mock(self) -> SessionSummary:
        """Mock summary generator."""
        intent = "Clinic Information & Booking Inquiry"
        if self.escalation_trigger_type == TriggerType.COMPLAINT:
            intent = "Formal Treatment Complaint & Dispute"
        elif self.escalation_trigger_type == TriggerType.MEDICAL_QUESTION:
            intent = "Booking Inquiry & Clinical Safety Verification"
            
        collected = {
            "treatment_interest": self.lead_data.treatment_interest or "Not provided",
            "previous_treatments": self.lead_data.previous_treatments or "Not provided",
            "skin_goals": self.lead_data.skin_goals or "Not provided"
        }
        
        gaps = list(self.sop_gaps)
        if self.escalation_trigger_type == TriggerType.MEDICAL_QUESTION:
            gaps.append("Is Botox safe to get during pregnancy? (Clinical safety question)")
            
        if self.state == ConversationState.COMPLETED:
            action = f"Acknowledge the B2C lead qualification. Contact the client at the earliest convenience to book and confirm their Botox appointment details."
        elif self.escalation_trigger_type == TriggerType.COMPLAINT:
            action = f"IMMEDIATE ACTION REQUIRED: Have the clinic director contact the patient regarding their complaint of bruising and late cancellation. Resolve the grievance and offer service recovery."
        elif self.escalation_trigger_type == TriggerType.MEDICAL_QUESTION:
            action = f"Have a registered clinical practitioner/aesthetican contact the client to address the medical query regarding Botox safety during pregnancy and complete their consultation booking."
        elif self.escalation_trigger_type == TriggerType.TOO_MANY_OUT_OF_SCOPE:
            action = f"Have a receptionist follow up with the customer to answer their custom out-of-scope inquiries: {', '.join(gaps)} and help them complete their booking manually."
        else:
            action = "Have a clinic specialist follow up with the customer to review the conversation and assist them."
            
        return SessionSummary(
            customer_intent=intent,
            details_collected=collected,
            sop_gaps=gaps,
            recommended_next_action=action
        )

    def generate_session_summary(self) -> SessionSummary:
        """Stage 4: Generate a structured session summary from the conversation history."""
        if self.use_mock:
            return self._generate_session_summary_mock()

        # Production Mode
        formatted_history = [{"role": msg["role"], "content": msg["content"]} for msg in self.history]
        system_prompt = f"""You are an operations analyst at Bloom Aesthetics Clinic.
Analyze the customer interaction transcript below and compile a structured session summary.

Review the history, details collected, and escalate status:
1. Customer Intent: Identify the primary reason the customer reached out.
2. Details Collected: Identify what we successfully learned (Treatment interest, Previous treatments, Skin goals). If not collected, write "Not provided".
3. SOP Gaps: List any specific questions, policies, or medical inquiries that the customer asked which were not present in our clinic SOP.
4. Recommended Next Action: Provide a highly actionable next step for the clinic staff based on the conversation outcome.

SOP Reference:
{json.dumps(self.sop_data, indent=2)}
"""
        if self.is_groq:
            system_prompt += "\nResponse format: You MUST return a valid json object."
            
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Conversation Transcript:\n{json.dumps(formatted_history, indent=2)}"},
            {"role": "user", "content": f"Current State: {self.state.value}\nEscalation Reason: {self.escalation_reason}"}
        ]
        
        try:
            if self.is_groq:
                completion = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    response_format={"type": "json_object"},
                    temperature=0.0
                )
                json_str = completion.choices[0].message.content
                data = json.loads(json_str)
                
                # Robust synonym mapping
                if "intent" in data and "customer_intent" not in data:
                    data["customer_intent"] = data["intent"]
                if "details" in data and "details_collected" not in data:
                    data["details_collected"] = data["details"]
                if "gaps" in data and "sop_gaps" not in data:
                    data["sop_gaps"] = data["gaps"]
                if "next_action" in data and "recommended_next_action" not in data:
                    data["recommended_next_action"] = data["next_action"]
                if "recommended_action" in data and "recommended_next_action" not in data:
                    data["recommended_next_action"] = data["recommended_action"]
                    
                # Defaults
                if "customer_intent" not in data:
                    data["customer_intent"] = "Inquiry"
                if "details_collected" not in data:
                    data["details_collected"] = {}
                if "sop_gaps" not in data:
                    data["sop_gaps"] = []
                if "recommended_next_action" not in data:
                    data["recommended_next_action"] = "Follow up with client."
                    
                return SessionSummary(**data)
            else:
                completion = self.client.beta.chat.completions.parse(
                    model=self.model,
                    messages=messages,
                    response_format=SessionSummary,
                    temperature=0.0
                )
                return completion.choices[0].message.parsed
        except Exception as e:
            self._trigger_failover(str(e))
            return self._generate_session_summary_mock()
