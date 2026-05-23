from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class ConversationState(str, Enum):
    FAQ = "FAQ"
    LEAD_QUALIFICATION = "LEAD_QUALIFICATION"
    ESCALATED = "ESCALATED"
    COMPLETED = "COMPLETED"

class LeadData(BaseModel):
    treatment_interest: Optional[str] = Field(
        default=None, 
        description="The aesthetic treatment the customer is interested in (e.g., Botox, Fillers, or a generic Consultation)."
    )
    previous_treatments: Optional[str] = Field(
        default=None, 
        description="Whether the customer has had cosmetic treatments (Botox, Fillers, etc.) before, and if so, any details."
    )
    skin_goals: Optional[str] = Field(
        default=None, 
        description="The customer's primary skin or aesthetic goals (e.g., anti-aging, volume, smoothing, texture)."
    )

    def is_fully_qualified(self) -> bool:
        """Check if all three structured questions have been answered."""
        return (
            self.treatment_interest is not None 
            and self.previous_treatments is not None 
            and self.skin_goals is not None
        )

    def get_next_question(self) -> Optional[str]:
        """Determine the next lead qualification question to ask."""
        if not self.treatment_interest:
            return "What treatment are you interested in today? We offer Botox, Fillers, and free personalized consultations."
        if not self.previous_treatments:
            return "Have you ever had any cosmetic treatments like Botox or Fillers before?"
        if not self.skin_goals:
            return "What are your primary skin or aesthetic goals? For example, are you looking for wrinkle smoothing, volume enhancement, or general skin rejuvenation?"
        return None

class TriggerType(str, Enum):
    COMPLAINT = "COMPLAINT"
    MEDICAL_QUESTION = "MEDICAL_QUESTION"
    PRICING_NEGOTIATION = "PRICING_NEGOTIATION"
    EXPLICIT_REQUEST = "EXPLICIT_REQUEST"
    TOO_MANY_OUT_OF_SCOPE = "TOO_MANY_OUT_OF_SCOPE"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    NONE = "NONE"

class EscalationCheck(BaseModel):
    should_escalate: bool = Field(
        description="True if the user's input triggers an escalation policy (complaint, medical question, pricing negotiation, explicit request, angry sentiment, or low confidence)."
    )
    reason: str = Field(
        description="A detailed explanation of why the message was or was not escalated, citing the specific trigger if escalated."
    )
    trigger_type: TriggerType = Field(
        default=TriggerType.NONE,
        description="The type of escalation trigger detected."
    )
    confidence_score: float = Field(
        description="Confidence score (0.0 to 1.0) of the model's ability to answer the user's query accurately using the SOP."
    )

class LeadExtraction(BaseModel):
    treatment_interest: Optional[str] = Field(
        default=None,
        description="Any information extracted from the customer's input regarding the treatments they are interested in."
    )
    previous_treatments: Optional[str] = Field(
        default=None,
        description="Any information extracted from the customer's input regarding their history with cosmetic treatments."
    )
    skin_goals: Optional[str] = Field(
        default=None,
        description="Any information extracted from the customer's input regarding their aesthetic or skin goals."
    )

class SessionSummary(BaseModel):
    customer_intent: str = Field(
        description="The primary intent of the customer (e.g., booking an appointment, checking prices, medical consultation)."
    )
    details_collected: Dict[str, Any] = Field(
        description="A dictionary of the structured lead information collected (treatment_interest, previous_treatments, skin_goals)."
    )
    sop_gaps: List[str] = Field(
        description="List of questions, concerns, or topics raised by the customer that were not covered by the SOP."
    )
    recommended_next_action: str = Field(
        description="The recommended next action for the clinic staff (e.g., 'Have a clinic specialist call the client to book a Botox appointment', 'Have a doctor review the medical query about pregnancy safety')."
    )
